"""Rasuwa Bhote Koshi / Trishuli: 8 July 2025 glacial lake outburst and 26 August 2026 flash flood.

"What GloFAS and rainfall saw vs what happened." Both events are AFTER the GloFAS reanalysis
ends (2025-05-31), so discharge here is GloFAS v4 `seamless_v4` from the Open-Meteo Flood API:
the operational, forecast-driven series, NOT reanalysis. It is labelled that way everywhere.
Rainfall is ERA5 (hourly, aggregated to UTC days) at each basin's primary catchment point.
Reported facts are entered once below, each with its source (also in report/sources.md).
This event was a tragedy for the people of Rasuwa and the Trishuli valley; it is analysed here
only to understand what a warning system could and could not have seen.
"""

from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from himal_siren import config as C  # noqa: E402
from himal_siren.data import era5  # noqa: E402
from himal_siren.data.basin_specs import BASIN_SPECS  # noqa: E402
from himal_siren.data.glofas import FLOOD_API  # noqa: E402
from himal_siren.data.http import fetch_cached  # noqa: E402

BASINS = ["rasuwa_bhotekoshi", "trishuli_betrawati"]

EVENTS = [
    {
        "id": "rasuwa_2025_glof",
        "date": "2025-07-08",
        "window": ("2025-06-15", "2025-07-31"),
        "what_happened": "Outburst of a previously unnoticed supraglacial lake in Tibet, about 36 km upstream of "
        "Rasuwagadhi at about 5,150 m. At least 9 people died and 19 were unaccounted for (Nepal Police, reported "
        "11 July 2025); the Friendship Bridge to Tibet was swept away.",
        "time_of_day": "morning (Nepal Police via Kathmandu Post); exact time not stated",
        "sources": ["https://kathmandupost.com/province-no-3/2025/07/11/supraglacial-lake-outburst-in-tibet-caused-bhotekoshi-flooding"],
    },
    {
        "id": "rasuwa_2026_flash_flood",
        "date": "2026-08-26",
        "window": ("2026-08-05", "2026-09-10"),
        "what_happened": "Flash flood and debris flow down the Bhote Koshi into the Trishuli. Preliminary reports point "
        "to an ice-rock avalanche near the Nepal-China border; ICIMOD and partners were still investigating (WMO, "
        "27 August 2026). The Trishuli reportedly rose by as much as nine metres within 30 minutes at Galchhi (WMO). "
        "As of 22 September 2026, government authorities reported 1,451 deaths and 5,705 people missing (UNICEF Nepal "
        "Humanitarian Situation Report No. 5, citing NDRRMA Situation Report #21).",
        "time_of_day": "not stated in the sources we could read",
        "deaths": 1451, "missing": 5705, "casualties_as_of": "2026-09-22",
        "sources": [
            "https://www.unicef.org/media/184566/file/Nepal-Humanitarian-Situation-Report-No.5,-22-September-2026.pdf",
            "https://wmo.int/media/news/flood-tragedy-nepal-highlights-cross-border-and-cascading-risks",
            "https://nepal.un.org/sites/default/files/2026-09/Nepal_Rasuwa_Flood_Flash_Update_3_28_August_2026.pdf",
        ],
    },
]


def seamless(lat: float, lon: float, start: str, end: str) -> pd.Series:
    params = {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "daily": "river_discharge",
              "start_date": start, "end_date": end, "models": "seamless_v4", "timezone": "GMT"}
    df = fetch_cached("glofas", FLOOD_API, params, block="daily")
    return df.set_index("time")["river_discharge"]


def _hourly(bid: str, start: str, end: str) -> pd.DataFrame:
    spec = next(b for b in BASIN_SPECS if b["id"] == bid)
    p0 = spec["era5_points"][0]
    params = {"latitude": f"{era5.snap(p0['lat']):.4f}", "longitude": f"{era5.snap(p0['lon']):.4f}",
              "start_date": start, "end_date": end, "hourly": "precipitation,soil_moisture_0_to_7cm",
              "models": C.ERA5_MODEL, "timezone": "GMT"}
    return fetch_cached("era5", era5.ARCHIVE_API, params, block="hourly").set_index("time")


def hourly_rain(bid: str, start: str, end: str) -> pd.Series:
    return _hourly(bid, start, end)["precipitation"]


def rain_daily(bid: str, start: str, end: str) -> pd.DataFrame:
    h = _hourly(bid, start, end)
    d = pd.DataFrame({"rain": h.precipitation.resample("D").sum(min_count=1),
                      "rain_max_1h": h.precipitation.resample("D").max(),
                      "sm": h.soil_moisture_0_to_7cm.resample("D").mean()})
    return d


def train_pctile(bid: str, col: str, value: float) -> float | None:
    p = C.PROCESSED / "era5_daily.parquet"
    if not p.exists() or value is None or np.isnan(value):
        return None
    m = pd.read_parquet(p)
    m = m[(m.basin_id == bid) & (m.date >= C.TRAIN_START) & (m.date <= C.TRAIN_END)]
    if m.empty:
        return None
    return float((m[col] < value).mean() * 100)


def run() -> dict:
    basins = {b["id"]: b for b in yaml.safe_load(C.BASINS_YAML.read_text())["basins"]}
    levels = json.loads((C.RESULTS / "flood_levels.json").read_text()) if (C.RESULTS / "flood_levels.json").exists() else {}
    out = {"note": "Discharge is GloFAS v4 seamless_v4 (operational, forecast-driven), not reanalysis. "
                   "Rain is ERA5. Reported facts carry their own sources.", "events": []}
    series = {}
    for ev in EVENTS:
        rec = {k: v for k, v in ev.items() if k != "window"}
        rec["window"] = list(ev["window"])
        rec["basins"] = {}
        d = pd.Timestamp(ev["date"])
        for bid in BASINS:
            cell = basins[bid]["glofas_cell"]
            q = seamless(cell["lat"], cell["lon"], *ev["window"])
            r = rain_daily(bid, *ev["window"])
            series[(ev["id"], bid)] = (q, r)
            pre = q[d - pd.Timedelta(days=30): d - pd.Timedelta(days=2)]
            near = q[d - pd.Timedelta(days=1): d + pd.Timedelta(days=2)]
            rain3 = float(r.rain[d - pd.Timedelta(days=2): d].sum())
            r1h = float(r.rain_max_1h[d - pd.Timedelta(days=1): d].max())
            q2 = levels.get(bid, {}).get("q2")
            rec["basins"][bid] = {
                "glofas_cell": cell,
                "seamless_q_on_day_m3s": float(q.get(d, np.nan)),
                "seamless_max_q_day_minus1_to_plus2_m3s": float(near.max()),
                "seamless_median_q_prior_month_m3s": float(pre.median()),
                "ratio_peak_to_prior_median": float(near.max() / pre.median()) if pre.median() > 0 else None,
                "q2_reanalysis_training_m3s": q2,
                "exceeds_q2": bool(q2 is not None and near.max() > q2),
                "rain_3day_to_event_mm": rain3,
                "rain_3day_pctile_vs_training_daily_3day": train_pctile(bid, "precipitation_sum", rain3 / 3),
                "max_hourly_rain_day_before_and_of_mm": r1h,
                "max_hourly_rain_pctile_vs_training": train_pctile(bid, "precip_max_1h", r1h),
            }
        out["events"].append(rec)
    plot(out, series, C.FIGURES / "rasuwa_what_was_seen.png")
    (C.RESULTS / "rasuwa_case.json").write_text(json.dumps(out, indent=2, default=float))
    return out


def plot(out, series, path):
    fig, axes = plt.subplots(len(out["events"]), 1, figsize=(10, 6.4), squeeze=False)
    for ax, ev in zip(axes[:, 0], out["events"]):
        d = pd.Timestamp(ev["date"])
        ax2 = ax.twinx()
        colors = {"rasuwa_bhotekoshi": "#1f4e79", "trishuli_betrawati": "#7f7f7f"}
        for bid in BASINS:
            q, r = series[(ev["id"], bid)]
            ax.plot(q.index, q.values, color=colors[bid], lw=1.6, label=f"GloFAS seamless_v4, {bid}")
            q2 = ev["basins"][bid]["q2_reanalysis_training_m3s"]
            if q2:
                ax.axhline(q2, color=colors[bid], ls=":", lw=0.9)
            if bid == "rasuwa_bhotekoshi":
                ax2.bar(r.index, r.rain.values, width=0.8, color="#5b9bd5", alpha=0.45, label="ERA5 rain, Rasuwa catchment (mm/day)")
        ax.axvline(d, color="#c0392b", lw=2)
        ax.annotate("reported flood", (d, ax.get_ylim()[1] * 0.92), color="#c0392b", fontsize=8, xytext=(4, 0),
                    textcoords="offset points")
        ax2.set_ylim(0, max(5, ax2.get_ylim()[1] * 2.5))
        ax2.invert_yaxis()
        ax2.set_ylabel("rain mm/day", fontsize=8)
        ax.set_ylabel("discharge m3/s", fontsize=8)
        title = {"rasuwa_2025_glof": "8 July 2025: glacial lake outburst above Rasuwagadhi",
                 "rasuwa_2026_flash_flood": "26 August 2026: Rasuwa flash flood and debris flow"}[ev["id"]]
        ax.set_title(title + " (dotted: 2-year level from reanalysis training years)", fontsize=9, loc="left")
        ax.tick_params(labelsize=7)
        ax2.tick_params(labelsize=7)
        if ev is out["events"][0]:
            h1, l1 = ax.get_legend_handles_labels()
            h2, l2 = ax2.get_legend_handles_labels()
            ax.legend(h1 + h2, l1 + l2, fontsize=7, loc="upper left")
    fig.suptitle("What daily GloFAS and ERA5 rainfall saw (lines, bars) vs when the floods happened (red). "
                 "Sources: report/sources.md", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=float)[:3000])
