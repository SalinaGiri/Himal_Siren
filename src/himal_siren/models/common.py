"""Shared helpers: data loading, split masks, baselines, event scoring."""

from __future__ import annotations

import numpy as np
import pandas as pd

from himal_siren import config as C
from himal_siren.features.build import HORIZONS, feature_columns

LGB_PARAMS = dict(n_estimators=600, learning_rate=0.05, num_leaves=31, min_child_samples=50,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
                  random_state=C.SEED, verbose=-1, n_jobs=4)
QUANTILES = (0.1, 0.5, 0.9)
NOMINAL_COVERAGE = QUANTILES[-1] - QUANTILES[0]
LEAD_WINDOW_DAYS = 3  # an alert counts for an event if issued up to 3 days before its start
COST_RATIOS = (5, 10, 20)
CHOSEN_COST_RATIO = 10
THRESHOLD_GRID = np.round(np.arange(0.025, 0.975, 0.025), 3)


def load_features() -> pd.DataFrame:
    df = pd.read_parquet(C.PROCESSED / "features.parquet")
    return df.sort_values(["basin_id", "date"]).reset_index(drop=True)


def mask(df: pd.DataFrame, split: str, target: str | None = None) -> pd.Series:
    m = (df.split == split) & (~df.purged)
    if target is not None:
        m &= df[target].notna()
    return m


def features(df: pd.DataFrame) -> list[str]:
    return feature_columns(df)


# ---------------- baselines ----------------


def _circular_smooth(s: pd.Series, half: int) -> pd.Series:
    full = s.reindex(range(1, 367)).interpolate(limit_direction="both")
    ext = pd.concat([full.iloc[-half:], full, full.iloc[:half]]).reset_index(drop=True)
    sm = ext.rolling(2 * half + 1, center=True, min_periods=1).mean().iloc[half:-half]
    sm.index = range(1, 367)
    return sm


def climatology(df: pd.DataFrame) -> pd.DataFrame:
    """Per-basin day-of-year climatology from TRAINING rows only: scaled discharge for each
    horizon's target day, and the frequency of 'exceed in next 1 to 3 days'."""
    out = pd.DataFrame(index=df.index)
    for bid, g in df.groupby("basin_id"):
        tr = g[mask(g, "train")]
        doy_q = (tr.q_obs_t / (10 ** tr.log_scale)).groupby(tr.date.dt.dayofyear).mean()
        cq = _circular_smooth(doy_q, 7)
        cp = _circular_smooth(tr.y_exceed_1_3d.groupby(tr.date.dt.dayofyear).mean(), 15)
        for h in HORIZONS:
            tdoy = (g.date + pd.Timedelta(days=h)).dt.dayofyear
            out.loc[g.index, f"clim_qs_t{h}"] = cq.reindex(tdoy).values
        out.loc[g.index, "clim_prob"] = cp.reindex(g.date.dt.dayofyear).values
    return out


def rain_rule_thresholds(df: pd.DataFrame, pct: float) -> dict:
    thr = {}
    for bid, g in df.groupby("basin_id"):
        tr = g[mask(g, "train")]
        thr[bid] = (float(np.nanpercentile(tr.rain_sum_1d, pct)), float(np.nanpercentile(tr.rain_sum_3d, pct)))
    return thr


def rain_rule_alert(df: pd.DataFrame, thr: dict) -> pd.Series:
    a = pd.Series(False, index=df.index)
    for bid, (t1, t3) in thr.items():
        m = df.basin_id == bid
        a[m] = (df.loc[m, "rain_sum_1d"] > t1) | (df.loc[m, "rain_sum_3d"] > t3)
    return a


def persistence_alert(df: pd.DataFrame) -> pd.Series:
    return (df.q_lag1 * 10 ** df.log_scale) > df.q2


# ---------------- event scoring ----------------


def _episodes(dates: pd.DatetimeIndex) -> list[tuple]:
    if len(dates) == 0:
        return []
    dates = dates.sort_values()
    eps, s, last = [], dates[0], dates[0]
    for d in dates[1:]:
        if (d - last).days > 2:
            eps.append((s, last))
            s = d
        last = d
    eps.append((s, last))
    return eps


def score_events(rows: pd.DataFrame, alert: pd.Series, events: pd.DataFrame) -> dict:
    """Event-based scores for one basin and one split.

    rows: that basin's rows in the split (date column), alert: bool aligned to rows,
    events: catalog rows for that basin whose peak lies in the split.
    Hit: an alert issued between (start - LEAD_WINDOW_DAYS) and (peak - 1 day).
    Lead time: peak minus the first such alert, in days.
    False alarm: an alert episode (alert days at most 2 days apart) that overlaps no
    [start - LEAD_WINDOW_DAYS, end] window of any event.
    """
    adates = pd.DatetimeIndex(rows.date[alert.values])
    hits, misses, leads, per_event = 0, 0, [], []
    windows = []
    for ev in events.itertuples():
        s, p, e = pd.Timestamp(ev.start), pd.Timestamp(ev.peak), pd.Timestamp(ev.end)
        w0 = s - pd.Timedelta(days=LEAD_WINDOW_DAYS)
        windows.append((w0, e))
        inwin = adates[(adates >= w0) & (adates <= p - pd.Timedelta(days=1))]
        if len(inwin):
            hits += 1
            lead = (p - inwin.min()).days
            leads.append(lead)
            per_event.append({"peak": ev.peak, "hit": True, "lead_days": lead})
        else:
            misses += 1
            per_event.append({"peak": ev.peak, "hit": False, "lead_days": None})
    fa = 0
    eps = _episodes(adates)
    for a0, a1 in eps:
        if not any(a0 <= w1 and a1 >= w0 for w0, w1 in windows):
            fa += 1
    years = max(rows.date.dt.year.nunique(), 1)
    # descriptive only (never used for selection): how much of the time the method is on alert,
    # and how many alert days fall outside every event window. Episode counting alone flatters
    # methods that stay on alert for whole seasons.
    out_days = sum(1 for d in adates if not any(w0 <= d <= w1 for w0, w1 in windows))
    return {"hits": hits, "misses": misses, "false_alarms": fa, "episodes": len(eps), "leads": leads,
            "years": years, "per_event": per_event, "alert_days": len(adates), "days": len(rows),
            "alert_days_outside_events": out_days}


def summarise_scores(parts: list[dict]) -> dict:
    h = sum(p["hits"] for p in parts)
    m = sum(p["misses"] for p in parts)
    fa = sum(p["false_alarms"] for p in parts)
    ep = sum(p["episodes"] for p in parts)
    yrs = sum(p["years"] for p in parts)
    leads = [x for p in parts for x in p["leads"]]
    return {
        "events": h + m, "hits": h, "misses": m, "false_alarms": fa,
        "pod": h / (h + m) if h + m else None,
        "far": fa / ep if ep else None,
        "csi": h / (h + m + fa) if h + m + fa else None,
        "false_alarms_per_basin_season": fa / yrs if yrs else None,
        "median_lead_days": float(np.median(leads)) if leads else None,
        "median_lead_hours": float(np.median(leads)) * 24 if leads else None,
        "alert_day_fraction": (sum(p.get("alert_days", 0) for p in parts) / sum(p.get("days", 0) for p in parts))
        if sum(p.get("days", 0) for p in parts) else None,
        "false_alert_days_per_basin_year": sum(p.get("alert_days_outside_events", 0) for p in parts) / yrs if yrs else None,
    }


def evaluate_alerts(df: pd.DataFrame, alert: pd.Series, events: pd.DataFrame, split: str,
                    by_basin: bool = False):
    parts, per = [], {}
    for bid, g in df.groupby("basin_id"):
        rows = g[mask(g, split)]
        ev = events[(events.basin_id == bid) & (events.split == split)]
        sc = score_events(rows, alert.loc[rows.index], ev)
        parts.append(sc)
        per[bid] = summarise_scores([sc])
    out = summarise_scores(parts)
    return (out, per, parts) if by_basin else out


def cost(summary: dict, c: float) -> float:
    return c * summary["misses"] + summary["false_alarms"]


def nse(obs: np.ndarray, sim: np.ndarray) -> float:
    return float(1 - np.sum((sim - obs) ** 2) / np.sum((obs - obs.mean()) ** 2))


def kge(obs: np.ndarray, sim: np.ndarray) -> float:
    r = np.corrcoef(obs, sim)[0, 1]
    alpha = sim.std() / obs.std()
    beta = sim.mean() / obs.mean()
    return float(1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2))
