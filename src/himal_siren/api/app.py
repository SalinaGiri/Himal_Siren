"""FastAPI service. Serves real outputs from results/ and data/processed (nothing hard-coded).

Run: uvicorn himal_siren.api.app:app --reload  (with PYTHONPATH=src)
"""



import json
from functools import lru_cache
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from himal_siren import config as C
from himal_siren.alerts.engine import Evidence, Level, State, step
from himal_siren.alerts import messages as MSG

app = FastAPI(title="Himal Siren API", version="0.1.0",
              description="Flood forecasts, alerts, backtests and SYNTHETIC edge simulations.")


def _json(name: str) -> dict:
    p = C.RESULTS / name
    if not p.exists():
        raise HTTPException(503, f"{name} not built yet: run make")
    return json.loads(p.read_text())


@lru_cache(maxsize=1)
def _preds() -> pd.DataFrame:
    p = C.PROCESSED / "predictions.parquet"
    if not p.exists():
        raise HTTPException(503, "predictions not built yet: run make train")
    return pd.read_parquet(p)


def _basins() -> dict:
    import yaml

    return {b["id"]: b for b in yaml.safe_load(C.BASINS_YAML.read_text())["basins"]}


@app.get("/health")
def health() -> dict:
    files = ["metrics.json", "backtest.json", "edge_metrics.json", "data_quality.json"]
    return {"status": "ok", "results_present": {f: (C.RESULTS / f).exists() for f in files}}


@app.get("/forecast/{basin}")
def forecast(basin: str, date: Optional[str] = Query(None, description="issue date YYYY-MM-DD; default latest")) -> dict:
    p = _preds()
    g = p[p.basin_id == basin]
    if g.empty:
        raise HTTPException(404, f"unknown basin {basin}")
    row = g.iloc[-1] if date is None else g[g.date == pd.Timestamp(date)].iloc[0] if (g.date == pd.Timestamp(date)).any() else None
    if row is None:
        raise HTTPException(404, f"no forecast for {date}")
    levels = _json("flood_levels.json")[basin]
    out = {"basin": basin, "issued_for": row.date.strftime("%Y-%m-%d"), "split": row.split,
           "q2_m3s": levels["q2"], "q10_m3s": levels["q10"], "prob_exceed_q2_next_1_3d": float(row.prob_exceed),
           "horizons": []}
    for h in (1, 2, 3):
        out["horizons"].append({"lead_days": h, "median_m3s": float(row.get(f"q50_t{h}", row[f"pred_q_t{h}"])),
                                "lo80_m3s": float(row.get(f"lo_t{h}", float("nan"))),
                                "hi80_m3s": float(row.get(f"hi_t{h}", float("nan")))})
    return out


@app.get("/alerts/{basin}")
def alerts(basin: str, date: Optional[str] = None, cloud_up: bool = True, mesh_up: bool = True,
           edge_score: Optional[float] = None) -> dict:
    """Alert level from the latest cloud forecast plus optional edge evidence (degraded modes)."""
    f = forecast(basin, date)
    thr = _json("threshold_selection.json")
    ev = Evidence(cloud_up=cloud_up, mesh_up=mesh_up, cloud_prob=f["prob_exceed_q2_next_1_3d"], edge_score=edge_score)
    s = step(State(), ev)
    b = _basins().get(basin, {})
    langs = MSG.LANGS_BY_COUNTRY.get(b.get("country", "Nepal"), ["en"])
    return {"basin": basin, "issued_for": f["issued_for"], "level": s.level.name, "mode": s.mode,
            "channels": s.channels, "reasons": s.reasons,
            "model_threshold_validation_chosen": thr["model_thresholds"][str(thr["chosen_cost_ratio"])],
            "messages": MSG.render(s.level, Level.NORMAL, b.get("river", basin), langs)}


@app.get("/backtest/{event}")
def backtest(event: str) -> dict:
    bt = _json("backtest.json")
    for e in bt["captured_events"]:
        if f"{e['basin']}_{e['peak']}" == event or e["basin"] == event:
            return e
    for e in bt["not_captured_reported_events"]:
        if e["event"] == event:
            return e
    raise HTTPException(404, f"unknown event {event}; see /backtest/index")


@app.get("/backtest")
def backtest_index() -> dict:
    bt = _json("backtest.json")
    return {"captured": [f"{e['basin']}_{e['peak']}" for e in bt["captured_events"]],
            "not_captured": [e["event"] for e in bt["not_captured_reported_events"]]}


@app.get("/edge/simulate")
def edge_simulate(scenario: Optional[str] = None) -> dict:
    """SYNTHETIC edge scenario replays (precomputed by make edge)."""
    sc = _json("edge_scenarios.json")
    if scenario is None:
        return {"SYNTHETIC": True, "scenarios": list(sc)}
    if scenario not in sc:
        raise HTTPException(404, f"unknown scenario; choose from {list(sc)}")
    return sc[scenario]


@app.get("/validation")
def validation() -> dict:
    return {"metrics": _json("metrics.json"), "threshold_selection": _json("threshold_selection.json"),
            "edge_metrics_SYNTHETIC": _json("edge_metrics.json")}
