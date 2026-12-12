"""`make features`: leakage-safe features, flood labels, event catalog and splits.

Timing convention (CLAUDE.md rule 1). A row for day t is a forecast issued at the end of day t:
- discharge features use Q up to t-1 only (GloFAS daily means are not final until the day ends,
  and gauges relay late, so we do not assume Q(t) is known);
- rainfall features use observed rainfall up to and including day t ("uses day t");
- soil moisture, snow and temperature use data up to t-1.
Targets: Q(t+1), Q(t+2), Q(t+3) and "Q exceeds the 2-year level on any of t+1..t+3".

Flood levels (2-year and 10-year) come from a Gumbel fit to annual maxima of TRAINING years only.
Scales used to normalise each basin (training-period mean Q) also come from training years only.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import yaml
from scipy import stats

from himal_siren import config as C

HORIZONS = (1, 2, 3)
RAIN_WINDOWS = (1, 3, 7, 14, 30)
PURGE_DAYS = max(HORIZONS)  # drop rows whose targets cross into the next split


def gumbel_levels(q: pd.Series, train_start: str = C.TRAIN_START, train_end: str = C.TRAIN_END) -> dict:
    """2- and 10-year return levels from a Gumbel fit to training-year annual maxima."""
    tr = q[train_start:train_end]
    am = tr.groupby(tr.index.year).max()
    am = am[tr.groupby(tr.index.year).count() >= 300]  # complete years only
    loc, scale = stats.gumbel_r.fit(am.values)
    return {
        "q2": float(stats.gumbel_r.ppf(1 - 1 / 2, loc, scale)),
        "q10": float(stats.gumbel_r.ppf(1 - 1 / 10, loc, scale)),
        "n_years": int(len(am)),
        "gumbel_loc": float(loc),
        "gumbel_scale": float(scale),
    }


def split_of(dates: pd.Series) -> pd.Series:
    s = pd.Series("test", index=dates.index)
    s[dates <= C.VAL_END] = "val"
    s[dates <= C.TRAIN_END] = "train"
    return s


def basin_features(q: pd.Series, met: pd.DataFrame, scale: float) -> pd.DataFrame:
    """Features for one basin. q: discharge indexed by date. met: ERA5 daily indexed by date."""
    idx = q.index
    m = met.reindex(pd.date_range(met.index.min(), idx.max(), freq="D"))
    f = pd.DataFrame(index=idx)
    qs = q / scale  # scale-free discharge so one model can pool basins
    lag = qs.shift(1)  # Q(t-1)
    for k in (1, 2, 3, 5, 7, 14):
        f[f"q_lag{k}"] = qs.shift(k)
    f["q_log_lag1"] = np.log1p(lag)
    f["q_rise_1d"] = lag - qs.shift(2)
    f["q_rise_3d_ratio"] = lag / qs.shift(4) - 1
    f["q_mean_7d"] = lag.rolling(7).mean()
    f["q_max_30d"] = lag.rolling(30).max()

    p = m["precipitation_sum"]
    for w in RAIN_WINDOWS:  # uses day t (observed rainfall)
        f[f"rain_sum_{w}d"] = p.rolling(w).sum().reindex(idx)
    f["rain_max_1h_t"] = m["precip_max_1h"].reindex(idx)
    f["rain_max_1h_3d"] = m["precip_max_1h"].rolling(3).max().reindex(idx)
    f["snowfall_sum_3d"] = m["snowfall_sum"].rolling(3).sum().reindex(idx)

    prev = m.shift(1)  # everything below uses t-1 or earlier
    f["sm_0_7_lag1"] = prev["soil_moisture_0_to_7cm_mean"].reindex(idx)
    f["sm_7_28_lag1"] = prev["soil_moisture_7_to_28cm_mean"].reindex(idx)
    # snow depth: Open-Meteo's `era5` model returns null snow_depth everywhere, so we use a 30-day
    # snowfall accumulation (to t-1) as a snowpack proxy instead
    f["snowfall_sum_30d_lag1"] = prev["snowfall_sum"].rolling(30).sum().reindex(idx)
    f["t_mean_lag1"] = prev["temperature_2m_mean"].reindex(idx)
    dd = prev["temperature_2m_mean"].clip(lower=0)
    f["degree_days_7d"] = dd.rolling(7).sum().reindex(idx)
    f["degree_days_30d"] = dd.rolling(30).sum().reindex(idx)

    doy = idx.dayofyear
    f["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    f["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    return f


RAIN_DAY_T_FEATURES = [f"rain_sum_{w}d" for w in RAIN_WINDOWS] + ["rain_max_1h_t", "rain_max_1h_3d", "snowfall_sum_3d"]


def targets(q: pd.Series, scale: float, q2: float) -> pd.DataFrame:
    t = pd.DataFrame(index=q.index)
    for h in HORIZONS:
        t[f"y_q_t{h}"] = q.shift(-h)
        t[f"y_qs_t{h}"] = q.shift(-h) / scale
    fut = pd.concat([q.shift(-h) for h in HORIZONS], axis=1)
    t["y_exceed_1_3d"] = (fut.max(axis=1) > q2).astype(float)
    t.loc[fut.isna().any(axis=1), "y_exceed_1_3d"] = np.nan
    return t


def event_catalog(q: pd.Series, q2: float, q10: float, bid: str, merge_gap: int = 3) -> list[dict]:
    """Runs of Q > q2 (gaps of up to merge_gap days merged): start, peak, end, peak Q."""
    above = q > q2
    events, start, last = [], None, None
    for d, a in above.items():
        if a:
            if start is None:
                start = d
            elif (d - last).days > merge_gap + 1:
                events.append((start, last))
                start = d
            last = d
    if start is not None:
        events.append((start, last))
    out = []
    for s, e in events:
        seg = q[s:e]
        out.append({
            "basin_id": bid, "start": s.strftime("%Y-%m-%d"), "peak": seg.idxmax().strftime("%Y-%m-%d"),
            "end": e.strftime("%Y-%m-%d"), "peak_q": round(float(seg.max()), 2),
            "peak_over_q2": round(float(seg.max() / q2), 3), "exceeds_q10": bool(seg.max() > q10),
            "split": split_of(pd.Series([seg.idxmax()])).iloc[0],
        })
    return out


def build(discharge: pd.DataFrame, met: pd.DataFrame, basins: list[dict]):
    static = {b["id"]: b for b in basins}
    frames, levels, events = [], {}, []
    for bid, g in discharge.groupby("basin_id"):
        q = g.set_index("date")["discharge"].asfreq("D")
        lv = gumbel_levels(q)
        scale = float(q[C.TRAIN_START:C.TRAIN_END].mean())
        lv["scale_train_mean_q"] = scale
        levels[bid] = lv
        mb = met[met.basin_id == bid].set_index("date").drop(columns="basin_id")
        f = basin_features(q, mb, scale)
        b = static[bid]
        f["lat"] = b["glofas_cell"]["lat"]
        f["lon"] = b["glofas_cell"]["lon"]
        f["log_scale"] = np.log10(scale)  # training-period mean flow
        f["q2_over_scale"] = lv["q2"] / scale
        t = targets(q, scale, lv["q2"])
        df = pd.concat([f, t], axis=1)
        df["q_obs_t"] = q  # for plotting and persistence checks only, never a feature
        df["basin_id"] = bid
        df["q2"], df["q10"] = lv["q2"], lv["q10"]
        frames.append(df.reset_index().rename(columns={"index": "date"}))
        events += event_catalog(q, lv["q2"], lv["q10"], bid)
    out = pd.concat(frames, ignore_index=True)
    out["split"] = split_of(out["date"])
    # purge: rows within PURGE_DAYS of a split boundary have targets in the next split
    purge = pd.Series(False, index=out.index)
    for end in (C.TRAIN_END, C.VAL_END):
        e = pd.Timestamp(end)
        purge |= (out["date"] > e - pd.Timedelta(days=PURGE_DAYS)) & (out["date"] <= e)
    out["purged"] = purge
    return out, levels, pd.DataFrame(events)


FEATURE_COLS_EXCLUDE = {"date", "basin_id", "split", "purged", "q_obs_t", "q2", "q10"}


def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in FEATURE_COLS_EXCLUDE and not c.startswith("y_")]


def main() -> None:
    C.set_seeds()
    discharge = pd.read_parquet(C.PROCESSED / "discharge_daily.parquet")
    met = pd.read_parquet(C.PROCESSED / "era5_daily.parquet")
    basins = yaml.safe_load(C.BASINS_YAML.read_text())["basins"]
    df, levels, events = build(discharge, met, basins)
    df.to_parquet(C.PROCESSED / "features.parquet", index=False)
    (C.RESULTS / "flood_levels.json").write_text(json.dumps(levels, indent=2))
    events.to_csv(C.RESULTS / "events.csv", index=False)
    meta = {
        "n_rows": int(len(df)),
        "features": feature_columns(df),
        "features_using_day_t": RAIN_DAY_T_FEATURES,
        "splits": {s: int((df.split == s).sum()) for s in ("train", "val", "test")},
        "purged_rows": int(df.purged.sum()),
        "events_per_split": events.groupby("split").size().to_dict() if len(events) else {},
        "periods": {"train": [C.TRAIN_START, C.TRAIN_END], "val": [C.VAL_START, C.VAL_END],
                    "test": [C.TEST_START, C.TEST_END]},
    }
    (C.RESULTS / "features_meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps({k: meta[k] for k in ("n_rows", "splits", "purged_rows", "events_per_split")}, indent=2))


if __name__ == "__main__":
    main()
