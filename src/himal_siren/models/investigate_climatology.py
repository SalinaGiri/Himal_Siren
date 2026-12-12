"""Why does day-of-year climatology beat the classifier on event CSI? VALIDATION split only.

Every variant is chosen by the same pre-registered rule as the main evaluation: minimise
C x misses + false alarms on validation (C = CHOSEN_COST_RATIO). The test split is not read here.
Writes results/climatology_investigation.json.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from himal_siren import config as C
from himal_siren.models import common as M

SPLIT = "val"


def hold(alert: pd.Series, df: pd.DataFrame, k: int) -> pd.Series:
    """Keep an alert on for k more days after the last trigger (per basin), like the engine's hold."""
    if k == 0:
        return alert
    out = alert.copy()
    for _, g in df.groupby("basin_id"):
        a = alert.loc[g.sort_values("date").index].astype(int)
        out.loc[a.index] = a.rolling(k + 1, min_periods=1).max().astype(bool).values
    return out


def best(df, score, events, k=0, c=M.CHOSEN_COST_RATIO):
    rows = []
    for thr in M.THRESHOLD_GRID:
        s = M.evaluate_alerts(df, hold(score >= thr, df, k), events, SPLIT)
        rows.append((M.cost(s, c), -thr, float(thr), s))
    rows.sort(key=lambda r: (r[0], r[1]))
    cst, _, thr, s = rows[0]
    keep = ("events", "hits", "false_alarms", "pod", "far", "csi", "false_alarms_per_basin_season",
            "alert_day_fraction", "false_alert_days_per_basin_year")
    return {"threshold": thr, "cost": cst, **{k_: s[k_] for k_ in keep}}


def episodes_per_basin_season(df, alert):
    n, yrs = 0, 0
    for bid, g in df.groupby("basin_id"):
        r = g[M.mask(g, SPLIT)]
        n += len(M._episodes(pd.DatetimeIndex(r.date[alert.loc[r.index].values])))
        yrs += r.date.dt.year.nunique()
    return n / yrs


def main() -> dict:
    df = M.load_features()
    preds = pd.read_parquet(C.PROCESSED / "predictions.parquet")
    events = pd.read_csv(C.RESULTS / "events.csv")
    clim = M.climatology(df).clim_prob.fillna(0)
    model = pd.Series(0.0, index=df.index)
    model.loc[preds.index] = preds.prob_exceed
    out = {"split": "validation 2015 to 2019 only", "selection_rule": f"min {M.CHOSEN_COST_RATIO} x misses + false alarms"}

    base_m, base_c = best(df, model, events), best(df, clim, events)
    out["baseline"] = {"model": base_m, "climatology": base_c,
                       "episodes_per_basin_season": {
                           "model": episodes_per_basin_season(df, model >= base_m["threshold"]),
                           "climatology": episodes_per_basin_season(df, clim >= base_c["threshold"])}}
    # 1. hysteresis (hold) on the alert, as the deployed engine does
    out["hold_days"] = {str(k): {"model": best(df, model, events, k), "climatology": best(df, clim, events, k)}
                        for k in (0, 2, 4, 7)}
    # 2. blends
    out["blend"] = {str(w): best(df, w * model + (1 - w) * clim, events) for w in (0.0, 0.25, 0.5, 0.75, 1.0)}
    # 3. threshold chosen by max CSI instead of cost (for information only)
    csi_rows = []
    for thr in M.THRESHOLD_GRID:
        s = M.evaluate_alerts(df, model >= thr, events, SPLIT)
        csi_rows.append((s["csi"] or 0, float(thr), s["pod"], s["far"]))
    b = max(csi_rows)
    out["model_threshold_by_max_csi"] = {"csi": b[0], "threshold": b[1], "pod": b[2], "far": b[3]}
    # 4. per-basin: where does climatology win?
    per = {}
    for bid, g in df.groupby("basin_id"):
        gi = g.index
        sm = M.evaluate_alerts(df.loc[gi], (model >= base_m["threshold"]).loc[gi], events, SPLIT)
        sc = M.evaluate_alerts(df.loc[gi], (clim >= base_c["threshold"]).loc[gi], events, SPLIT)
        ev = events[(events.basin_id == bid) & (events.split == SPLIT)]
        dur = (pd.to_datetime(ev.end) - pd.to_datetime(ev.start)).dt.days + 1
        per[bid] = {"events": int(len(ev)), "median_event_days": float(dur.median()) if len(dur) else None,
                    "csi_model": sm["csi"], "csi_climatology": sc["csi"]}
    out["per_basin"] = per
    # pick the variant with the lowest validation cost
    cands = [("model, no hold", base_m)] + [(f"model, hold {k} d", v["model"]) for k, v in out["hold_days"].items() if k != "0"] \
        + [(f"blend w={w}", v) for w, v in out["blend"].items() if w not in ("0.0", "1.0")]
    name, v = min(cands, key=lambda x: x[1]["cost"])
    out["best_variant_on_validation"] = {"name": name, **v}
    (C.RESULTS / "climatology_investigation.json").write_text(json.dumps(out, indent=2, default=float))
    return out


if __name__ == "__main__":
    o = main()
    b = o["baseline"]
    print("VAL baseline model", {k: b["model"][k] for k in ("threshold", "cost", "pod", "far", "csi", "alert_day_fraction")})
    print("VAL baseline clim ", {k: b["climatology"][k] for k in ("threshold", "cost", "pod", "far", "csi", "alert_day_fraction")})
    print("episodes/basin-season", b["episodes_per_basin_season"])
    for k, v in o["hold_days"].items():
        print("hold", k, "model", {x: v["model"][x] for x in ("threshold", "cost", "csi", "pod", "far", "alert_day_fraction")},
              "clim", {x: v["climatology"][x] for x in ("cost", "csi")})
    for w, v in o["blend"].items():
        print("blend", w, {x: v[x] for x in ("threshold", "cost", "csi", "pod", "far", "alert_day_fraction")})
    print("max-csi", o["model_threshold_by_max_csi"])
    print("best", o["best_variant_on_validation"]["name"], o["best_variant_on_validation"]["cost"])
    for bid, v in o["per_basin"].items():
        print(bid, v)
