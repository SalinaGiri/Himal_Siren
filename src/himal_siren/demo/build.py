"""`make demo`: bake real outputs from results/ and data/processed into demo/data/demo.json.

The static site in demo/ reads only that file, so it can be served from GitHub Pages with no
backend. Every number shown in the demo comes from here.
"""

from __future__ import annotations

import json
import shutil

import numpy as np
import pandas as pd
import yaml

from himal_siren import config as C
from himal_siren.alerts import messages as MSG
from himal_siren.alerts.engine import Evidence, Level, State, step

DEMO = C.ROOT / "demo"
DRAFT = True
REPLAY_DAYS_BEFORE, REPLAY_DAYS_AFTER = 20, 10


def r(x, k=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), k)


def basins_block(preds, basins):
    out = []
    last_date = preds.date.max()
    for b in basins:
        g = preds[(preds.basin_id == b["id"]) & (preds.date == last_date)]
        prob = float(g.prob_exceed.iloc[0]) if len(g) else 0.0
        s = step(State(), Evidence(cloud_prob=prob))
        out.append({"id": b["id"], "river": b["river"], "station": b["station"], "country": b["country"],
                    "lat": b["glofas_cell"]["lat"], "lon": b["glofas_cell"]["lon"], "prob": prob, "level": s.level.name})
    return out, last_date.strftime("%Y-%m-%d")


def replay(df, preds, basin, peak, title, note, river, country, alert_thr, first_alert_date=None):
    g = df[df.basin_id == basin].set_index("date")
    p = preds[preds.basin_id == basin].set_index("date")
    met = pd.read_parquet(C.PROCESSED / "era5_daily.parquet")
    rain = met[met.basin_id == basin].set_index("date")["precipitation_sum"]
    peak = pd.Timestamp(peak)
    days = pd.date_range(peak - pd.Timedelta(days=REPLAY_DAYS_BEFORE), peak + pd.Timedelta(days=REPLAY_DAYS_AFTER))
    state, prev, rows, trans, first_alert = State(), Level.NORMAL, [], [], None
    langs = MSG.LANGS_BY_COUNTRY[country]
    for i, d in enumerate(days):
        issued = d - pd.Timedelta(days=1)  # forecast for day d issued at the end of day d-1
        prob = float(p.prob_exceed.get(issued, np.nan)) if issued in p.index else None
        state = step(state, Evidence(cloud_prob=prob), )
        if first_alert_date is not None and d == pd.Timestamp(first_alert_date):
            first_alert = i  # same definition as results/backtest.json (first alert inside the event window)
        if state.changed:
            trans.append({"i": i, "level": state.level.name, "messages": MSG.render(state.level, prev, river, langs)})
        prev = state.level
        rows.append({"date": d.strftime("%Y-%m-%d"), "q_obs": r(g.q_obs_t.get(d)), "rain": r(rain.get(d), 1),
                     "q50": r(p.q50_t1.get(issued)) if issued in p.index else None,
                     "lo": r(p.lo_t1.get(issued)) if issued in p.index else None,
                     "hi": r(p.hi_t1.get(issued)) if issued in p.index else None,
                     "prob": r(prob, 3) if prob is not None else None, "level": state.level.name})
    return {"title": title, "note": note, "basin": basin, "q2": r(g.q2.iloc[0]), "days": rows,
            "transitions": trans, "first_alert_i": first_alert}


def edge_block():
    p = C.RESULTS / "edge_scenarios.json"
    if not p.exists():
        return {}
    sc = json.loads(p.read_text())
    out = {}
    for k, v in sc.items():
        s = pd.DataFrame(v["series"])
        on = pd.Timestamp(v["danger_onset_at_village"]) if v.get("danger_onset_at_village") else pd.to_datetime(s.t).iloc[len(s) // 2]
        t = pd.to_datetime(s.t)
        keep = (t >= on - pd.Timedelta(hours=24)) & (t <= on + pd.Timedelta(hours=12))
        s = s[keep].reset_index(drop=True)
        s = s.astype(object).where(s.notna(), None)  # NaN is not valid JSON
        times = list(s.t)
        trans = []
        prev_level = Level.NORMAL
        langs = MSG.LANGS_BY_COUNTRY["Pakistan" if v["basin"] in ("swat_chakdara", "kabul_nowshera", "chitral_chitral",
                                                                   "hunza_danyore", "kunhar_garhi_habibullah") else "Nepal"]
        for tr in v["transitions"]:
            # re-render from the current templates so the demo never shows stale message text
            tr = dict(tr, messages=MSG.render(Level[tr["level"]], prev_level, v["river"], langs))
            prev_level = Level[tr["level"]]
            if tr["time"] in times:
                trans.append({"i": times.index(tr["time"]), "level": tr["level"], "messages": tr["messages"]})
            elif pd.Timestamp(tr["time"]) < pd.Timestamp(times[0]):
                trans.append({"i": 0, "level": tr["level"], "messages": tr["messages"]})
        out[k] = {"title": f"{k.replace('_', ' ')} (SYNTHETIC)", "note": f"SYNTHETIC replay. Template: {v['template']}. "
                  f"Real ERA5 rain, simulated river and sensors. Cloud down: {v.get('cloud_down_at') or 'never'}; mesh down: "
                  f"{v.get('mesh_down_at') or 'never'} (scenario design).",
                  "danger_stage_m": v["danger_stage_m"], "series": s.to_dict(orient="records"), "transitions": trans}
    return out


def validation_block():
    m = json.loads((C.RESULTS / "metrics.json").read_text())
    t = m["temporal_test"]
    e = m.get("edge") or json.loads((C.RESULTS / "edge_metrics.json").read_text())
    reg = t["regression"]["t+1"]["overall"]
    ev = t["events"]
    ci = t["bootstrap_ci"]

    def ci_s(k, scale=1.0, unit=""):
        c = ci.get(k)
        return f"95% CI {c['ci95_low'] * scale:.2f} to {c['ci95_high'] * scale:.2f}{unit}" if c else ""

    model = ev["model"]["overall"]
    cards = [
        {"label": "Median NSE, 1 day ahead (test, 10 basins)", "value": f"{reg['median_nse']:.2f}", "ci": ci_s("median_nse_t1")},
        {"label": "Persistence median NSE (same rows)", "value": f"{reg['median_nse_persistence']:.2f}"},
        {"label": "Probability of detection (2-yr floods, test)", "value": fmt(model["pod"]), "ci": ci_s("pod")},
        {"label": "False alarm ratio (test)", "value": fmt(model["far"]), "ci": ci_s("far")},
        {"label": "Median lead time before peak", "value": f"{fmt(model['median_lead_days'], 1)} d", "ci": ci_s("median_lead_days", unit=" d")},
        {"label": "Edge int8 model size (SYNTHETIC)", "value": f"{e['model']['tflite_int8_kb']:.1f} KB"},
    ]
    rows = []
    for name, lab in [("model", "LightGBM classifier"), ("persistence", "Persistence (Q yesterday above 2-yr level)"),
                      ("climatology", "Day-of-year climatology"), ("rainfall_rule", "Rainfall threshold rule")]:
        o = ev[name]["overall"]
        rows.append([lab, o["events"], fmt(o["pod"]), fmt(o["far"]), fmt(o["csi"]), fmt(o["false_alarms_per_basin_season"]),
                     fmt(o["median_lead_days"], 1)])
    lobo = m["leave_one_basin_out"]["events"]["overall"]
    rows.append(["LightGBM, leave-one-basin-out", lobo["events"], fmt(lobo["pod"]), fmt(lobo["far"]), fmt(lobo["csi"]),
                 fmt(lobo["false_alarms_per_basin_season"]), fmt(lobo["median_lead_days"], 1)])
    per = t["regression"]["t+1"]["per_basin"]
    reg_rows = [[b, f"{v['nse']:.2f}", f"{v['nse_persistence']:.2f}", f"{v['nse_climatology']:.2f}", f"{v['kge']:.2f}",
                 f"{v['skill_vs_persistence']:.2f}"] for b, v in per.items()]
    et = e["test"]
    edge_rows = [[k, o["events"], fmt(o["pod"]), fmt(o["false_alarms_per_node_month"]), fmt(o["median_lead_min"], 0)]
                 for k, o in et.items()]
    return {
        "cards": cards,
        "tables": [
            {"title": "Flood events on the test period (2020 to May 2025): model vs baselines", "columns":
             ["Method", "Events", "POD", "FAR", "CSI", "False alarms per basin-season", "Median lead (days)"], "rows": rows,
             "note": "Thresholds chosen on validation (2015 to 2019) with cost ratio C=10. Events = GloFAS above the 2-year level."},
            {"title": "Discharge forecast skill, 1 day ahead, per basin (test)", "columns":
             ["Basin", "NSE model", "NSE persistence", "NSE climatology", "KGE model", "Skill vs persistence (MSE)"], "rows": reg_rows},
            {"title": "Edge surge detection (SYNTHETIC test seasons)", "columns": ["Detector", "Events", "POD", "False alarms per node-month", "Median lead (min)"],
             "rows": edge_rows, "note": "Simulated sensors driven by real ERA5 rainfall; not real sensor data."},
        ],
        "figures": [{"title": "Threshold trade-off (validation)", "src": "figures/threshold_tradeoff.png"},
                    {"title": "Reliability (test)", "src": "figures/reliability_test.png"}],
    }


def fmt(v, k=2):
    return "n/a" if v is None else f"{v:.{k}f}"


def main():
    df = pd.read_parquet(C.PROCESSED / "features.parquet")
    preds = pd.read_parquet(C.PROCESSED / "predictions.parquet")
    basins = yaml.safe_load(C.BASINS_YAML.read_text())["basins"]
    bmeta = {b["id"]: b for b in basins}
    bt = json.loads((C.RESULTS / "backtest.json").read_text())
    thr = json.loads((C.RESULTS / "threshold_selection.json").read_text())
    alert_thr = thr["model_thresholds"][str(thr["chosen_cost_ratio"])]
    blk, map_date = basins_block(preds, basins)
    replays = {}
    for e in bt["captured_events"]:
        b = bmeta[e["basin"]]
        lead = f"first alert {e['lead_days']} days before the peak" if e["lead_days"] is not None else "no alert before the peak"
        replays[f"{e['basin']}_{e['peak']}"] = replay(
            df, preds, e["basin"], e["peak"], f"{b['river']} at {b['station']}, peak {e['peak']}",
            f"Real GloFAS discharge and real model forecasts (test period, never used for training or tuning). Daily resolution: {lead}.",
            b["river"], b["country"], alert_thr, e.get("first_alert"))
    for e in bt["not_captured_reported_events"]:
        b = bmeta[e["basin"]]
        replays[e["event"]] = replay(
            df, preds, e["basin"], e["reported_date"], f"{b['river']} at {b['station']}, reported flood {e['reported_date']} (GloFAS misses it)",
            "Reported flood that daily GloFAS does not capture (see results/glofas_vs_reported.json). The cloud layer alone cannot warn "
            "for this; this is the case for the edge layer.", b["river"], b["country"], alert_thr)
    data = {"draft": DRAFT, "generated_from": "results/*.json via make demo", "map_date": map_date, "basins": blk,
            "replays": replays, "edge": edge_block(), "validation": validation_block()}
    (DEMO / "data").mkdir(parents=True, exist_ok=True)
    (DEMO / "data" / "demo.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False))
    (DEMO / "figures").mkdir(exist_ok=True)
    for f in ("threshold_tradeoff.png", "reliability_test.png"):
        if (C.FIGURES / f).exists():
            shutil.copy(C.FIGURES / f, DEMO / "figures" / f)
    print("demo.json written:", len(replays), "replays,", len(data["edge"]), "edge scenarios")


if __name__ == "__main__":
    main()
