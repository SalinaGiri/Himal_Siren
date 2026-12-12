"""Data validation tests. Run `make data` first; these read data/processed and results/."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
import yaml

from himal_siren import config as C
from himal_siren.data import era5, glofas, http, quality
from himal_siren.data.basin_specs import BASIN_SPECS

BASIN_IDS = [b["id"] for b in BASIN_SPECS]


def _load(name: str) -> pd.DataFrame:
    path = C.PROCESSED / name
    if not path.exists():
        pytest.fail(f"{path} missing: run `make data` first")
    return pd.read_parquet(path)


@pytest.fixture(scope="module")
def discharge() -> pd.DataFrame:
    return _load("discharge_daily.parquet")


@pytest.fixture(scope="module")
def met() -> pd.DataFrame:
    return _load("era5_daily.parquet")


@pytest.fixture(scope="module")
def dq() -> dict:
    return json.loads((C.RESULTS / "data_quality.json").read_text())


# ---------- processed data ----------


def test_at_least_8_basins_both_countries(discharge):
    assert discharge.basin_id.nunique() >= 8
    countries = {b["country"] for b in BASIN_SPECS}
    assert {"Nepal", "Pakistan"} <= countries


@pytest.mark.parametrize("bid", BASIN_IDS)
def test_no_duplicate_dates(discharge, met, bid):
    assert not discharge[discharge.basin_id == bid].date.duplicated().any()
    assert not met[met.basin_id == bid].date.duplicated().any()


@pytest.mark.parametrize("bid", BASIN_IDS)
def test_no_long_gaps(discharge, met, bid):
    q = discharge[discharge.basin_id == bid]
    m = met[met.basin_id == bid]
    q_gaps = [g for g in quality.find_gaps(q.date, q.discharge.notna()) if g["days"] > C.MAX_GAP_DAYS]
    m_gaps = [
        g for g in quality.find_gaps(m.date, m.precipitation_sum.notna()) if g["days"] > C.MAX_GAP_DAYS
    ]
    assert not q_gaps, f"{bid} discharge gaps > {C.MAX_GAP_DAYS} d: {q_gaps}"
    assert not m_gaps, f"{bid} ERA5 gaps > {C.MAX_GAP_DAYS} d: {m_gaps}"


@pytest.mark.parametrize("bid", BASIN_IDS)
def test_discharge_non_negative(discharge, bid):
    q = discharge[discharge.basin_id == bid].discharge
    assert (q >= 0).all()


@pytest.mark.parametrize("bid", BASIN_IDS)
def test_more_than_25_years(discharge, bid):
    d = discharge[discharge.basin_id == bid].date
    years = (d.max() - d.min()).days / 365.25
    assert years > C.MIN_YEARS, f"{bid}: only {years:.1f} years"


def test_met_physically_plausible(met):
    assert (met.precipitation_sum.dropna() >= 0).all()
    assert (met.snowfall_sum.dropna() >= 0).all()
    assert (met.precip_max_1h.dropna() <= met.precipitation_sum.dropna() + 1e-6).all()
    assert met.temperature_2m_mean.dropna().between(-60, 50).all()
    for c in ["soil_moisture_0_to_7cm_mean", "soil_moisture_7_to_28cm_mean"]:
        assert met[c].dropna().between(0, 1).all(), c
    assert (met.snow_depth_mean.dropna() >= 0).all()


def test_met_covers_discharge_period(discharge, met):
    for bid in BASIN_IDS:
        q, m = discharge[discharge.basin_id == bid], met[met.basin_id == bid]
        assert m.date.min() <= q.date.min() - pd.Timedelta(days=30), bid
        assert m.date.max() >= q.date.max(), bid


def test_units_documented(dq):
    for var in ["discharge", *C.ERA5_HOURLY_VARS]:
        assert var in dq["units"], var


def test_basins_yaml_cells_inside_search_radius():
    doc = yaml.safe_load(C.BASINS_YAML.read_text())
    assert len(doc["basins"]) >= 8
    for b in doc["basins"]:
        d = np.hypot(b["glofas_cell"]["lat"] - b["station_coords"]["lat"],
                     b["glofas_cell"]["lon"] - b["station_coords"]["lon"])
        assert d <= C.CELL_SEARCH_RADIUS_DEG + C.GLOFAS_GRID_DEG, b["id"]
        assert b["glofas_cell_reason"]
    cells = [(b["glofas_cell"]["lat"], b["glofas_cell"]["lon"]) for b in doc["basins"]]
    assert len(set(cells)) == len(cells), "two basins share a GloFAS cell"


# ---------- unit tests on small synthetic inputs (no network) ----------


def test_find_gaps_synthetic():
    dates = pd.Series(pd.date_range("2000-01-01", periods=10))
    ok = pd.Series([True, True, False, False, False, False, True, False, True, True])
    gaps = quality.find_gaps(dates, ok)
    assert gaps == [
        {"start": "2000-01-03", "end": "2000-01-06", "days": 4},
        {"start": "2000-01-08", "end": "2000-01-08", "days": 1},
    ]
    # missing dates count as gaps too
    gaps2 = quality.find_gaps(dates.drop([4, 5]))
    assert gaps2 == [{"start": "2000-01-05", "end": "2000-01-06", "days": 2}]


def test_neighbourhood_geometry():
    cells = glofas.neighbourhood(34.646, 72.022, 0.15)
    assert len(cells) > 20
    for la, lo in cells:
        for x in (la, lo):  # cell centres sit at x.x25 / x.x75
            k = (x - 0.025) / 0.05
            assert abs(k - round(k)) < 1e-6
        assert np.hypot(la - 34.646, lo - 72.022) <= 0.15 + 0.025 + 1e-9


def test_catchment_daily_aggregation_synthetic():
    t = pd.date_range("2001-01-01", periods=48, freq="h")
    a = pd.DataFrame({"time": t, "precipitation": 1.0, "rain": 1.0, "snowfall": 0.0,
                      "temperature_2m": np.r_[np.zeros(24), np.ones(24) * 10],
                      "soil_moisture_0_to_7cm": 0.3, "soil_moisture_7_to_28cm": 0.35, "snow_depth": 0.0})
    b = pd.DataFrame({"time": t, "precipitation": 3.0, "rain": 3.0, "snowfall": 0.0})
    b.loc[5, "precipitation"] = 13.0  # one intense hour at the upstream point
    d = era5.catchment_daily([a, b])
    assert len(d) == 2
    # catchment mean hourly = 2 mm, except hour 5 = 7 mm
    assert d.precipitation_sum.iloc[0] == pytest.approx(2 * 24 + 5)
    assert d.precip_max_1h.iloc[0] == pytest.approx(7.0)
    assert d.temperature_2m_mean.tolist() == [0.0, 10.0]


def test_cache_is_idempotent(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(http, "RAW", tmp_path)
    monkeypatch.setattr(http, "get_json", lambda e, p: calls.append(1) or [
        {"latitude": 1.0, "longitude": 2.0, "elevation": 3, "daily": {"time": ["2000-01-01"], "x": [1.5]}}
    ])
    first = http.fetch_cached("t", "https://example.invalid", {"a": 1}, "daily")
    second = http.fetch_cached("t", "https://example.invalid", {"a": 1}, "daily")
    assert len(calls) == 1
    pd.testing.assert_frame_equal(first, second)


def test_no_feature_is_entirely_missing():
    p = C.PROCESSED / "features.parquet"
    if not p.exists():
        pytest.skip("run make features")
    from himal_siren.features.build import feature_columns

    df = pd.read_parquet(p)
    for c in feature_columns(df):
        assert df[c].notna().any(), f"{c} is all NaN"
        assert df[c].dtype.kind in "fiub", f"{c} has dtype {df[c].dtype}"
