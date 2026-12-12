"""`make data`: choose GloFAS cells, download discharge and ERA5, validate, check known events.

Re-runs are idempotent: every API response is cached in data/raw. If the Open-Meteo daily
free-tier limit is hit, the run stops with exit code 2; run `make data` again later to resume.
"""

from __future__ import annotations

import json
import logging
import sys

import pandas as pd
import yaml

from himal_siren import config as C
from himal_siren.data import era5, events, glofas, quality, reality_gap, verify_cells
from himal_siren.data.basin_specs import BASIN_SPECS
from himal_siren.data.http import DailyQuotaExceeded

log = logging.getLogger("himal_siren.data")


def choose_cells() -> list[dict]:
    """Pick the GloFAS cell for each station.

    Rule: among cells within the search radius, river cells are those with mean flow at least
    RIVER_CELL_FRACTION of the neighbourhood maximum; take the river cell nearest the station.
    The plain highest-mean-flow cell is recorded too. On a 0.05 deg grid it is often a cell
    downstream of a confluence with a bigger river (for example the Jhelum for the Kunhar), so it
    is reported but not used. A documented per-basin override wins over the rule.
    """
    taken: set[tuple] = set()
    chosen = []
    for spec in BASIN_SPECS:
        radius = spec.get("search_radius_deg", C.CELL_SEARCH_RADIUS_DEG)
        ranked = glofas.search_cells(spec["station_lat"], spec["station_lon"], radius)
        top = ranked.iloc[0]
        river = ranked[ranked.mean_q >= C.RIVER_CELL_FRACTION * top.mean_q].sort_values("dist_deg")
        override = spec.get("glofas_cell_override")
        if override:
            hit = ranked[(ranked.grid_lat.round(3) == round(override["lat"], 3))
                         & (ranked.grid_lon.round(3) == round(override["lon"], 3))]
            if hit.empty:
                raise ValueError(f"{spec['id']}: override cell not in the search neighbourhood")
            pick = hit.iloc[0]
            reason = override["reason"]
        else:
            pick = next(r for _, r in river.iterrows() if (r.grid_lat, r.grid_lon) not in taken)
            reason = (
                f"Nearest river cell to the station ({pick.dist_deg:.3f} deg away). River cells are "
                f"those with mean flow >= {C.RIVER_CELL_FRACTION:.0%} of the neighbourhood maximum "
                f"({len(river)} of {len(ranked)} cells within {radius} deg)."
            )
        same_as_max = (pick.grid_lat, pick.grid_lon) == (top.grid_lat, top.grid_lon)
        reason += (
            f" Mean flow {pick.mean_q:.1f} m3/s over {C.CELL_SEARCH_START} to {C.CELL_SEARCH_END}. "
            + ("This is also the highest-flow cell in the neighbourhood." if same_as_max else
               f"The highest-flow cell ({top.grid_lat}, {top.grid_lon}, {top.mean_q:.1f} m3/s) was "
               "not used: it lies further downstream, below a confluence, or on a different river.")
        )
        if (pick.grid_lat, pick.grid_lon) in taken:
            raise ValueError(f"{spec['id']}: cell already assigned to another basin")
        taken.add((pick.grid_lat, pick.grid_lon))
        chosen.append(
            {
                "spec": spec,
                "cell": {"lat": float(pick.grid_lat), "lon": float(pick.grid_lon)},
                "search_mean_q": round(float(pick.mean_q), 2),
                "max_flow_cell": {"lat": float(top.grid_lat), "lon": float(top.grid_lon),
                                  "mean_q": round(float(top.mean_q), 2)},
                "reason": reason,
                "candidates": [
                    {
                        "lat": float(r.grid_lat),
                        "lon": float(r.grid_lon),
                        "mean_q": round(float(r.mean_q), 2),
                        "dist_deg": round(float(r.dist_deg), 3),
                    }
                    for r in river.head(6).itertuples()
                ],
                "radius": radius,
            }
        )
        log.info("%s -> cell %s (mean %.1f)", spec["id"], chosen[-1]["cell"], pick.mean_q)
    return chosen


def era5_plan() -> list[tuple[str, int, float, float, list[str]]]:
    """(basin_id, point index, lat, lon, variables) in download priority order:
    every basin's primary point first, then upstream points. Duplicate ERA5 nodes are dropped."""
    primaries, upstream = [], []
    for spec in BASIN_SPECS:
        seen = set()
        for i, p in enumerate(spec["era5_points"]):
            node = (era5.snap(p["lat"]), era5.snap(p["lon"]))
            if node in seen:
                continue
            seen.add(node)
            vars_ = C.ERA5_HOURLY_VARS if i == 0 else C.ERA5_UPSTREAM_VARS
            (primaries if i == 0 else upstream).append((spec["id"], i, node[0], node[1], vars_))
    return primaries + upstream


def build() -> None:
    C.set_seeds()
    C.PROCESSED.mkdir(parents=True, exist_ok=True)
    C.RESULTS.mkdir(parents=True, exist_ok=True)
    C.FIGURES.mkdir(parents=True, exist_ok=True)

    log.info("1/6 choosing GloFAS river cells")
    chosen = choose_cells()
    verification = verify_cells.verify(
        {c["spec"]["id"]: (c["cell"]["lat"], c["cell"]["lon"]) for c in chosen}
    )
    (C.RESULTS / "cell_verification.json").write_text(json.dumps(verification, indent=2))
    (C.RESULTS / "cell_verification.md").write_text(verify_cells.to_markdown(verification))
    for c, v in zip(chosen, verification):
        assert v["basin"] == c["spec"]["id"]
        c["verification"] = v

    log.info("2/6 downloading discharge %s to %s", C.DISCHARGE_START, C.DISCHARGE_END)
    q_frames = []
    for c in chosen:
        df = glofas.download_cell(c["cell"]["lat"], c["cell"]["lon"])
        df.insert(0, "basin_id", c["spec"]["id"])
        q_frames.append(df)
    discharge = pd.concat(q_frames, ignore_index=True)
    discharge = discharge.dropna(subset=["discharge"]).sort_values(["basin_id", "date"])
    discharge.to_parquet(C.PROCESSED / "discharge_daily.parquet", index=False)

    log.info("3/6 downloading ERA5 hourly %s to %s", C.ERA5_START, C.ERA5_END)
    plan = era5_plan()
    hourly: dict[str, list] = {}
    grid_used: dict[str, list] = {}
    for n, (bid, i, lat, lon, vars_) in enumerate(plan, 1):
        log.info("  ERA5 point %d/%d: %s #%d (%.2f, %.2f)", n, len(plan), bid, i, lat, lon)
        df = era5.download_point(lat, lon, vars_)
        hourly.setdefault(bid, []).append((i, df))
        grid_used.setdefault(bid, []).append(
            {"point": i, "requested": [lat, lon], "grid": [float(df.grid_lat.iloc[0]), float(df.grid_lon.iloc[0])]}
        )
    met_frames = []
    for bid, pts in hourly.items():
        pts = [df for _, df in sorted(pts, key=lambda t: t[0])]
        d = era5.catchment_daily(pts)
        d.insert(0, "basin_id", bid)
        met_frames.append(d)
    met = pd.concat(met_frames, ignore_index=True)
    met.to_parquet(C.PROCESSED / "era5_daily.parquet", index=False)

    write_basins_yaml(chosen, grid_used)

    log.info("4/6 data quality")
    summary = quality.build_summary(discharge, met)
    (C.RESULTS / "data_quality.json").write_text(json.dumps(summary, indent=2))
    (C.RESULTS / "data_quality.md").write_text(quality.to_markdown(summary))

    log.info("5/6 known-event check")
    ev = events.run(discharge, met)
    (C.RESULTS / "known_events.json").write_text(json.dumps(ev, indent=2))
    (C.RESULTS / "known_events.md").write_text(events.to_markdown(ev))
    events.plot(ev, discharge, met, C.FIGURES / "known_events.png")

    log.info("6/6 GloFAS vs reported reality")
    gap = reality_gap.run(discharge)
    (C.RESULTS / "glofas_vs_reported.json").write_text(json.dumps(gap, indent=2))
    reality_gap.plot(gap, discharge, C.FIGURES / "glofas_vs_reported.png")
    log.info("done")


def write_basins_yaml(chosen: list[dict], grid_used: dict) -> None:
    basins = []
    for c in chosen:
        s = c["spec"]
        basins.append(
            {
                "id": s["id"],
                "river": s["river"],
                "station": s["station"],
                "country": s["country"],
                "station_coords": {
                    "lat": s["station_lat"],
                    "lon": s["station_lon"],
                    "note": "approximate gauge location, estimate, to verify",
                },
                "approx_area_km2": {"value": s["approx_area_km2"], "note": "estimate, to verify"},
                "why_included": s["why"],
                "glofas_cell": {**c["cell"], "search_window_mean_q_m3s": c["search_mean_q"]},
                "glofas_cell_reason": c["reason"],
                "glofas_highest_flow_cell": c["max_flow_cell"],
                "glofas_top5_by_mean_flow": [
                    {k: x[k] for k in ("lat", "lon", "annual_mean_q_2017_2019", "dist_deg")}
                    for x in c["verification"]["candidates"] if not x["is_selected"]
                ][:5],
                "published_mean_q_m3s": s.get("published_mean_q_m3s"),
                "verification_status": c["verification"]["status"],
                "verification_reading": c["verification"]["interpretation"],
                "selected_annual_mean_q_2017_2019": next(
                    x["annual_mean_q_2017_2019"] for x in c["verification"]["candidates"] if x["is_selected"]
                ),
                "glofas_river_cells_nearest_first": c["candidates"],
                "era5_points": [
                    {**p, **{k: v for k, v in g.items() if k != "point"}}
                    for p, g in zip(
                        [s["era5_points"][g["point"]] for g in grid_used[s["id"]]], grid_used[s["id"]]
                    )
                ],
            }
        )
    doc = {
        "generated_by": "make data (himal_siren.data.pipeline), do not edit by hand",
        "selection_rule": (
            f"GloFAS v4 is a {C.GLOFAS_GRID_DEG} deg grid, so the cell nearest a gauge is often a "
            f"hillslope cell. For each station we search cells within {C.CELL_SEARCH_RADIUS_DEG} deg. "
            f"River cells are those with mean flow >= {C.RIVER_CELL_FRACTION:.0%} of the "
            "neighbourhood maximum, and we take the river cell nearest the station. We do not take "
            "the highest-flow cell: at several stations it lies below a confluence with a larger "
            "river. Documented manual overrides are marked 'Manual'."
        ),
        "era5_rule": (
            "ERA5 (0.25 deg) is sampled at points inside the catchment, not only at the outlet. "
            "Point 0 gives all variables; later points add rainfall and snowfall, which are "
            "averaged over all points."
        ),
        "basins": basins,
    }
    C.BASINS_YAML.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        build()
    except DailyQuotaExceeded as exc:
        log.error("Open-Meteo daily limit reached (%s). Everything so far is cached; run "
                  "`make data` again after the limit resets to resume.", exc)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
