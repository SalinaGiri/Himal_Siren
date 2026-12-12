"""ERA5 hourly meteorology via the Open-Meteo Historical Weather API, aggregated to daily (UTC)."""

from __future__ import annotations

import pandas as pd

from himal_siren import config as C
from himal_siren.data.http import fetch_cached

ARCHIVE_API = "https://archive-api.open-meteo.com/v1/archive"
ERA5_GRID_DEG = 0.25
CHUNK_YEARS = 6


def snap(x: float) -> float:
    """ERA5 grid node nearest to x (Open-Meteo returns the nearest node anyway; snapping lets us
    de-duplicate points that fall in the same cell)."""
    return round(round(x / ERA5_GRID_DEG) * ERA5_GRID_DEG, 4)


def _chunks(start: str, end: str):
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    y = s.year
    while y <= e.year:
        cs = max(s, pd.Timestamp(f"{y}-01-01"))
        ce = min(e, pd.Timestamp(f"{y + CHUNK_YEARS - 1}-12-31"))
        yield cs.strftime("%Y-%m-%d"), ce.strftime("%Y-%m-%d")
        y += CHUNK_YEARS


def download_point(lat: float, lon: float, variables: list[str]) -> pd.DataFrame:
    """Hourly series for one ERA5 node, all chunks, cached chunk by chunk."""
    parts = []
    for cs, ce in _chunks(C.ERA5_START, C.ERA5_END):
        params = {
            "latitude": f"{lat:.4f}",
            "longitude": f"{lon:.4f}",
            "start_date": cs,
            "end_date": ce,
            "hourly": ",".join(variables),
            "models": C.ERA5_MODEL,
            "timezone": "GMT",
        }
        parts.append(fetch_cached("era5", ARCHIVE_API, params, block="hourly"))
    df = pd.concat(parts, ignore_index=True).drop(columns=["location_id"])
    return df.drop_duplicates("time").sort_values("time").reset_index(drop=True)


def catchment_daily(points: list[pd.DataFrame]) -> pd.DataFrame:
    """Combine points into one daily catchment series.

    - precipitation, rain, snowfall: catchment mean of all points (hourly), then daily sum.
    - precip_max_1h: max over the day of the catchment-mean hourly precipitation (intensity).
    - temperature, soil moisture, snow depth: primary point (first in the list), daily mean;
      temperature also daily min and max.
    """
    primary = points[0].set_index("time")
    water = ["precipitation", "rain", "snowfall"]
    stacked = pd.concat([p.set_index("time")[water] for p in points], keys=range(len(points)))
    hourly_mean = stacked.groupby(level=1).mean()  # mean across points, NaN-aware
    day = hourly_mean.index.floor("D")

    out = hourly_mean.groupby(day).sum(min_count=1)
    out = out.rename(columns={c: f"{c}_sum" for c in water})
    out["precip_max_1h"] = hourly_mean["precipitation"].groupby(day).max()
    out["precip_hours_valid"] = hourly_mean["precipitation"].groupby(day).count()

    pday = primary.index.floor("D")
    t = primary["temperature_2m"].groupby(pday)
    out["temperature_2m_mean"] = t.mean()
    out["temperature_2m_min"] = t.min()
    out["temperature_2m_max"] = t.max()
    for v in ["soil_moisture_0_to_7cm", "soil_moisture_7_to_28cm", "snow_depth"]:
        # ERA5 has tiny negative values (to about -0.004) over very dry soils (e.g. the Kabul point):
        # a reanalysis artifact, clipped to 0 here so physical bounds hold.
        out[f"{v}_mean"] = primary[v].clip(lower=0).groupby(pday).mean()
    out.index.name = "date"
    return out.reset_index()
