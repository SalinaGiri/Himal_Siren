"""Leakage tests (CLAUDE.md rule 1 and 2), on SYNTHETIC data so they run without the network.

Method: build features, then change every value AFTER a cutoff and build again. Any feature at
or before the cutoff that changes would be reading the future. Discharge may only be read up to
t-1, so for discharge we also change Q on the cutoff day itself. Rainfall may be read up to t.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from himal_siren.features import build as B

BASINS = [{"id": "syn_a", "glofas_cell": {"lat": 28.0, "lon": 85.0}},
          {"id": "syn_b", "glofas_cell": {"lat": 35.0, "lon": 72.0}}]


def synthetic(seed=0):
    rng = np.random.default_rng(seed)
    qd = pd.date_range("1997-01-01", "2024-12-31", freq="D")
    md = pd.date_range("1996-01-01", "2024-12-31", freq="D")
    q_rows, m_rows = [], []
    for k, b in enumerate(BASINS):
        season = 1 + 0.8 * np.sin(2 * np.pi * (qd.dayofyear - 120) / 365.25)
        q = 100 * (k + 1) * season * rng.lognormal(0, 0.3, len(qd))
        q_rows.append(pd.DataFrame({"basin_id": b["id"], "date": qd, "discharge": q}))
        m_rows.append(pd.DataFrame({
            "basin_id": b["id"], "date": md,
            "precipitation_sum": rng.gamma(0.5, 8, len(md)), "precip_max_1h": rng.gamma(0.5, 2, len(md)),
            "snowfall_sum": rng.gamma(0.2, 1, len(md)),
            "soil_moisture_0_to_7cm_mean": rng.uniform(0.1, 0.4, len(md)),
            "soil_moisture_7_to_28cm_mean": rng.uniform(0.1, 0.4, len(md)),
            "snow_depth_mean": rng.uniform(0, 1, len(md)), "temperature_2m_mean": rng.normal(10, 8, len(md)),
        }))
    return pd.concat(q_rows, ignore_index=True), pd.concat(m_rows, ignore_index=True)


@pytest.fixture(scope="module")
def base():
    q, m = synthetic()
    df, levels, _ = B.build(q, m, BASINS)
    return q, m, df, levels


@pytest.mark.parametrize("cutoff", ["2016-08-01", "2019-12-30", "2022-08-25"])
def test_features_do_not_use_future(base, cutoff):
    q, m, df, _ = base
    c = pd.Timestamp(cutoff)
    q2, m2 = q.copy(), m.copy()
    q2.loc[q2.date >= c, "discharge"] *= 7.0  # discharge: even day t itself is off limits
    met_cols = [x for x in m2.columns if x not in ("basin_id", "date")]
    m2.loc[m2.date > c, met_cols] = m2.loc[m2.date > c, met_cols] * 3 + 1  # meteorology after t
    df2, _, _ = B.build(q2, m2, BASINS)
    feats = B.feature_columns(df)
    # cutoffs after training: scales and flood levels are fixed, so every feature must match
    a = df.loc[df.date <= c, feats].reset_index(drop=True)
    b = df2.loc[df2.date <= c, feats].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_features_inside_training_do_not_use_future():
    """Cutoff inside training years. The training-period scale legitimately changes when training
    data change, so compare unscaled lagged discharge and the rainfall features."""
    q, m = synthetic(3)
    df, _, _ = B.build(q, m, BASINS)
    c = pd.Timestamp("2005-06-30")
    q2, m2 = q.copy(), m.copy()
    q2.loc[q2.date >= c, "discharge"] *= 5.0
    m2.loc[m2.date > c, "precipitation_sum"] += 50
    df2, _, _ = B.build(q2, m2, BASINS)
    # discharge features are divided by a training-period scale, which the perturbation changes;
    # undo by comparing unscaled lagged discharge
    for bid in ("syn_a", "syn_b"):
        s1 = df[(df.basin_id == bid) & (df.date <= c)]
        s2 = df2[(df2.basin_id == bid) & (df2.date <= c)]
        k1 = np.exp(s1.log_scale.iloc[0] * np.log(10))
        k2 = np.exp(s2.log_scale.iloc[0] * np.log(10))
        np.testing.assert_allclose((s1.q_lag1 * k1).values, (s2.q_lag1 * k2).values, rtol=1e-9, equal_nan=True)
        rain = [f for f in B.RAIN_DAY_T_FEATURES]
        pd.testing.assert_frame_equal(s1[rain].reset_index(drop=True), s2[rain].reset_index(drop=True))


def test_rain_day_t_is_allowed_but_discharge_day_t_is_not(base):
    q, m, df, _ = base
    c = pd.Timestamp("2021-06-15")
    m2 = m.copy()
    m2.loc[m2.date == c, "precipitation_sum"] += 100
    df2, _, _ = B.build(q, m2, BASINS)
    row = (df.date == c) & (df.basin_id == "syn_a")
    assert df2.loc[row, "rain_sum_1d"].iloc[0] == pytest.approx(df.loc[row, "rain_sum_1d"].iloc[0] + 100)
    q2 = q.copy()
    q2.loc[q2.date == c, "discharge"] *= 10
    df3, _, _ = B.build(q2, m, BASINS)
    feats = [f for f in B.feature_columns(df) if f.startswith("q_")]
    pd.testing.assert_frame_equal(df.loc[row, feats].reset_index(drop=True), df3.loc[row, feats].reset_index(drop=True))


def test_thresholds_and_scales_from_training_years_only(base):
    q, m, df, levels = base
    q2 = q.copy()
    q2.loc[q2.date > B.C.TRAIN_END, "discharge"] *= 20  # make val/test wildly bigger
    _, levels2, _ = B.build(q2, m, BASINS)
    for bid in levels:
        for k in ("q2", "q10", "scale_train_mean_q"):
            assert levels[bid][k] == pytest.approx(levels2[bid][k]), (bid, k)


def test_q10_above_q2(base):
    for lv in base[3].values():
        assert lv["q10"] > lv["q2"] > 0


def test_purged_rows_targets_stay_in_split(base):
    df = base[2]
    for end in (B.C.TRAIN_END, B.C.VAL_END):
        e = pd.Timestamp(end)
        kept = df[(~df.purged) & (df.date <= e) & (df.date > e - pd.Timedelta(days=10))]
        assert (kept.date + pd.Timedelta(days=max(B.HORIZONS)) <= e).all()
