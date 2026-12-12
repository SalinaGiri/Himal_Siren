"""Rainfall-driven flash flood risk index, and a qualitative case study on known events.

Index for basin b on day t (all thresholds are per-basin percentiles of TRAINING years only,
1997 to 2014; they were fixed before looking at any event and are not tuned on them):

  intensity_t  = max(pctile of precip_max_1h on day t, pctile of 24 h precipitation on day t)
  antecedent_t = pctile of 0 to 7 cm soil moisture on day t-1 (wetness before today's rain)
  HIGH      if intensity_t >= 99 and antecedent_t >= 75
  ELEVATED  if intensity_t >= 95 and antecedent_t >= 50
  LOW       otherwise

Leakage note: day t rainfall is observed (rule 1 exception, "uses day t"); soil moisture uses t-1.
Because the index uses same-day rain, it is a nowcast: it can warn hours before a flash flood
peak, not days. A "day before" variant using only t-1 rainfall is reported too.

The case study is qualitative: it shows whether the index would have flagged each event, next to
how often the index fires in ordinary years (the false-alarm context). It is not a skill score.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from himal_siren import config as C
from himal_siren.data.events import KNOWN_EVENTS

HIGH_INT, HIGH_ANT = 99.0, 75.0
ELEV_INT, ELEV_ANT = 95.0, 50.0
CASE_STUDY_EVENTS = ["swat_2022", "melamchi_2021"]  # the two asked for; others shown for context
LEVELS = ["LOW", "ELEVATED", "HIGH"]


def _pctile_fn(train: pd.Series):
    """Map values to percentiles of the training distribution (0 to 100)."""
    ref = np.sort(train.dropna().values)

    def f(x: pd.Series) -> pd.Series:
        return pd.Series(np.searchsorted(ref, x.values, side="right") / len(ref) * 100, index=x.index)

    return f


def compute(met: pd.DataFrame) -> pd.DataFrame:
    """Daily index for every basin. Thresholds from training years only."""
    out = []
    for bid, g in met.groupby("basin_id"):
        g = g.sort_values("date").set_index("date")
        train = g[C.TRAIN_START : C.TRAIN_END]
        p1h = _pctile_fn(train["precip_max_1h"])
        p24 = _pctile_fn(train["precipitation_sum"])
        psm = _pctile_fn(train["soil_moisture_0_to_7cm_mean"])
        df = pd.DataFrame(index=g.index)
        df["intensity"] = np.maximum(p1h(g["precip_max_1h"]), p24(g["precipitation_sum"]))
        df["antecedent"] = psm(g["soil_moisture_0_to_7cm_mean"]).shift(1)  # t-1 only
        df["level"] = _level(df["intensity"], df["antecedent"])
        # day-before variant: rain of t-1 and soil moisture of t-2, so it is known at the start of day t
        df["level_day_before"] = _level(df["intensity"].shift(1), df["antecedent"].shift(1))
        df.insert(0, "basin_id", bid)
        out.append(df.reset_index())
    return pd.concat(out, ignore_index=True)


def _level(intensity: pd.Series, antecedent: pd.Series) -> pd.Series:
    lv = pd.Series("LOW", index=intensity.index)
    lv[(intensity >= ELEV_INT) & (antecedent >= ELEV_ANT)] = "ELEVATED"
    lv[(intensity >= HIGH_INT) & (antecedent >= HIGH_ANT)] = "HIGH"
    return lv


def case_study(idx: pd.DataFrame) -> dict:
    res = {"definition": __doc__.strip().split("\n\n")[1], "events": [], "base_rates": {}}
    for bid, g in idx.groupby("basin_id"):
        g = g.set_index("date")
        rates = {}
        for name, (a, b) in {"train": (C.TRAIN_START, C.TRAIN_END), "validation": (C.VAL_START, C.VAL_END),
                             "test": (C.TEST_START, C.TEST_END)}.items():
            w = g[a:b]
            yrs = max((w.index.max() - w.index.min()).days / 365.25, 1e-9)
            rates[name] = {
                "high_days_per_year": round(float((w.level == "HIGH").sum() / yrs), 2),
                "elevated_or_high_days_per_year": round(float((w.level != "LOW").sum() / yrs), 2),
            }
        res["base_rates"][bid] = rates
    for ev in KNOWN_EVENTS:
        for bid in ev["basins"]:
            g = idx[idx.basin_id == bid].set_index("date")
            d = pd.Timestamp(ev["reported_date"])
            w = g[d - pd.Timedelta(days=7) : d + pd.Timedelta(days=1)]
            if w.empty:
                continue

            def first(col: str, lvls: tuple) -> str | None:
                hit = w[(w[col].isin(lvls)) & (w.index <= d)]
                return hit.index.min().strftime("%Y-%m-%d") if len(hit) else None

            res["events"].append({
                "event": ev["id"],
                "basin": bid,
                "reported_date": ev["reported_date"],
                "mechanism": ev["mechanism"],
                "case_study": ev["id"] in CASE_STUDY_EVENTS,
                "max_level_on_or_before_reported_date": max(
                    w[w.index <= d].level, key=LEVELS.index, default="LOW"),
                "first_high": first("level", ("HIGH",)),
                "first_elevated_or_high": first("level", ("HIGH", "ELEVATED")),
                "day_before_variant_max_level": max(
                    w[w.index <= d].level_day_before, key=LEVELS.index, default="LOW"),
                "daily": [
                    {"date": t.strftime("%Y-%m-%d"), "intensity_pctile": round(float(r.intensity), 1),
                     "antecedent_pctile": None if pd.isna(r.antecedent) else round(float(r.antecedent), 1),
                     "level": r.level}
                    for t, r in w.iterrows()
                ],
            })
    return res


def to_markdown(res: dict) -> str:
    lines = [
        "# Rainfall-driven flash flood risk index: qualitative case study",
        "",
        "Generated from `results/flash_index_case_study.json`. Thresholds are training-year "
        "(1997 to 2014) percentiles per basin, fixed in advance, not tuned on these events. "
        "This is a case study, not a skill score.",
        "",
        "```",
        res["definition"],
        "```",
        "",
        "| Event | Basin | Case study | Max level up to reported date | First HIGH | First ELEVATED+ | "
        "Day-before variant | HIGH days/yr (train) | ELEVATED+ days/yr (train) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for e in res["events"]:
        br = res["base_rates"][e["basin"]]["train"]
        lines.append(
            f"| {e['event']} | {e['basin']} | {'yes' if e['case_study'] else 'context'} | "
            f"**{e['max_level_on_or_before_reported_date']}** | {e['first_high'] or ''} | "
            f"{e['first_elevated_or_high'] or ''} | {e['day_before_variant_max_level']} | "
            f"{br['high_days_per_year']} | {br['elevated_or_high_days_per_year']} |"
        )
    lines += ["", "Daily detail (7 days before to 1 day after the reported date):", ""]
    for e in res["events"]:
        if not e["case_study"]:
            continue
        lines += [f"### {e['event']} at {e['basin']}", "", "| Date | Intensity pctile | Antecedent pctile | Level |",
                  "|---|---|---|---|"]
        lines += [f"| {d['date']} | {d['intensity_pctile']} | {d['antecedent_pctile']} | {d['level']} |"
                  for d in e["daily"]]
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    C.set_seeds()
    met = pd.read_parquet(C.PROCESSED / "era5_daily.parquet")
    idx = compute(met)
    idx.to_parquet(C.PROCESSED / "flash_index_daily.parquet", index=False)
    res = case_study(idx)
    (C.RESULTS / "flash_index_case_study.json").write_text(json.dumps(res, indent=2))
    (C.RESULTS / "flash_index_case_study.md").write_text(to_markdown(res))
    print(to_markdown(res).split("Daily detail")[0])


if __name__ == "__main__":
    main()
