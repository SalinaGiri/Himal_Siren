"""GloFAS v4 reanalysis river discharge via the Open-Meteo Flood API."""

from __future__ import annotations

import numpy as np
import pandas as pd

from himal_siren import config as C
from himal_siren.data.http import fetch_cached

FLOOD_API = "https://flood-api.open-meteo.com/v1/flood"


def neighbourhood(lat: float, lon: float, radius: float = C.CELL_SEARCH_RADIUS_DEG) -> list[tuple]:
    """GloFAS cell centres (0.05 deg grid, centres at x.x25 / x.x75) within `radius` of a point."""
    g = C.GLOFAS_GRID_DEG
    half = g / 2

    def snap(x: float) -> float:
        return np.floor(x / g) * g + half

    c_lat, c_lon = snap(lat), snap(lon)
    n = int(round(radius / g))
    cells = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            la, lo = round(c_lat + i * g, 4), round(c_lon + j * g, 4)
            if np.hypot(la - lat, lo - lon) <= radius + half:
                cells.append((la, lo))
    return cells


def _request(lats, lons, start, end) -> pd.DataFrame:
    params = {
        "latitude": ",".join(f"{x:.4f}" for x in lats),
        "longitude": ",".join(f"{x:.4f}" for x in lons),
        "daily": "river_discharge",
        "start_date": start,
        "end_date": end,
        "models": C.GLOFAS_MODEL,
        "timezone": "GMT",
    }
    return fetch_cached("glofas", FLOOD_API, params, block="daily")


def search_cells(lat: float, lon: float, radius: float) -> pd.DataFrame:
    """Rank neighbourhood cells by mean discharge over the search window (highest first)."""
    cells = neighbourhood(lat, lon, radius)
    df = _request([c[0] for c in cells], [c[1] for c in cells], C.CELL_SEARCH_START, C.CELL_SEARCH_END)
    col = "river_discharge"
    stats = (
        df.groupby(["location_id", "grid_lat", "grid_lon"])[col]
        .agg(mean_q="mean", max_q="max", n="count")
        .reset_index()
    )
    stats["dist_deg"] = np.hypot(stats.grid_lat - lat, stats.grid_lon - lon)
    return stats.sort_values("mean_q", ascending=False).reset_index(drop=True)


def download_cell(lat: float, lon: float) -> pd.DataFrame:
    df = _request([lat], [lon], C.DISCHARGE_START, C.DISCHARGE_END)
    out = df[["time", "river_discharge"]].rename(columns={"time": "date", "river_discharge": "discharge"})
    return out
