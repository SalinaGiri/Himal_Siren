"""Leakage checks for the flash flood risk index, on SYNTHETIC data (no network)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from himal_siren.features import flash_index as F


def _synthetic_met(seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("1997-01-01", "2022-12-31", freq="D")
    n = len(dates)
    rain = rng.gamma(0.4, 6.0, n)
    return pd.DataFrame({
        "basin_id": "synthetic",
        "date": dates,
        "precipitation_sum": rain,
        "precip_max_1h": rain * rng.uniform(0.1, 0.5, n),
        "soil_moisture_0_to_7cm_mean": rng.uniform(0.1, 0.45, n),
    })


def test_thresholds_use_training_years_only():
    met = _synthetic_met()
    base = F.compute(met)
    perturbed = met.copy()
    after = perturbed.date > "2014-12-31"
    perturbed.loc[after, ["precipitation_sum", "precip_max_1h"]] *= 50  # wild post-training values
    out = F.compute(perturbed)
    train = base.date <= "2014-12-31"
    pd.testing.assert_series_equal(base.loc[train, "level"], out.loc[train, "level"])
    pd.testing.assert_series_equal(base.loc[train, "intensity"], out.loc[train, "intensity"])


def test_index_at_t_ignores_future():
    met = _synthetic_met(1)
    base = F.compute(met)
    cut = pd.Timestamp("2021-06-10")
    perturbed = met.copy()
    fut = perturbed.date > cut
    perturbed.loc[fut, ["precipitation_sum", "precip_max_1h", "soil_moisture_0_to_7cm_mean"]] = 0.99
    out = F.compute(perturbed)
    past = base.date <= cut
    pd.testing.assert_frame_equal(base[past], out[past])


def test_antecedent_uses_previous_day_soil_moisture():
    met = _synthetic_met(2)
    perturbed = met.copy()
    # a test-period day, so the training-year percentile thresholds are unaffected
    i = int(met.index[met.date == "2020-06-01"][0])
    perturbed.loc[i, "soil_moisture_0_to_7cm_mean"] = 0.0  # change day i only
    a, b = F.compute(met), F.compute(perturbed)
    assert a.loc[i, "antecedent"] == b.loc[i, "antecedent"]  # day i does not see its own soil moisture
    assert a.loc[i + 1, "antecedent"] != b.loc[i + 1, "antecedent"]
