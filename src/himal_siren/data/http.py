"""Cached, rate-limited, retrying HTTP client for the keyless Open-Meteo APIs.

Every response is cached under data/raw/<namespace>/<key>.parquet. The key is a hash of the
endpoint and parameters, so re-running is idempotent and resumes after an interruption.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

import pandas as pd
import requests

from himal_siren.config import RAW

log = logging.getLogger(__name__)

MIN_INTERVAL_S = 1.0  # polite spacing between live requests
MAX_RETRIES = 6
TIMEOUT_S = 180
# Free tier: 600 calls/min, 5,000/hour, 10,000/day, where long requests count as several calls.
# We pace on an estimated weight and stay a little under the limits.
MINUTE_BUDGET = 550.0
HOUR_BUDGET = 4800.0


class DailyQuotaExceeded(RuntimeError):
    """Raised when Open-Meteo reports the daily free-tier limit. Re-run later to resume."""


_last_call = 0.0
_spent: list[tuple[float, float]] = []  # (monotonic time, weight) of live calls


def estimate_weight(params: dict) -> float:
    """Open-Meteo call weight: locations x max(1, days/14) x max(0.1, variables/10).
    Approximation of the published rule, used only for pacing."""
    n_loc = len(str(params.get("latitude", "")).split(","))
    days = (pd.Timestamp(params["end_date"]) - pd.Timestamp(params["start_date"])).days + 1
    n_var = sum(len(str(params[k]).split(",")) for k in ("hourly", "daily") if k in params)
    return n_loc * max(1.0, days / 14) * max(0.1, n_var / 10)


def _pace(weight: float) -> None:
    while True:
        now = time.monotonic()
        _spent[:] = [(t, w) for t, w in _spent if now - t < 3600]
        minute = sum(w for t, w in _spent if now - t < 60)
        hour = sum(w for _, w in _spent)
        if minute + weight <= MINUTE_BUDGET and hour + weight <= HOUR_BUDGET:
            _spent.append((now, weight))
            return
        if hour + weight > HOUR_BUDGET:
            log.info("pacing: hourly budget used (%.0f), waiting 5 min", hour)
            time.sleep(300)
        else:
            time.sleep(10)


def cache_path(namespace: str, endpoint: str, params: dict) -> Path:
    blob = json.dumps({"endpoint": endpoint, "params": params}, sort_keys=True)
    key = hashlib.sha1(blob.encode()).hexdigest()[:16]
    return RAW / namespace / f"{key}.parquet"


def get_json(endpoint: str, params: dict) -> list[dict]:
    """GET with exponential backoff. Always returns a list of location payloads."""
    global _last_call
    delay = 5.0
    _pace(estimate_weight(params))
    attempt = 0
    while attempt < MAX_RETRIES:
        attempt += 1
        wait = MIN_INTERVAL_S - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        try:
            r = requests.get(endpoint, params=params, timeout=TIMEOUT_S)
        except requests.RequestException as exc:
            log.warning("request error (%s), attempt %d/%d", exc, attempt, MAX_RETRIES)
            time.sleep(delay)
            delay *= 2
            continue
        if r.status_code == 200:
            payload = r.json()
            return payload if isinstance(payload, list) else [payload]
        reason = r.text[:300]
        if r.status_code == 429:
            low = reason.lower()
            if "daily" in low:
                raise DailyQuotaExceeded(reason)
            # minutely or hourly limit: wait it out, does not count as a failed attempt
            backoff = 600.0 if "hourly" in low else 65.0
            log.warning("HTTP 429 (%s), sleeping %.0fs", reason, backoff)
            time.sleep(backoff)
            attempt -= 1
            continue
        if r.status_code in (500, 502, 503, 504):
            log.warning("HTTP %d (%s), sleeping %.0fs", r.status_code, reason, delay)
            time.sleep(delay)
            delay *= 2
            continue
        raise RuntimeError(f"HTTP {r.status_code} from {endpoint}: {reason}")
    raise RuntimeError(f"giving up on {endpoint} after {MAX_RETRIES} attempts")


def fetch_cached(namespace: str, endpoint: str, params: dict, block: str) -> pd.DataFrame:
    """Fetch (or load from cache) a possibly multi-location request as a long table.

    Columns: location_id, grid_lat, grid_lon, elevation, time, <variables...>.
    `block` is "daily" or "hourly".
    """
    path = cache_path(namespace, endpoint, params)
    if path.exists():
        return pd.read_parquet(path)
    payloads = get_json(endpoint, params)
    frames = []
    for i, p in enumerate(payloads):
        df = pd.DataFrame(p[block])
        df.insert(0, "location_id", i)
        df.insert(1, "grid_lat", round(float(p["latitude"]), 4))
        df.insert(2, "grid_lon", round(float(p["longitude"]), 4))
        df.insert(3, "elevation", p.get("elevation"))
        frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out["time"] = pd.to_datetime(out["time"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    out.to_parquet(tmp, index=False)
    tmp.replace(path)  # atomic: a killed run never leaves a half-written cache file
    return out
