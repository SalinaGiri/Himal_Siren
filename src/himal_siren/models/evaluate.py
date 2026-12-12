"""`make evaluate`: honest evaluation on the temporal test set and leave-one-basin-out.

- Alert thresholds (model, rainfall rule, climatology) are chosen on VALIDATION only, by an
  explicit cost ratio C (a missed flood costs C false alarms), for C in COST_RATIOS. The test
  set is scored once with the chosen thresholds.
- Baselines: persistence, day-of-year climatology, rainfall threshold rule.
- Outputs: results/metrics.json, results/threshold_selection.json, results/backtest.json,
  results/failure_analysis.md, figures/*.png.
"""

from __future__ import annotations

import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import average_precision_score, brier_score_loss  # noqa: E402

from himal_siren import config as C  # noqa: E402
from himal_siren.features.build import HORIZONS  # noqa: E402
from himal_siren.models import common as M  # noqa: E402

N_BOOT = 1000
RAIN_PCTS = (90, 95, 97.5, 99, 99.5, 99.8)
HERO_PREFERRED = [("kabul_nowshera", 2022), ("bagmati_khokana", 2024)]
NOT_CAPTURED_CASES = [("swat_chakdara", "2022-08-26", "swat_2022"), ("melamchi_bazaar", "2021-06-15", "melamchi_2021")]


def r(x, k=3):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), k)


def rnd(d):
    if isinstance(d, dict):
        return {k: rnd(v) for k, v in d.items()}
    if isinstance(d, list):
        return [rnd(v) for v in d]
    if isinstance(d, (float, np.floating)):
        return r(d, 4)
    if isinstance(d, (np.integer,)):
        return int(d)
    return d


# ---------------- regression ----------------


def regression_metrics(df, preds, clim, split, rows_filter=None):
    out = {}
    for h in HORIZONS:
        per = {}
        for bid, g in df[M.mask(df, split, f"y_q_t{h}")].groupby("basin_id"):
            if rows_filter is not None and bid not in rows_filter:
                continue
            idx = g.index.intersection(preds.index)
            if not len(idx):
                continue
            obs = g.loc[idx, f"y_q_t{h}"].values
            sim = preds.loc[idx, f"pred_q_t{h}"].values
            scale = 10 ** g.loc[idx, "log_scale"].values
            pers = g.loc[idx, "q_lag1"].values * scale
            cl = clim.loc[idx, f"clim_qs_t{h}"].values * scale
            mse = np.mean((sim - obs) ** 2)
            per[bid] = {
                "nse": M.nse(obs, sim), "kge": M.kge(obs, sim),
                "nse_persistence": M.nse(obs, pers), "kge_persistence": M.kge(obs, pers),
                "nse_climatology": M.nse(obs, cl), "kge_climatology": M.kge(obs, cl),
                "skill_vs_persistence": 1 - mse / np.mean((pers - obs) ** 2),
                "skill_vs_climatology": 1 - mse / np.mean((cl - obs) ** 2),
                "n": int(len(idx)),
            }
        keys = ["nse", "kge", "nse_persistence", "kge_persistence", "nse_climatology", "kge_climatology",
                "skill_vs_persistence", "skill_vs_climatology"]
        overall = {f"median_{k}": float(np.median([p[k] for p in per.values()])) for k in keys}
        overall["basins_beating_persistence_nse"] = int(sum(p["nse"] > p["nse_persistence"] for p in per.values()))
        overall["basins"] = len(per)
        out[f"t+{h}"] = {"overall": overall, "per_basin": per}
    return out


# ---------------- thresholds and alerts ----------------


def choose_threshold(df, score, events, candidates, c, split="val"):
    best = None
    curve = []
    for thr in candidates:
        s = M.evaluate_alerts(df, score >= thr, events, split)
        k = M.cost(s, c)
        curve.append({"threshold": float(thr), "pod": s["pod"], "far": s["far"], "false_alarms": s["false_alarms"],
                      "misses": s["misses"], "cost": k})
        if best is None or k < best[1] or (k == best[1] and thr > best[0]):
            best = (float(thr), k)
    return best[0], curve


def rain_score(df, pct_thr):
    return M.rain_rule_alert(df, pct_thr)


def bootstrap(df, alert_by_split, events, split, preds=None, n=N_BOOT, seed=C.SEED):
    """Block bootstrap over (basin, year) blocks for POD, FAR, CSI, median lead, median NSE (t+1)."""
    rng = np.random.default_rng(seed)
    blocks = []
    for bid, g in df[M.mask(df, split)].groupby("basin_id"):
        ev = events[(events.basin_id == bid) & (events.split == split)]
        for yr, gy in g.groupby(g.date.dt.year):
            evy = ev[pd.to_datetime(ev.peak).dt.year == yr]
            sc = M.score_events(gy, alert_by_split.loc[gy.index], evy)
            b = {"sc": sc, "bid": bid}
            if preds is not None:
                gg = gy[gy.y_q_t1.notna()]
                idx = gg.index.intersection(preds.index)
                obs, sim = gg.loc[idx, "y_q_t1"].values, preds.loc[idx, "pred_q_t1"].values
                b.update(sse=float(np.sum((sim - obs) ** 2)), sum_o=float(obs.sum()),
                         sum_o2=float(np.sum(obs ** 2)), n=len(obs))
            blocks.append(b)
    stats = {"pod": [], "far": [], "csi": [], "median_lead_days": [], "median_nse_t1": []}
    for _ in range(n):
        pick = [blocks[i] for i in rng.integers(0, len(blocks), len(blocks))]
        s = M.summarise_scores([b["sc"] for b in pick])
        for k in ("pod", "far", "csi", "median_lead_days"):
            if s[k] is not None:
                stats[k].append(s[k])
        if preds is not None:
            per = {}
            for b in pick:
                a = per.setdefault(b["bid"], [0.0, 0.0, 0.0, 0])
                a[0] += b["sse"]; a[1] += b["sum_o"]; a[2] += b["sum_o2"]; a[3] += b["n"]
            nses = [1 - a[0] / (a[2] - a[1] ** 2 / a[3]) for a in per.values() if a[3] > 1]
            if nses:
                stats["median_nse_t1"].append(float(np.median(nses)))
    return {k: {"ci95_low": float(np.percentile(v, 2.5)), "ci95_high": float(np.percentile(v, 97.5))}
            for k, v in stats.items() if v}


def probabilistic(df, preds, clim, split):
    rows = df[M.mask(df, split, "y_exceed_1_3d")]
    idx = rows.index.intersection(preds.index)
    y = rows.loc[idx, "y_exceed_1_3d"].values
    p = preds.loc[idx, "prob_exceed"].values
    pc = clim.loc[idx, "clim_prob"].values
    bs, bsc = brier_score_loss(y, p), brier_score_loss(y, pc)
    bins = np.linspace(0, 1, 11)
    which = np.clip(np.digitize(p, bins) - 1, 0, 9)
    rel = [{"bin_low": float(bins[i]), "bin_high": float(bins[i + 1]), "n": int((which == i).sum()),
            "mean_pred": float(p[which == i].mean()) if (which == i).any() else None,
            "obs_freq": float(y[which == i].mean()) if (which == i).any() else None} for i in range(10)]
    return {"brier": bs, "brier_climatology": bsc, "brier_skill_score_vs_climatology": 1 - bs / bsc,
            "pr_auc": average_precision_score(y, p), "pr_auc_climatology": average_precision_score(y, pc),
            "base_rate": float(y.mean()), "n": int(len(y)), "reliability": rel}


def coverage(df, preds, split):
    out = {}
    for h in HORIZONS:
        rows = df[M.mask(df, split, f"y_q_t{h}")]
        idx = rows.index.intersection(preds.index)
        if f"lo_t{h}" not in preds:
            continue
        y = rows.loc[idx, f"y_q_t{h}"].values
        lo, hi = preds.loc[idx, f"lo_t{h}"].values, preds.loc[idx, f"hi_t{h}"].values
        rlo, rhi = preds.loc[idx, f"lo_raw_t{h}"].values, preds.loc[idx, f"hi_raw_t{h}"].values
        high = y > rows.loc[idx, "q2"].values
        out[f"t+{h}"] = {"nominal": M.NOMINAL_COVERAGE,
                         "conformal_coverage": float(np.mean((y >= lo) & (y <= hi))),
                         "raw_quantile_coverage": float(np.mean((y >= rlo) & (y <= rhi))),
                         "conformal_coverage_above_q2": float(np.mean((y[high] >= lo[high]) & (y[high] <= hi[high])))
                         if high.any() else None,
                         "n_above_q2": int(high.sum())}
    return out


# ---------------- figures ----------------


def plot_tradeoff(curves, chosen, path):
    fig, ax = plt.subplots(figsize=(5.5, 4))
    cv = pd.DataFrame(curves)
    ax.plot(cv.far, cv.pod, "-o", ms=3, color="#1f4e79", label="LightGBM classifier (validation)")
    for c, thr in chosen.items():
        row = cv.loc[(cv.threshold - thr).abs().idxmin()]
        ax.scatter(row.far, row.pod, s=70, zorder=5, label=f"C={c}: threshold {thr:g}")
    ax.set_xlabel("False alarm ratio (validation)")
    ax.set_ylabel("Probability of detection (validation)")
    ax.set_title("Alert threshold trade-off, chosen on validation only", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_reliability(prob, path):
    rel = pd.DataFrame(prob["reliability"]).dropna()
    fig, ax = plt.subplots(figsize=(4.5, 4))
    ax.plot([0, 1], [0, 1], "--", color="grey", lw=0.8)
    ax.plot(rel.mean_pred, rel.obs_freq, "-o", color="#1f4e79")
    for _, x in rel.iterrows():
        ax.annotate(str(int(x.n)), (x.mean_pred, x.obs_freq), fontsize=6, xytext=(3, -8), textcoords="offset points")
    ax.set_xlabel("Forecast probability")
    ax.set_ylabel("Observed frequency")
    ax.set_title("Reliability, temporal test set (counts per bin)", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_backtest(df, preds, alert, bt, path):
    g = df[df.basin_id == bt["basin"]].set_index("date")
    p = preds[preds.basin_id == bt["basin"]].set_index("date")
    peak = pd.Timestamp(bt["peak"])
    lo, hi = peak - pd.Timedelta(days=30), peak + pd.Timedelta(days=20)
    fig, ax = plt.subplots(figsize=(8, 3.6))
    obs = g.q_obs_t[lo:hi]
    ax.plot(obs.index, obs.values, color="black", lw=1.5, label="GloFAS discharge (reanalysis)")
    # forecast issued on day t for t+1, plotted at the target day
    pp = p[lo - pd.Timedelta(days=1):hi]
    tgt = pp.index + pd.Timedelta(days=1)
    ax.plot(tgt, pp.q50_t1, color="#1f4e79", lw=1.2, label="Forecast median, 1 day ahead")
    ax.fill_between(tgt, pp.lo_t1, pp.hi_t1, color="#9dc3e6", alpha=0.5, label="80% conformal band")
    ax.axhline(bt["q2"], color="#b22222", ls="--", lw=1, label="2-year flood level (training fit)")
    if bt.get("first_alert"):
        fa = pd.Timestamp(bt["first_alert"])
        ax.axvline(fa, color="#ff8c00", lw=2, label=f"First alert ({bt['lead_days']} d before peak)")
    al = alert[(df.basin_id == bt["basin"])]
    ad = df.loc[al[al].index, "date"]
    ad = ad[(ad >= lo) & (ad <= hi)]
    ax.scatter(ad, np.full(len(ad), ax.get_ylim()[1] * 0.97), marker="|", color="#ff8c00", s=80)
    ax.set_title(f"Backtest: {bt['basin']} peak {bt['peak']} (test period, model never saw it)", fontsize=9, loc="left")
    ax.set_ylabel("m3/s")
    ax.legend(fontsize=6.5, loc="upper left")
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def shap_importance(df, feats, path_png, n=3000):
    import lightgbm as lgb
    import shap

    booster = lgb.Booster(model_file=str(C.RESULTS / "models" / "classifier.txt"))
    X = df.loc[M.mask(df, "test"), feats]
    X = X.sample(min(n, len(X)), random_state=C.SEED)
    sv = shap.TreeExplainer(booster).shap_values(X)
    if isinstance(sv, list):
        sv = sv[1]
    imp = pd.Series(np.abs(sv).mean(axis=0), index=feats).sort_values(ascending=False)
    top = imp.head(15)[::-1]
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    ax.barh(top.index, top.values, color="#1f4e79")
    ax.set_xlabel("mean |SHAP| (exceedance classifier, test sample)")
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(path_png, dpi=150)
    plt.close(fig)
    return {k: float(v) for k, v in imp.items()}


# ---------------- main ----------------


def run_block(df, preds, clim, events, split, chosen_c, thresholds, rain_pct_thr, clim_thr):
    """All metrics for one prediction set (temporal or LOBO) on one split."""
    model_alert = pd.Series(False, index=df.index)
    model_alert.loc[preds.index] = preds.prob_exceed >= thresholds[chosen_c]
    clim_alert = clim.clim_prob >= clim_thr
    rain_alert = rain_score(df, rain_pct_thr)
    pers_alert = M.persistence_alert(df)
    ev = {}
    for name, a in [("model", model_alert), ("persistence", pers_alert), ("climatology", clim_alert),
                    ("rainfall_rule", rain_alert)]:
        summ, per, _ = M.evaluate_alerts(df, a, events, split, by_basin=True)
        ev[name] = {"overall": summ, "per_basin": per}
    return model_alert, ev


def main() -> None:
    C.set_seeds()
    df = M.load_features()
    feats = M.features(df)
    preds = pd.read_parquet(C.PROCESSED / "predictions.parquet")
    lobo = pd.read_parquet(C.PROCESSED / "predictions_lobo.parquet")
    events = pd.read_csv(C.RESULTS / "events.csv")
    clim = M.climatology(df)
    C.FIGURES.mkdir(exist_ok=True)

    # ---- threshold selection on validation ----
    val_score = pd.Series(0.0, index=df.index)
    val_score.loc[preds.index] = preds.prob_exceed
    thresholds, curves = {}, {}
    for c in M.COST_RATIOS:
        thresholds[c], curves[c] = choose_threshold(df, val_score, events, M.THRESHOLD_GRID, c)
    chosen_c = M.CHOSEN_COST_RATIO
    # baselines get the same treatment
    rain_curve, best_rain = [], None
    for pct in RAIN_PCTS:
        thr = M.rain_rule_thresholds(df, pct)
        s = M.evaluate_alerts(df, rain_score(df, thr), events, "val")
        k = M.cost(s, chosen_c)
        rain_curve.append({"percentile": pct, "pod": s["pod"], "far": s["far"], "cost": k})
        if best_rain is None or k < best_rain[1]:
            best_rain = (pct, k)
    rain_pct = best_rain[0]
    rain_thr = M.rain_rule_thresholds(df, rain_pct)
    clim_thr, clim_curve = choose_threshold(df, clim.clim_prob.fillna(0), events, M.THRESHOLD_GRID, chosen_c)
    val_at = {c: M.evaluate_alerts(df, val_score >= t, events, "val") for c, t in thresholds.items()}
    selection = {
        "rule": "minimise C x misses + false alarms on the validation split (2015 to 2019)",
        "cost_ratios": list(M.COST_RATIOS), "chosen_cost_ratio": chosen_c,
        "chosen_cost_ratio_reason": (
            "C=10: a missed flood in a mountain village can cost lives and is far worse than a false "
            "alarm, but warnings that cry wolf many times a season get ignored. C=10 keeps false alarms "
            "per basin-season low while still favouring detection; C=5 and C=20 are reported for comparison."),
        "model_thresholds": {str(c): t for c, t in thresholds.items()},
        "model_validation_scores": {str(c): v for c, v in val_at.items()},
        "rainfall_rule_percentile": rain_pct, "rainfall_rule_curve": rain_curve,
        "climatology_prob_threshold": clim_thr,
        "curve": curves[chosen_c],
    }
    plot_tradeoff(curves[chosen_c], thresholds, C.FIGURES / "threshold_tradeoff.png")

    # ---- temporal test ----
    model_alert, ev_test = run_block(df, preds, clim, events, "test", chosen_c, thresholds, rain_thr, clim_thr)
    test_by_c = {str(c): M.evaluate_alerts(df, val_score >= t, events, "test") for c, t in thresholds.items()}
    reg_test = regression_metrics(df, preds, clim, "test")
    prob_test = probabilistic(df, preds, clim, "test")
    cov_test = coverage(df, preds, "test")
    ci_test = bootstrap(df, model_alert, events, "test", preds)

    # ---- LOBO: thresholds for the held-out basin come from the pooled validation choice ----
    lobo_score = pd.Series(0.0, index=df.index)
    lobo_score.loc[lobo.index] = lobo.prob_exceed
    lobo_alert = lobo_score >= thresholds[chosen_c]
    lobo_ev, lobo_per, _ = M.evaluate_alerts(df, lobo_alert, events, "test", by_basin=True)
    reg_lobo = regression_metrics(df, lobo, clim, "test")
    prob_lobo = probabilistic(df, lobo, clim, "test")
    ci_lobo = bootstrap(df, lobo_alert, events, "test", lobo)

    shap_imp = shap_importance(df, feats, C.FIGURES / "shap_importance.png")
    plot_reliability(prob_test, C.FIGURES / "reliability_test.png")

    metrics = {
        "notes": {
            "test_period": [C.TEST_START, C.TEST_END],
            "event_definition": "GloFAS discharge above the basin's 2-year level (Gumbel fit, training years)",
            "lead_time_resolution": "daily data: lead times are whole days; hours = days x 24",
            "lobo": "model never trained on the held-out river; its discharge is scaled by its own "
                    "training-period mean, so this tests unseen rivers with some history, not fully ungauged ones",
            "source": "GloFAS v4 reanalysis is the target: these are skills against a model, not gauges",
        },
        "temporal_test": {
            "regression": reg_test, "events": ev_test, "events_by_cost_ratio": test_by_c,
            "probabilistic": prob_test, "conformal_coverage": cov_test, "bootstrap_ci": ci_test,
        },
        "leave_one_basin_out": {
            "regression": reg_lobo, "events": {"overall": lobo_ev, "per_basin": lobo_per},
            "probabilistic": prob_lobo, "bootstrap_ci": ci_lobo,
        },
        "shap_mean_abs": shap_imp,
    }
    (C.RESULTS / "metrics.json").write_text(json.dumps(rnd(metrics), indent=2))
    (C.RESULTS / "threshold_selection.json").write_text(json.dumps(rnd(selection), indent=2))

    backtests = build_backtests(df, preds, model_alert, events)
    (C.RESULTS / "backtest.json").write_text(json.dumps(rnd(backtests), indent=2))
    write_failure_analysis(df, events, model_alert, backtests)
    headline(metrics)


def build_backtests(df, preds, alert, events):
    test_ev = events[events.split == "test"].copy()
    test_ev["year"] = pd.to_datetime(test_ev.peak).dt.year
    chosen = []
    for bid, yr in HERO_PREFERRED:
        hit = test_ev[(test_ev.basin_id == bid) & (test_ev.year == yr)]
        if len(hit):
            chosen.append(hit.sort_values("peak_q").iloc[-1])
    rest = test_ev.sort_values("peak_over_q2", ascending=False)
    for _, e in rest.iterrows():
        if len(chosen) >= 6:
            break
        if not any((c.basin_id == e.basin_id and c.year == e.year) for c in chosen):
            chosen.append(e)
    out = {"captured_events": [], "not_captured_reported_events": []}
    for e in chosen:
        g = df[df.basin_id == e.basin_id]
        peak = pd.Timestamp(e.peak)
        w0 = pd.Timestamp(e.start) - pd.Timedelta(days=M.LEAD_WINDOW_DAYS)
        ad = g.loc[alert.loc[g.index] & (g.date >= w0) & (g.date <= peak - pd.Timedelta(days=1)), "date"]
        first = ad.min() if len(ad) else None
        bt = {"basin": e.basin_id, "start": e.start, "peak": e.peak, "end": e.end, "peak_q": float(e.peak_q),
              "q2": float(g.q2.iloc[0]), "peak_over_q2": float(e.peak_over_q2),
              "first_alert": first.strftime("%Y-%m-%d") if first is not None else None,
              "lead_days": int((peak - first).days) if first is not None else None,
              "lead_hours": int((peak - first).days) * 24 if first is not None else None,
              "figure": f"figures/backtest_{e.basin_id}_{e.peak}.png"}
        plot_backtest(df, preds, alert, bt, C.FIGURES / pathlib.Path(bt["figure"]).name)
        out["captured_events"].append(bt)
    for bid, date, name in NOT_CAPTURED_CASES:
        if bid not in set(df.basin_id):
            continue
        g = df[df.basin_id == bid].set_index("date")
        d = pd.Timestamp(date)
        w = g[d - pd.Timedelta(days=5): d + pd.Timedelta(days=5)]
        a = alert[df.basin_id == bid]
        ad = df.loc[a[a].index, "date"]
        ad = ad[(ad >= d - pd.Timedelta(days=5)) & (ad <= d)]
        out["not_captured_reported_events"].append({
            "event": name, "basin": bid, "reported_date": date,
            "glofas_max_q_window": float(w.q_obs_t.max()), "q2": float(g.q2.iloc[0]),
            "glofas_exceeded_q2": bool(w.q_obs_t.max() > g.q2.iloc[0]),
            "model_alert_in_5_days_before": bool(len(ad)),
            "note": "GloFAS does not represent this flood (see results/glofas_vs_reported.json), so a "
                    "model trained on GloFAS cannot be scored on it; see the flash flood index case study."})
    return out


def write_failure_analysis(df, events, alert, backtests):
    test_ev = events[events.split == "test"]
    lines = ["# Failure analysis (temporal test set)", "",
             "Generated by `make evaluate`. Every missed test event is listed; none were removed. ",
             "Descriptors are computed from features; the explanation column is a rule-based reading.", "",
             "| Basin | Peak | Peak / Q2 | Rise in last 3 days before peak (x) | Max 3-day rain before peak (mm) | Max alert prob 5 d before | Likely reason |",
             "|---|---|---|---|---|---|---|"]
    preds = pd.read_parquet(C.PROCESSED / "predictions.parquet")
    n_miss = 0
    for e in test_ev.itertuples():
        g = df[df.basin_id == e.basin_id].set_index("date")
        p = preds[preds.basin_id == e.basin_id].set_index("date")
        peak, start = pd.Timestamp(e.peak), pd.Timestamp(e.start)
        w0 = start - pd.Timedelta(days=M.LEAD_WINDOW_DAYS)
        a = alert[df.basin_id == e.basin_id]
        ad = df.loc[a[a].index, "date"]
        if ((ad >= w0) & (ad <= peak - pd.Timedelta(days=1))).any():
            continue
        n_miss += 1
        rise = float(g.q_obs_t[peak] / g.q_obs_t[peak - pd.Timedelta(days=3)]) if peak - pd.Timedelta(days=3) in g.index else np.nan
        rain3 = float(g.rain_sum_3d[peak - pd.Timedelta(days=3):peak].max())
        mp = float(p.prob_exceed[peak - pd.Timedelta(days=5):peak - pd.Timedelta(days=1)].max()) if len(p) else np.nan
        if e.peak_over_q2 < 1.1:
            why = "marginal exceedance (peak within 10% of the 2-year level)"
        elif rise > 2:
            why = "very fast rise: little signal in lagged discharge"
        elif rain3 < 20:
            why = "little catchment rainfall: likely melt-driven or a GloFAS routing artefact"
        else:
            why = "rain-driven rise the model under-predicted"
        lines.append(f"| {e.basin_id} | {e.peak} | {e.peak_over_q2:.2f} | {rise:.2f} | {rain3:.1f} | {mp:.2f} | {why} |")
    lines += ["", f"Missed test events: {n_miss} of {len(test_ev)}.", "",
              "## Reported floods GloFAS does not capture", ""]
    for c in backtests["not_captured_reported_events"]:
        lines.append(f"- {c['event']} ({c['basin']}, reported {c['reported_date']}): GloFAS max in window "
                     f"{c['glofas_max_q_window']:.0f} m3/s vs 2-year level {c['q2']:.0f} m3/s; model alert in "
                     f"the 5 days before: {'yes' if c['model_alert_in_5_days_before'] else 'no'}. {c['note']}")
    (C.RESULTS / "failure_analysis.md").write_text("\n".join(lines) + "\n")


def headline(m):
    t = m["temporal_test"]
    print(json.dumps(rnd({
        "nse_t1_median": t["regression"]["t+1"]["overall"]["median_nse"],
        "nse_t1_persistence_median": t["regression"]["t+1"]["overall"]["median_nse_persistence"],
        "skill_vs_persistence_t1": t["regression"]["t+1"]["overall"]["median_skill_vs_persistence"],
        "model_events": t["events"]["model"]["overall"],
        "persistence_events": t["events"]["persistence"]["overall"],
        "rain_events": t["events"]["rainfall_rule"]["overall"],
        "bss": t["probabilistic"]["brier_skill_score_vs_climatology"],
        "coverage_t1": t["conformal_coverage"].get("t+1"),
        "lobo_events": m["leave_one_basin_out"]["events"]["overall"],
        "lobo_nse_t1": m["leave_one_basin_out"]["regression"]["t+1"]["overall"]["median_nse"],
    }), indent=1))


if __name__ == "__main__":
    main()
