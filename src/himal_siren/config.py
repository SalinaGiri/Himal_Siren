"""Project-wide paths, periods and seeds."""

from __future__ import annotations

import os
import random
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
REPORT = ROOT / "report"
BASINS_YAML = DATA / "basins.yaml"

SEED = 20261213

# GloFAS v4 reanalysis extent on the Open-Meteo Flood API (verified Dec 2026).
GLOFAS_MODEL = "consolidated_v4"
DISCHARGE_START = "1997-01-01"
DISCHARGE_END = "2025-05-31"

# ERA5 starts one year earlier so 30-day rolling features are defined from day one.
ERA5_MODEL = "era5"
ERA5_START = "1996-01-01"
ERA5_END = DISCHARGE_END

# Window used to rank GloFAS candidate cells by mean discharge. One monsoon and melt season
# (when river cells stand out most from hillslope cells) keeps the multi-cell request cheap.
CELL_SEARCH_START = "2019-06-01"
CELL_SEARCH_END = "2019-09-30"
CELL_SEARCH_RADIUS_DEG = 0.30
GLOFAS_GRID_DEG = 0.05
# A cell counts as a "river cell" if its mean flow is at least this fraction of the highest mean
# flow in the neighbourhood. Hillslope cells mostly carry under 5%. 10% (not 15%) is needed so the
# Kunhar (about 13% of the adjacent Jhelum) still counts as a river.
RIVER_CELL_FRACTION = 0.10

# Temporal splits. Discharge starts in 1997, so training is 1997 to 2014 (not 1990 to 2014).
TRAIN_START, TRAIN_END = "1997-01-01", "2014-12-31"
VAL_START, VAL_END = "2015-01-01", "2019-12-31"
TEST_START, TEST_END = "2020-01-01", DISCHARGE_END

# Validation thresholds.
MAX_GAP_DAYS = 3
MIN_YEARS = 25

ERA5_HOURLY_VARS = [
    "precipitation",
    "rain",
    "snowfall",
    "temperature_2m",
    "soil_moisture_0_to_7cm",
    "soil_moisture_7_to_28cm",
    "snow_depth",
]
# Upstream points only add catchment rainfall, so they request fewer variables (cheaper calls).
ERA5_UPSTREAM_VARS = ["precipitation", "rain", "snowfall"]

UNITS = {
    "discharge": "m3/s",
    "precipitation": "mm",
    "rain": "mm",
    "snowfall": "cm",
    "temperature_2m": "degC",
    "soil_moisture_0_to_7cm": "m3/m3",
    "soil_moisture_7_to_28cm": "m3/m3",
    "snow_depth": "m",
}


def set_seeds(seed: int = SEED) -> None:
    """Seed every RNG we use. Call at the start of every entry point."""
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
