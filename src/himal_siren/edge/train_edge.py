"""`make edge`: SYNTHETIC edge dataset, rate-of-rise baseline, tiny 1D CNN, int8 TFLite, metrics.

Everything in this module runs on SYNTHETIC sensor data from `edge.simulator` (real ERA5 rain,
simulated river and sensor). Results are labelled synthetic in results/edge_metrics.json.

Splits follow the cloud layer: rain years <= 2014 train, 2015 to 2019 validation (all thresholds
chosen here), 2020+ test. Danger level is a specific discharge (m3/s per km2) set from the
training simulations only.
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from himal_siren import config as C
from himal_siren.data import era5
from himal_siren.data.basin_specs import BASIN_SPECS
from himal_siren.edge import simulator as S

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
# Keras 2 (tf-keras): the TF 2.16 TFLite converter fails on Keras 3 conv layers
os.environ.setdefault("TF_USE_LEGACY_KERAS", "1")

EDGE_BASINS = ["swat_chakdara", "melamchi_bazaar", "bagmati_khokana", "trishuli_betrawati", "chitral_chitral"]
SEASON = ("06-01", "09-30")
WINDOW = 32  # 8 h of 15-min readings
LEAD_STEPS = 8  # label: danger within the next 2 h
BASELINE_STEPS = 96  # 24 h median as the node's own reference level
ALERT_WINDOW_STEPS = 24  # an alert up to 6 h before danger onset counts as a detection
P_GLOF = 0.35
P_SURVIVE_LIMIT = 0.5
DANGER_PCTL = 99.7
COST_C = 10
SILENCE_STEPS = 3  # 45 min with no packet
SILENCE_RISE_M = 0.10  # ... after at least 10 cm rise in the preceding hour
FIRMWARE_DIR = C.ROOT / "firmware" / "himal_node"
# Model variants, compared on VALIDATION cost only; the winner is evaluated once on test.
VARIANTS = [
    {"name": "v1_dev_miss_f8", "channels": ("dev", "miss"), "filters": 8},
    {"name": "v2_dev_diff_miss_f16", "channels": ("dev", "diff", "miss"), "filters": 16},
]
CHANNELS = VARIANTS[0]["channels"]  # set to the chosen variant in main()


def split_of_year(y: int) -> str:
    return "train" if y <= 2014 else "val" if y <= 2019 else "test"


def rain_hourly(bid: str) -> pd.Series:
    spec = next(b for b in BASIN_SPECS if b["id"] == bid)
    p0 = spec["era5_points"][0]
    df = era5.download_point(era5.snap(p0["lat"]), era5.snap(p0["lon"]), C.ERA5_HOURLY_VARS)
    return df.set_index("time")["precipitation"]


def episodes(seed: int = C.SEED):
    """Yield episode specs: one monsoon season per basin-year, randomised catchment and sensor."""
    rng = np.random.default_rng(seed)
    for bid in EDGE_BASINS:
        p = rain_hourly(bid)
        for y in range(1997, 2025):
            seg = p[f"{y}-{SEASON[0]}":f"{y}-{SEASON[1]} 23:00"]
            if len(seg) < 24 * 100:
                continue
            cat = S.Catchment(area_km2=float(rng.uniform(20, 150)), k_fast_h=float(rng.uniform(1.5, 5)),
                              k_slow_h=float(rng.uniform(30, 80)), alpha=float(rng.uniform(0.5, 0.8)))
            yield {"basin": bid, "year": y, "split": split_of_year(y), "rain": seg, "catchment": cat,
                   "seed": int(rng.integers(1e9)), "u_glof": float(rng.random()), "u_glof_t": float(rng.random()),
                   "glof_mult": float(rng.uniform(1.5, 4)), "glof_rise": float(rng.uniform(0.5, 3)),
                   "u_surv": float(rng.random()), "surv_mult": float(rng.uniform(0.6, 1.3))}


def danger_yield(eps) -> float:
    """Danger level as a specific discharge: the DANGER_PCTL percentile of rain-only Q/area over
    TRAINING episodes."""
    vals = []
    for e in eps:
        if e["split"] != "train":
            continue
        q = S.runoff(e["rain"], e["catchment"]).q_rain.values / e["catchment"].area_km2
        vals.append(q[::4])
    return float(np.percentile(np.concatenate(vals), DANGER_PCTL))


def build_episode(e: dict, dy: float) -> pd.DataFrame:
    cat = e["catchment"]
    dq = dy * cat.area_km2
    glof = None
    if e["u_glof"] < P_GLOF:
        t0 = e["rain"].index[0] + pd.Timedelta(hours=24 * 5 + e["u_glof_t"] * (len(e["rain"]) - 24 * 10))
        glof = {"t0": t0.floor("15min"), "q_peak": dq * e["glof_mult"], "rise_h": e["glof_rise"]}
    surv = None
    if e["u_surv"] < P_SURVIVE_LIMIT:
        surv = float(S.stage(np.array([dq * e["surv_mult"]]), cat)[0])
    sim = S.simulate(e["rain"], e["seed"], cat, S.Sensor(survive_stage_m=surv), glof, danger_q=dq)
    f = sim["frame"]
    f.attrs.update({"basin": e["basin"], "year": e["year"], "split": e["split"], "danger_q": dq,
                    "danger_stage": float(S.stage(np.array([dq]), cat)[0])})
    return f


def windows(f: pd.DataFrame, channels: tuple | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Model inputs for every step: (n, WINDOW, k). Channels: dev = reading minus its 24 h median
    (m), diff = change since the previous reading (m, x10), miss = 1 if no packet."""
    channels = channels or CHANNELS
    r = f.reading
    filled = r.ffill().bfill().values
    base = pd.Series(filled).rolling(BASELINE_STEPS, min_periods=1).median().values
    miss = r.isna().values.astype(np.float32)
    dev = (filled - base).astype(np.float32)
    from numpy.lib.stride_tricks import sliding_window_view as sw

    diff = np.r_[0.0, np.diff(filled)].astype(np.float32) * 10
    src = {"dev": dev, "diff": diff, "miss": miss}
    X = np.stack([sw(src[c], WINDOW) for c in channels], axis=-1)
    t_end = np.arange(WINDOW - 1, len(f))
    danger = f.danger.values
    fut = sw(np.r_[danger[1:], np.zeros(1, bool)], LEAD_STEPS)
    y = np.zeros(len(t_end), np.float32)
    ok = t_end + LEAD_STEPS < len(f)
    y[ok] = fut[t_end[ok]].any(axis=1)
    return np.clip(X, -3, 3).astype(np.float32), y, t_end


def rise_1h(f: pd.DataFrame) -> np.ndarray:
    filled = f.reading.ffill().bfill().values
    return filled - np.r_[np.full(S.STEPS_PER_H, filled[0]), filled[:-S.STEPS_PER_H]]


def danger_events(f: pd.DataFrame) -> list[tuple[int, int]]:
    d = f.danger.values
    on = np.where(d & ~np.r_[False, d[:-1]])[0]
    off = np.where(d & ~np.r_[d[1:], False])[0]
    ev, gap = [], 8
    for a, b in zip(on, off):
        if ev and a - ev[-1][1] <= gap:
            ev[-1] = (ev[-1][0], b)
        else:
            ev.append((a, b))
    return ev


def score(f: pd.DataFrame, alert: np.ndarray) -> dict:
    """Event metrics for one node series. alert: bool per step (False where the node is silent)."""
    ev = danger_events(f)
    hits, leads, windows_ = 0, [], []
    for a, b in ev:
        w0 = max(0, a - ALERT_WINDOW_STEPS)
        windows_.append((w0, b))
        hit = np.where(alert[w0:a + 1])[0]
        if len(hit):
            hits += 1
            leads.append((a - (w0 + hit[0])) * S.DT_MIN)
    idx = np.where(alert)[0]
    eps = []
    for i in idx:
        if eps and i - eps[-1][1] <= 8:
            eps[-1][1] = i
        else:
            eps.append([i, i])
    fa = sum(1 for a0, a1 in eps if not any(a0 <= w1 and a1 >= w0 for w0, w1 in windows_))
    months = len(f) / (30 * 24 * S.STEPS_PER_H)
    return {"events": len(ev), "hits": hits, "leads_min": leads, "false_alarms": fa, "months": months,
            "glof_events": int(f.attrs.get("glof") is not None)}


def summarise(parts: list[dict]) -> dict:
    ev = sum(p["events"] for p in parts)
    h = sum(p["hits"] for p in parts)
    fa = sum(p["false_alarms"] for p in parts)
    mo = sum(p["months"] for p in parts)
    leads = [x for p in parts for x in p["leads_min"]]
    return {"events": ev, "hits": h, "pod": h / ev if ev else None, "false_alarms": fa,
            "false_alarms_per_node_month": fa / mo if mo else None,
            "median_lead_min": float(np.median(leads)) if leads else None}


def build_model(n_ch: int = 2, filters: int = 8):
    import tensorflow as tf

    tf.keras.utils.set_random_seed(C.SEED)
    # 1D CNN written as Conv2D over a (time x 1) image: identical maths, and it avoids a TFLite
    # converter failure on Keras 3 Conv1D kernels (TF 2.16).
    inp = tf.keras.Input((WINDOW, n_ch))
    x = tf.keras.layers.Reshape((WINDOW, 1, n_ch))(inp)
    x = tf.keras.layers.Conv2D(filters, (5, 1), activation="relu")(x)
    x = tf.keras.layers.Conv2D(filters, (5, 1), strides=(2, 1), activation="relu")(x)
    x = tf.keras.layers.GlobalMaxPooling2D()(x)
    x = tf.keras.layers.Dense(8, activation="relu")(x)
    out = tf.keras.layers.Dense(1, activation="sigmoid")(x)
    m = tf.keras.Model(inp, out)
    m.compile(optimizer=tf.keras.optimizers.Adam(3e-3), loss="binary_crossentropy",
              metrics=[tf.keras.metrics.AUC(name="auc")])
    return m


def to_int8(model, rep: np.ndarray) -> bytes:
    import tensorflow as tf

    conv = tf.lite.TFLiteConverter.from_keras_model(model)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = lambda: ([r[None]] for r in rep)
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.int8
    conv.inference_output_type = tf.int8
    return conv.convert()


def int8_predict(tfl: bytes, X: np.ndarray) -> np.ndarray:
    import tensorflow as tf

    it = tf.lite.Interpreter(model_content=tfl)
    it.allocate_tensors()
    i, o = it.get_input_details()[0], it.get_output_details()[0]
    si, zi = i["quantization"]
    so, zo = o["quantization"]
    it.resize_tensor_input(i["index"], [len(X), WINDOW, X.shape[-1]])
    it.allocate_tensors()
    q = np.clip(np.round(X / si + zi), -128, 127).astype(np.int8)
    it.set_tensor(i["index"], q)
    it.invoke()
    return (it.get_tensor(o["index"]).astype(np.float32).ravel() - zo) * so


def arena_estimate(tfl: bytes) -> dict:
    import tensorflow as tf

    it = tf.lite.Interpreter(model_content=tfl)
    it.allocate_tensors()
    act = 0
    for t in it.get_tensor_details():
        try:
            it.get_tensor(t["index"])
            const = False
        except ValueError:
            const = True
        if not const and t["name"] and np.prod(t["shape"]) > 0:
            act += int(np.prod(t["shape"])) * np.dtype(t["dtype"]).itemsize
    return {"activation_bytes_upper_bound": act,
            "note": "sum of all non-constant tensors (no buffer reuse), an upper bound on the TFLM "
                    "tensor arena; TFLM typically needs a few KB of interpreter overhead on top"}


def export_header(tfl: bytes, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = ",\n".join("  " + ", ".join(f"0x{b:02x}" for b in tfl[i:i + 12]) for i in range(0, len(tfl), 12))
    path.write_text(
        "// SYNTHETIC-trained surge detector, int8 TFLite flatbuffer. Generated by `make edge`.\n"
        "// Do not edit by hand.\n#pragma once\n#include <stdint.h>\n\n"
        f"alignas(16) const unsigned char g_surge_model[] = {{\n{body}\n}};\n"
        f"const unsigned int g_surge_model_len = {len(tfl)};\n"
        f"constexpr int kWindow = {WINDOW};\nconstexpr int kChannels = {len(CHANNELS)};\n"
        f"// channel order: {', '.join(CHANNELS)}\n"
        f"constexpr bool kHasDiffChannel = {'true' if 'diff' in CHANNELS else 'false'};\n"
        f"constexpr int kBaselineSteps = {BASELINE_STEPS};\nconstexpr int kSampleMinutes = {S.DT_MIN};\n")


def main() -> None:
    C.set_seeds()
    import tensorflow as tf

    eps = list(episodes())
    dy = danger_yield(eps)
    frames = [build_episode(e, dy) for e in eps]
    data = {s: [f for f in frames if f.attrs["split"] == s] for s in ("train", "val", "test")}

    def stack(fs, neg_ratio=8, seed=0):
        rng = np.random.default_rng(seed)
        Xs, ys = [], []
        for f in fs:
            X, y, _ = windows(f)
            pos = np.where(y == 1)[0]
            neg = np.where(y == 0)[0]
            neg = rng.choice(neg, min(len(neg), max(len(pos) * neg_ratio, 400)), replace=False)
            sel = np.r_[pos, neg]
            Xs.append(X[sel]); ys.append(y[sel])
        return np.concatenate(Xs), np.concatenate(ys)

    global CHANNELS
    prob_grid = np.round(np.arange(0.1, 0.96, 0.05), 2)
    rule_grid = np.round(np.arange(0.04, 0.61, 0.02), 2)
    cache: dict = {}

    def raw_scores(f, kind, mdl=None, tfl_=None):
        key = (id(f), kind, CHANNELS, id(mdl), id(tfl_))
        if key not in cache:
            X, _, t_end = windows(f)
            if kind == "rule":
                s_ = rise_1h(f)[t_end]
            elif kind == "float":
                s_ = mdl.predict(X, batch_size=8192, verbose=0).ravel()
            else:
                s_ = int8_predict(tfl_, X)
            cache[key] = (s_, t_end)
        return cache[key]

    def series_scores(fs, kind, thr, mdl=None, tfl_=None):
        parts = []
        for f in fs:
            a = np.zeros(len(f), bool)
            if kind == "burst":
                # fixed a priori at S.BURST_RISE_M (not tuned); packets carry their own reading
                a, _ = S.burst_packets(f.stage_true.values, f.reading.values, f.attrs["sensor"]["survive_stage_m"],
                                         washed_at=f.attrs.get("washed_at_step"))
                parts.append(score(f, a))
                continue
            s_, t_end = raw_scores(f, kind, mdl, tfl_)
            a[t_end] = s_ >= thr
            a &= ~f.reading.isna().values  # a silent node cannot alert
            parts.append(score(f, a))
        return summarise(parts)

    def choose(fs, kind, grid, mdl=None, tfl_=None):
        best_ = None
        for thr in grid:
            s_ = series_scores(fs, kind, thr, mdl, tfl_)
            k = COST_C * (s_["events"] - s_["hits"]) + s_["false_alarms"]
            if best_ is None or k < best_[1]:
                best_ = (float(thr), k, s_)
        return best_

    variant_results, best = [], None
    for v in VARIANTS:
        CHANNELS = v["channels"]
        Xtr, ytr = stack(data["train"], seed=1)
        Xva, yva = stack(data["val"], seed=2)
        mdl = build_model(len(CHANNELS), v["filters"])
        mdl.fit(Xtr, ytr, validation_data=(Xva, yva), epochs=30, batch_size=256, verbose=0,
                callbacks=[tf.keras.callbacks.EarlyStopping(patience=4, restore_best_weights=True,
                                                            monitor="val_auc", mode="max")])
        rep = Xtr[np.random.default_rng(3).choice(len(Xtr), 500, replace=False)]
        tfl_ = to_int8(mdl, rep)
        thr_q_ = choose(data["val"], "int8", prob_grid, mdl, tfl_)
        variant_results.append({"variant": v["name"], "val_cost_int8": thr_q_[1], "val_int8": thr_q_[2],
                                "int8_threshold": thr_q_[0], "tflite_bytes": len(tfl_)})
        print("variant", v["name"], thr_q_[1], thr_q_[2])
        if best is None or thr_q_[1] < best[0]:
            best = (thr_q_[1], v, mdl, tfl_)
    _, chosen_v, model, tfl = best
    CHANNELS = chosen_v["channels"]
    thr_f = choose(data["val"], "float", prob_grid, model)
    thr_q = choose(data["val"], "int8", prob_grid, model, tfl)
    thr_r = choose(data["val"], "rule", rule_grid)
    Xtr, ytr = stack(data["train"], seed=1)

    # sample-level parity and accuracy drop on the test windows
    Xte, yte = stack(data["test"], seed=4)
    pf = model.predict(Xte, batch_size=4096, verbose=0).ravel()
    pq = int8_predict(tfl, Xte)
    from sklearn.metrics import roc_auc_score

    # silence is a signal
    sil = silence_eval(data["test"])

    FIRMWARE_DIR.mkdir(parents=True, exist_ok=True)
    (FIRMWARE_DIR / "surge_model.tflite").write_bytes(tfl)
    export_header(tfl, FIRMWARE_DIR / "model_data.h")
    (C.RESULTS / "models").mkdir(parents=True, exist_ok=True)
    model.save(C.RESULTS / "models" / "edge_float.keras")

    metrics = {
        "SYNTHETIC": "All edge results come from simulated sensor data driven by real ERA5 rainfall. "
                     "No real sensor data were used.",
        "setup": {"basins": EDGE_BASINS, "season": SEASON, "sample_minutes": S.DT_MIN, "window_h": WINDOW * S.DT_MIN / 60,
                  "label": f"danger within the next {LEAD_STEPS * S.DT_MIN} min",
                  "danger_level_m3s_per_km2": dy, "danger_percentile_train": DANGER_PCTL,
                  "p_glof_per_season": P_GLOF, "p_node_has_survival_limit": P_SURVIVE_LIMIT,
                  "episodes": {s: len(v) for s, v in data.items()}, "cost_ratio": COST_C,
                  "detection_window_h": ALERT_WINDOW_STEPS * S.DT_MIN / 60},
        "model": {"channels": list(CHANNELS), "architecture": "1D CNN: Conv(8,k5) > Conv(8,k5,stride 2) > GlobalMaxPool > Dense(8) > Dense(1), as Conv2D over (time x 1)",
                  "params": int(model.count_params()), "tflite_int8_bytes": len(tfl),
                  "tflite_int8_kb": len(tfl) / 1024, "ram": arena_estimate(tfl),
                  "esp32_sram_kb": 520, "esp32_sram_source": "ESP32 datasheet (see report/sources.md)"},
        "thresholds_chosen_on_validation": {"float": thr_f[0], "int8": thr_q[0], "rate_of_rise_m_per_h": thr_r[0]},
        "variant_selection_on_validation": {"variants": variant_results, "chosen": chosen_v["name"],
                                            "rule": "lowest validation cost (C x misses + false alarms), int8 model"},
        "validation": {"float": thr_f[2], "int8": thr_q[2], "rate_of_rise_rule": thr_r[2]},
        "test": {"float": series_scores(data["test"], "float", thr_f[0], model),
                 "int8": series_scores(data["test"], "int8", thr_q[0], model, tfl),
                 "rate_of_rise_rule": series_scores(data["test"], "rule", thr_r[0]),
                 "burst_mode_packets": series_scores(data["test"], "burst", None)},
        "burst_mode": {"rule": f"node pings every {S.BURST_CHECK_MIN} min between 15-min reports and transmits at once "
                               f"if stage rose >= {S.BURST_RISE_M} m above its last report; fixed a priori, not tuned",
                       "validation": series_scores(data["val"], "burst", None),
                       "approximation": "true stage linearly interpolated between 15-min simulator steps"},
        "float_vs_int8": {"auc_float": float(roc_auc_score(yte, pf)), "auc_int8": float(roc_auc_score(yte, pq)),
                          "max_abs_prob_diff": float(np.max(np.abs(pf - pq))),
                          "mean_abs_prob_diff": float(np.mean(np.abs(pf - pq))),
                          "decision_agreement_at_float_thr": float(np.mean((pf >= thr_f[0]) == (pq >= thr_f[0])))},
        "silence_is_a_signal": sil,
    }
    (C.RESULTS / "edge_metrics.json").write_text(json.dumps(metrics, indent=2, default=float))
    from himal_siren.edge import scenarios
    from himal_siren.edge import train_edge as this_module

    this_module.CHANNELS = CHANNELS  # when run as __main__, the imported copy needs the choice too
    scenarios.run(model, tfl, thr_q[0], thr_r[0], dy)
    print(json.dumps({k: metrics[k] for k in ("model", "thresholds_chosen_on_validation", "test", "float_vs_int8",
                                               "silence_is_a_signal")}, indent=1, default=float))


def silence_flags(f: pd.DataFrame) -> np.ndarray:
    """Escalate when the node has been silent SILENCE_STEPS steps after rising SILENCE_RISE_M in the
    hour before it went quiet."""
    r = f.reading
    miss = r.isna().values
    filled = r.ffill().values
    out = np.zeros(len(f), bool)
    run = 0
    for i in range(len(f)):
        run = run + 1 if miss[i] else 0
        if run == SILENCE_STEPS:
            j = i - SILENCE_STEPS  # last reading before silence
            k = max(0, j - S.STEPS_PER_H)
            if j > 0 and not np.isnan(filled[j]) and not np.isnan(filled[k]) and filled[j] - filled[k] >= SILENCE_RISE_M:
                out[i] = True
    return out


def silence_eval(fs: list[pd.DataFrame]) -> dict:
    washed, caught, caught_before_danger, false_esc, months = 0, 0, 0, 0, 0.0
    for f in fs:
        flags = silence_flags(f)
        w = f.attrs.get("washed_at_step")
        months += len(f) / (30 * 24 * S.STEPS_PER_H)
        if w is not None:
            washed += 1
            hit = np.where(flags[w:w + 8])[0]
            if len(hit):
                caught += 1
                onset = np.where(f.danger.values)[0]
                if len(onset) and w + hit[0] <= onset[0] + 0:
                    caught_before_danger += 1
            false_esc += int(flags[:w].sum())
        else:
            false_esc += int(flags.sum())
    return {"rule": f"silent >= {SILENCE_STEPS * S.DT_MIN} min after >= {SILENCE_RISE_M} m rise in the prior hour",
            "washed_away_nodes": washed, "caught_within_2h": caught,
            "catch_rate": caught / washed if washed else None,
            "caught_before_danger_onset": caught_before_danger,
            "false_escalations": false_esc, "false_escalations_per_node_month": false_esc / months if months else None}


if __name__ == "__main__":
    main()
