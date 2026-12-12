"""Edge layer: SYNTHETIC simulator reproducibility, physics sanity, int8 vs float parity."""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd
import pytest

from himal_siren import config as C
from himal_siren.edge import simulator as S

os.environ.setdefault("TF_USE_LEGACY_KERAS", "1")


def rain(seed=0, hours=24 * 20):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-07-01", periods=hours, freq="h")
    return pd.Series(rng.gamma(0.3, 3.0, hours) * (rng.random(hours) < 0.3), index=idx)


def test_simulator_reproducible_with_seed():
    a = S.simulate(rain(), 42, sensor=S.Sensor(survive_stage_m=2.0))["frame"]
    b = S.simulate(rain(), 42, sensor=S.Sensor(survive_stage_m=2.0))["frame"]
    pd.testing.assert_frame_equal(a, b)
    c = S.simulate(rain(), 43)["frame"]
    assert not a.reading.equals(c.reading)


def test_frame_is_labelled_synthetic():
    assert S.simulate(rain(), 1)["frame"].attrs["synthetic"] is True


def test_mass_balance_and_monotone_rating():
    cat = S.Catchment()
    r = rain(1, 24 * 60)
    f = S.runoff(r, cat)
    vol_out = ((f.q_rain - cat.q_base) * S.DT_MIN * 60).sum() / (cat.area_km2 * 1e6) * 1000  # mm
    assert 0 < vol_out <= r.sum() * cat.c_max + 1e-6
    q = np.linspace(0, 500, 50)
    assert np.all(np.diff(S.stage(q, cat)) > 0)


def test_glof_pulse_without_rain_and_washout_silence():
    idx = pd.date_range("2021-06-01", periods=24 * 5, freq="h")
    dry = pd.Series(0.0, index=idx)
    g = {"t0": pd.Timestamp("2021-06-03 06:00"), "q_peak": 300.0, "rise_h": 1.0}
    f = S.simulate(dry, 0, glof=g, sensor=S.Sensor(survive_stage_m=1.5, battery_dropouts_per_month=0))["frame"]
    assert f.rain_mmh.sum() == 0 and f.q.max() > 250
    w = f.attrs["washed_at_step"]
    assert w is not None and f.reading.iloc[w:].isna().all()


@pytest.mark.skipif(not (C.ROOT / "firmware" / "himal_node" / "surge_model.tflite").exists(), reason="run make edge")
def test_int8_parity_with_float_within_tolerance():
    m = json.loads((C.RESULTS / "edge_metrics.json").read_text())
    p = m["float_vs_int8"]
    assert p["mean_abs_prob_diff"] < 0.02
    assert p["max_abs_prob_diff"] < 0.15
    assert p["decision_agreement_at_float_thr"] > 0.99
    assert abs(p["auc_float"] - p["auc_int8"]) < 0.02
    assert m["model"]["tflite_int8_bytes"] < 64 * 1024  # comfortably inside ESP32 flash and SRAM
    assert "SYNTHETIC" in m
