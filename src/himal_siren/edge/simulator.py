"""SYNTHETIC river-node simulator. Everything produced here is synthetic and labelled so.

Physically grounded, not real sensor data:
1. Real hourly ERA5 rainfall (catchment primary point) for a basin and period.
2. Two parallel linear reservoirs turn rain into discharge for a small upstream catchment
   (area A km2), with a runoff coefficient that rises with antecedent wetness:
       r_eff(t) = c(t) * P(t)                    c(t) = c_min + (c_max - c_min) * W(t)
       W(t)     = wetness index in [0, 1], an exponentially weighted 72 h rain memory
       dS_f/dt  = alpha * r_eff - S_f / k_f       (fast, k_f hours)
       dS_s/dt  = (1 - alpha) * r_eff - S_s / k_s (slow, k_s hours)
       Q(t)     = Q_base + (S_f / k_f + S_s / k_s) * A * 1e6 / 1000 / 3600   [m3/s]
   integrated at DT_MIN resolution (rain spread evenly within each hour).
3. Stage from a power-law rating curve: h = h0 + (Q / a) ** (1 / b)  [m].
4. Optional GLOF / landslide-dam pulse with no matching rainfall: a gamma-shaped hydrograph
   of peak Q_p rising over `rise_h` hours.
5. Sensor effects on the ultrasonic/radar stage reading: Gaussian noise, slow drift (random
   walk), bursty packet loss (2-state Markov), battery dropouts (multi-hour gaps) and
   "washed away" (the node goes silent for good once stage exceeds its survival level).
All randomness flows from a seed, so runs are reproducible.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

DT_MIN = 15
STEPS_PER_H = 60 // DT_MIN


@dataclass
class Catchment:
    area_km2: float = 60.0
    alpha: float = 0.65
    k_fast_h: float = 3.0
    k_slow_h: float = 48.0
    c_min: float = 0.15
    c_max: float = 0.75
    q_base: float = 2.0
    rating_a: float = 18.0
    rating_b: float = 1.6
    h0: float = 0.3


@dataclass
class Sensor:
    noise_m: float = 0.01
    drift_m_per_h: float = 0.0005
    p_loss_enter: float = 0.02  # good -> burst-loss state per step
    p_loss_exit: float = 0.4  # burst-loss -> good
    battery_dropouts_per_month: float = 1.0
    battery_dropout_h: tuple = (2, 10)
    survive_stage_m: float | None = None  # None: never washed away


def wetness(p_mmh: np.ndarray, tau_h: float = 72.0, sat_mm: float = 80.0) -> np.ndarray:
    w, out, decay = 0.0, np.empty_like(p_mmh), np.exp(-1 / (tau_h * STEPS_PER_H))
    for i, p in enumerate(p_mmh):
        w = w * decay + p / STEPS_PER_H
        out[i] = min(w / sat_mm, 1.0)
    return out


def runoff(p_hourly: pd.Series, c: Catchment) -> pd.DataFrame:
    """p_hourly: rain mm/h on an hourly index. Returns DT_MIN-step frame with rain, Q, stage."""
    idx = pd.date_range(p_hourly.index[0], p_hourly.index[-1] + pd.Timedelta(minutes=60 - DT_MIN),
                        freq=f"{DT_MIN}min")
    p = p_hourly.fillna(0).reindex(idx, method="ffill").values  # mm/h, constant within the hour
    w = wetness(p)
    r_eff = (c.c_min + (c.c_max - c.c_min) * w) * p  # mm/h
    dt = 1 / STEPS_PER_H
    sf = ss = 0.0
    q = np.empty(len(p))
    conv = c.area_km2 * 1e6 / 1000 / 3600
    for i in range(len(p)):
        sf += dt * (c.alpha * r_eff[i] - sf / c.k_fast_h)
        ss += dt * ((1 - c.alpha) * r_eff[i] - ss / c.k_slow_h)
        q[i] = c.q_base + (sf / c.k_fast_h + ss / c.k_slow_h) * conv
    return pd.DataFrame({"rain_mmh": p, "q_rain": q}, index=idx)


def pulse(index: pd.DatetimeIndex, t0: pd.Timestamp, q_peak: float, rise_h: float, shape: float = 3.0) -> np.ndarray:
    """Gamma-shaped flood pulse starting at t0 that peaks after rise_h hours."""
    t = (index - t0).total_seconds().values / 3600
    out = np.zeros(len(index))
    m = t > 0
    theta = rise_h / (shape - 1)
    g = (t[m] / theta) ** (shape - 1) * np.exp(-t[m] / theta)
    out[m] = q_peak * g / g.max() if g.max() > 0 else 0
    return out


def stage(q: np.ndarray, c: Catchment) -> np.ndarray:
    return c.h0 + (np.maximum(q, 0) / c.rating_a) ** (1 / c.rating_b)


def sense(true_stage: np.ndarray, s: Sensor, rng: np.random.Generator) -> tuple[np.ndarray, dict]:
    """Apply sensor effects. Returns readings (NaN = no packet) and an info dict."""
    n = len(true_stage)
    drift = np.cumsum(rng.normal(0, s.drift_m_per_h / np.sqrt(STEPS_PER_H), n))
    reading = true_stage + drift + rng.normal(0, s.noise_m, n)
    lost = np.zeros(n, bool)
    state = False
    for i in range(n):
        state = (rng.random() < s.p_loss_enter) if not state else (rng.random() > s.p_loss_exit)
        lost[i] = state
    n_drop = rng.poisson(s.battery_dropouts_per_month * n / (30 * 24 * STEPS_PER_H))
    for _ in range(n_drop):
        a = rng.integers(0, n)
        lost[a:a + int(rng.uniform(*s.battery_dropout_h) * STEPS_PER_H)] = True
    washed_at = None
    if s.survive_stage_m is not None:
        above = np.where(true_stage > s.survive_stage_m)[0]
        if len(above):
            washed_at = int(above[0])
            lost[washed_at:] = True
    reading[lost] = np.nan
    return reading, {"washed_at_step": washed_at, "loss_fraction": float(lost.mean())}


def simulate(p_hourly: pd.Series, seed: int, catchment: Catchment | None = None, sensor: Sensor | None = None,
             glof: dict | None = None, danger_q: float | None = None) -> dict:
    """One SYNTHETIC node series. glof: {"t0": Timestamp, "q_peak": m3/s, "rise_h": h} or None."""
    rng = np.random.default_rng(seed)
    c = catchment or Catchment()
    s = sensor or Sensor()
    df = runoff(p_hourly, c)
    df["q_pulse"] = pulse(df.index, glof["t0"], glof["q_peak"], glof["rise_h"]) if glof else 0.0
    df["q"] = df.q_rain + df.q_pulse
    df["stage_true"] = stage(df.q.values, c)
    df["reading"], info = sense(df.stage_true.values, s, rng)
    if danger_q is not None:
        df["danger"] = df.q > danger_q
    df.attrs.update({"synthetic": True, "catchment": asdict(c), "sensor": asdict(s), "glof": glof, **info})
    return {"frame": df, "info": info}


BURST_RISE_M = 0.3  # rise since the last 15-min report that triggers an immediate packet
BURST_CHECK_MIN = 1  # the node pings the river every minute between reports (cheap: one ping, no TX)


def burst_packets(stage_true: np.ndarray, reading: np.ndarray, survive_stage_m: float | None,
                  rise_m: float = BURST_RISE_M, washed_at: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Burst mode: between 15-minute reports the node checks the river every minute and transmits at
    once if the stage has risen `rise_m` above its last report. True stage between steps is linearly
    interpolated (an approximation). A packet is only sent while the node still survives.
    Returns (flag per step, stage value carried by the packet or NaN)."""
    n = len(stage_true)
    flag = np.zeros(n, bool)
    val = np.full(n, np.nan)
    last = np.nan
    sub = int(DT_MIN / BURST_CHECK_MIN)
    for i in range(1, n):
        if washed_at is not None and i > washed_at:
            break  # a destroyed node stays destroyed
        if not np.isnan(reading[i - 1]):
            last = reading[i - 1]
        if np.isnan(last):
            continue
        for k in range(1, sub + 1):
            s = stage_true[i - 1] + (stage_true[i] - stage_true[i - 1]) * k / sub
            if survive_stage_m is not None and s > survive_stage_m:
                break  # destroyed before it could see the rise
            if s >= last + rise_m:
                flag[i], val[i] = True, s
                break
    return flag, val
