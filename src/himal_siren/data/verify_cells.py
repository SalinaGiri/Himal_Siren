"""Verify GloFAS cell choice against published long-term mean flows.

For each station: search cells within CELL_SEARCH_RADIUS_DEG (0.3 deg), take the top 5 by
search-window mean flow plus the cell the selection rule picks, compute each one's annual mean
over VERIFY_START..VERIFY_END, and compare with the published mean flow (report/sources.md).
Writes results/cell_verification.json and .md. Run: python -m himal_siren.data.verify_cells
"""

from __future__ import annotations

import json
import logging

import pandas as pd

from himal_siren import config as C
from himal_siren.data import glofas
from himal_siren.data.basin_specs import BASIN_SPECS

log = logging.getLogger(__name__)

VERIFY_START, VERIFY_END = "2017-01-01", "2019-12-31"  # three full years, cheap request
AGREE_LOW, AGREE_HIGH = 0.5, 2.0  # GloFAS / published ratio counted as consistent

# Hand-written reading of the candidate tables (results/cell_verification.md), Dec 2026.
INTERPRETATION = {
    "swat_chakdara": "Selected cell is the Swat main stem. All top-5 cells are the same river further "
    "downstream (about 100 m3/s) or below the Panjkora confluence (145). Even that cell is about half "
    "the 280 m3/s published at Munda, so GloFAS runs low on the Swat: the weak 2022 peak is model "
    "bias, not a wrong cell.",
    "kabul_nowshera": "Main stem. Top-5 cells are the Indus below the Kabul confluence (about 2,470 m3/s).",
    "chitral_chitral": "Main stem (the top-5 cells are the same river downstream). GloFAS is about 4x "
    "below the published 292 m3/s: strong low bias, likely snow and glacier melt under-represented. "
    "FLAG.",
    "hunza_danyore": "Last Hunza-only cell above the Gilgit confluence (manual). Ratio 0.5 is at the edge "
    "of the consistent range. Top-5 cells are the Gilgit and Indus.",
    "bagmati_khokana": "Main stem upstream of the valley outlet. The published figure comes from a "
    "2-year thesis record, so this is only partly verified. Top-5 cells are other rivers (Trishuli) or "
    "the Bagmati far downstream. FLAG.",
    "melamchi_bazaar": "Nearest Melamchi cell. GloFAS is about 3.4x above the published 9.7 m3/s; the "
    "published value may refer to the upstream water-supply intake (to verify), and a 0.05 deg cell "
    "cannot resolve a 330 km2 catchment well. Top-5 cells are the Indrawati and Sun Koshi. FLAG.",
    "trishuli_betrawati": "Nearest main-stem cell; top-5 cells are the Trishuli further downstream below "
    "tributaries. No published mean found. FLAG (unverified).",
    "seti_pokhara": "Nearest main-stem cell; top-5 cells are the Seti well downstream of Pokhara. No "
    "published mean found. FLAG (unverified).",
    "bhotekoshi_barhabise": "Nearest main-stem cell; top-5 cells are the Sun Koshi below the Indrawati "
    "confluence and another river to the east. No published mean found. FLAG (unverified).",
    "kunhar_garhi_habibullah": "Kunhar cell; top-5 cells are the Jhelum. No published mean found. FLAG "
    "(unverified).",
}


def annual_means(cells: list[tuple]) -> dict[tuple, float]:
    df = glofas._request([c[0] for c in cells], [c[1] for c in cells], VERIFY_START, VERIFY_END)
    g = df.groupby(["grid_lat", "grid_lon"])["river_discharge"].mean()
    return {(round(a, 4), round(b, 4)): float(v) for (a, b), v in g.items()}


def verify(selected: dict[str, tuple] | None = None) -> list[dict]:
    out = []
    for spec in BASIN_SPECS:
        ranked = glofas.search_cells(spec["station_lat"], spec["station_lon"], C.CELL_SEARCH_RADIUS_DEG)
        top = ranked.head(5)
        cells = [(r.grid_lat, r.grid_lon) for r in top.itertuples()]
        sel = (selected or {}).get(spec["id"])
        if sel and sel not in cells:
            cells.append(sel)
        means = annual_means(cells)
        pub = spec.get("published_mean_q_m3s")
        rows = []
        for la, lo in cells:
            r = ranked[(ranked.grid_lat == la) & (ranked.grid_lon == lo)].iloc[0]
            q = means[(round(la, 4), round(lo, 4))]
            rows.append({
                "lat": la, "lon": lo,
                "search_window_mean_q": round(float(r.mean_q), 1),
                "annual_mean_q_2017_2019": round(q, 1),
                "dist_deg": round(float(r.dist_deg), 3),
                "ratio_to_published": round(q / pub["value"], 2) if pub else None,
                "is_selected": (la, lo) == sel,
            })
        rec = {"basin": spec["id"], "published": pub, "candidates": rows,
               "interpretation": INTERPRETATION.get(spec["id"], "")}
        s = next((r for r in rows if r["is_selected"]), None)
        if pub is None:
            rec["status"] = "unverified: no published mean flow found"
        elif s is None:
            rec["status"] = "no selected cell given"
        elif not pub.get("comparable", True):
            rec["status"] = (f"partly verified: published figure is for {pub['station']}; "
                             f"selected/published = {s['ratio_to_published']}")
        elif AGREE_LOW <= s["ratio_to_published"] <= AGREE_HIGH:
            rec["status"] = f"verified: selected/published = {s['ratio_to_published']}"
        else:
            rec["status"] = (f"MISMATCH: selected/published = {s['ratio_to_published']} "
                             f"(outside {AGREE_LOW} to {AGREE_HIGH})")
        out.append(rec)
        log.info("%s: %s", spec["id"], rec["status"])
    return out


def to_markdown(recs: list[dict]) -> str:
    lines = [
        "# GloFAS cell verification against published mean flows",
        "",
        f"Generated by `python -m himal_siren.data.verify_cells`. Search radius "
        f"{C.CELL_SEARCH_RADIUS_DEG} deg. Annual means over {VERIFY_START} to {VERIFY_END}. "
        f"Consistent if GloFAS / published is between {AGREE_LOW} and {AGREE_HIGH}. "
        "Published figures and URLs: report/sources.md.",
        "",
    ]
    for r in recs:
        pub = r["published"]
        lines += [
            f"## {r['basin']}",
            "",
            f"Published mean: {pub['value']} m3/s ({pub['station']}) {pub['url']}" if pub
            else "Published mean: none found.",
            "",
            f"**Status: {r['status']}**",
            "",
            f"Reading: {r['interpretation']}",
            "",
            "| Cell | Search-window mean | Annual mean 2017 to 2019 | Distance (deg) | / published | Selected |",
            "|---|---|---|---|---|---|",
        ]
        for c in r["candidates"]:
            lines.append(
                f"| {c['lat']}, {c['lon']} | {c['search_window_mean_q']} | {c['annual_mean_q_2017_2019']} | "
                f"{c['dist_deg']} | {c['ratio_to_published'] if c['ratio_to_published'] is not None else ''} | "
                f"{'yes' if c['is_selected'] else ''} |"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    from himal_siren.data.pipeline import choose_cells

    selected = {c["spec"]["id"]: (c["cell"]["lat"], c["cell"]["lon"]) for c in choose_cells()}
    recs = verify(selected)
    C.RESULTS.mkdir(exist_ok=True)
    (C.RESULTS / "cell_verification.json").write_text(json.dumps(recs, indent=2))
    (C.RESULTS / "cell_verification.md").write_text(to_markdown(recs))


if __name__ == "__main__":
    main()
