"""SYNTHETIC replay scenarios built on three real cases (the real event is only the template).

A "Swat 2022 type": rapid rainfall-driven surge. Real hourly ERA5 rain for the Swat primary point,
  20 to 29 Aug 2022, unscaled, plus an inserted SYNTHETIC convective burst (design storm) on 26 Aug,
  because ERA5's 0.25 deg cells smooth out cloudbursts: with ERA5 alone (even scaled 3x) the
  synthetic river never reached danger. The burst total is the smallest value in DESIGN_STORM_GRID_MM
  that takes the village above the danger level; it is a scenario design choice that tests the
  warning chain, not a rainfall measurement.
B "Melamchi 2021 type": landslide-dam breach. Real ERA5 rain for the Melamchi point, 10 to 18 June
  2021 (moderate), plus a sudden pulse with no matching rain on 15 June. The upstream node U is
  washed away by the surge; the network then degrades (cloud down, then mesh down) so the village
  node D must fall back to its own siren. Breach timing is approximate (estimate, to verify).
C "Rasuwa 2026 type": a sudden surge with no matching rainfall from across the border. Real ERA5
  rain at the Rasuwa (Kyirong) point, 20 to 28 Aug 2026, plus a fast pulse on 26 Aug. Node U sits
  at the border (Rasuwagadhi), the village node D downstream. The time of day and travel time are
  NOT in any source we could read: both are design choices (estimate, to verify). This scenario
  exists to ask what an upstream sensor could have added; it does not claim lives would have been
  saved, and it does not model debris flow physics.

Burst mode (all scenarios): U checks the river every minute between its 15-minute reports and
transmits at once if the stage has risen 0.3 m above its last report (simulator.burst_packets).

Two nodes per scenario: U upstream, D at the village `travel_steps` x 15 min downstream.
Network failure times are scenario design choices.
Output: results/edge_scenarios.json (15-min series for the demo) and figures/edge_scenario_*.png.
"""

from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from himal_siren import config as C  # noqa: E402
from himal_siren.alerts import messages as MSG  # noqa: E402
from himal_siren.alerts.engine import Evidence, Level, State, step  # noqa: E402
from himal_siren.edge import simulator as S  # noqa: E402
from himal_siren.edge import train_edge as T  # noqa: E402

DESIGN_STORM_GRID_MM = [30, 45, 60, 75, 90, 120, 150]  # SYNTHETIC burst totals tried for scenario A, smallest first

SCENARIOS = {
    "A_swat_2022_type": {
        "basin": "swat_chakdara", "river": "Swat", "country": "Pakistan",
        "start": "2022-08-20", "end": "2022-08-29 23:00", "rain_scale": 1.0, "glof": None,
        "design_storm": {"t0": "2022-08-26 10:00", "hours": 3, "total_mm": None},  # total chosen from the grid
        "u_survive_mult": 1.6, "cloud_down": "2022-08-25 18:00", "mesh_down": None, "travel_steps": 2,
        "template": "Swat flood, late Aug 2022 (rainfall driven)",
    },
    "B_melamchi_2021_type": {
        "basin": "melamchi_bazaar", "river": "Melamchi", "country": "Nepal",
        "start": "2021-06-10", "end": "2021-06-17 23:00", "rain_scale": 1.0,
        "glof": {"t0": "2021-06-15 09:00", "mult": 4.0, "rise_h": 1.0},
        "u_survive_mult": 0.8, "cloud_down": "2021-06-15 06:00", "mesh_down": "2021-06-15 10:45", "travel_steps": 4,
        "template": "Melamchi debris flood, 15 June 2021 (landslide-dam breach, little rain)",
    },
    "C_rasuwa_2026_type": {
        "basin": "rasuwa_bhotekoshi", "river": "Bhote Koshi", "country": "Nepal",
        "start": "2026-08-20", "end": "2026-08-27 23:00", "rain_scale": 1.0, "rain_window_only": True,
        "glof": {"t0": "2026-08-26 03:00", "mult": 5.0, "rise_h": 0.5},
        "u_survive_mult": 0.8, "cloud_down": None, "mesh_down": "2026-08-26 04:30", "travel_steps": 3,
        "template": "Rasuwa flash flood, 26 Aug 2026 (sudden surge from across the border, no matching rain); "
                    "surge time and 45 min travel time are design choices (estimate, to verify)",
    },
}


def cloud_prob(bid: str) -> pd.Series:
    """Daily exceedance probability from the cloud model, if it has been trained."""
    p = C.PROCESSED / "predictions.parquet"
    if not p.exists():
        return pd.Series(dtype=float)
    d = pd.read_parquet(p)
    return d[d.basin_id == bid].set_index("date")["prob_exceed"]


def rain_for(sc: dict) -> pd.Series:
    if sc.get("rain_window_only"):
        # outside the cached 1996 to 2025 record: fetch just this window (same cache as rasuwa_case)
        from himal_siren.data.rasuwa_case import hourly_rain

        r = hourly_rain(sc["basin"], sc["start"][:10], sc["end"][:10])
    else:
        r = T.rain_hourly(sc["basin"])
    r = r[sc["start"]:sc["end"]] * sc["rain_scale"]
    ds = sc.get("design_storm")
    if ds and ds.get("total_mm"):
        idx = pd.date_range(ds["t0"], periods=ds["hours"], freq="h")
        r = r.copy()
        r.loc[idx] = r.reindex(idx).fillna(0).values + ds["total_mm"] / ds["hours"]
    return r


def run_one(name: str, sc: dict, model, tfl: bytes, thr_q: float, thr_rule: float, dy: float) -> dict:
    rain = rain_for(sc)
    cat = S.Catchment()
    dq = dy * cat.area_km2
    glof = None
    if sc["glof"]:
        glof = {"t0": pd.Timestamp(sc["glof"]["t0"]), "q_peak": dq * sc["glof"]["mult"], "rise_h": sc["glof"]["rise_h"]}
    surv_u = float(S.stage(np.array([dq * sc["u_survive_mult"]]), cat)[0])
    u = S.simulate(rain, C.SEED, cat, S.Sensor(survive_stage_m=surv_u, battery_dropouts_per_month=0), glof, dq)["frame"]
    d = S.simulate(rain, C.SEED + 1, cat, S.Sensor(battery_dropouts_per_month=0), glof, dq)["frame"]
    # D sees U's water 30 min later, slightly attenuated
    ts = sc["travel_steps"]
    d["q"] = np.r_[np.full(ts, u.q.iloc[0]), u.q.values[:-ts]] * 0.95
    d["stage_true"] = S.stage(d.q.values, cat)
    rng = np.random.default_rng(C.SEED + 2)
    d["reading"], _ = S.sense(d.stage_true.values, S.Sensor(battery_dropouts_per_month=0), rng)
    d["danger"] = d.q > dq
    d.attrs.update(u.attrs)
    burst_u, burst_val = S.burst_packets(u.stage_true.values, u.reading.values, surv_u,
                                         washed_at=u.attrs.get("washed_at_step"))
    u["reading"] = np.where(burst_u & u.reading.isna().values, burst_val, u.reading.values)
    probs = {}
    for k, f in (("U", u), ("D", d)):
        X, _, t_end = T.windows(f)
        p = np.full(len(f), np.nan)
        p[t_end] = T.int8_predict(tfl, X)
        p[f.reading.isna().values] = np.nan
        probs[k] = p
    sil_u = T.silence_flags(u)
    rule_d = T.rise_1h(d) >= thr_rule
    cp = cloud_prob(sc["basin"])
    cloud_down = pd.Timestamp(sc["cloud_down"]) if sc["cloud_down"] else None
    mesh_down = pd.Timestamp(sc["mesh_down"]) if sc["mesh_down"] else None
    state, prev = State(), Level.NORMAL
    rows, transitions = [], []
    sil_latch = False
    burst_latch = -10**9
    langs = MSG.LANGS_BY_COUNTRY[sc["country"]]
    for i, t in enumerate(d.index):
        cloud_up = cloud_down is None or t < cloud_down
        mesh_up = mesh_down is None or t < mesh_down
        sil_latch = sil_latch or bool(sil_u[i])
        if burst_u[i]:
            burst_latch = i
        burst_on = mesh_up and i - burst_latch < 4 * S.STEPS_PER_H  # a burst packet counts for 4 h
        if mesh_up:
            es = np.nanmax([probs["U"][i], probs["D"][i]]) if not (np.isnan(probs["U"][i]) and np.isnan(probs["D"][i])) else None
        else:
            es = None if np.isnan(probs["D"][i]) else probs["D"][i]  # own node only
        day = t.normalize() - pd.Timedelta(days=1)  # yesterday's issued daily forecast
        cpv = float(cp.get(day)) if day in cp.index else None
        ev = Evidence(cloud_up=cloud_up, mesh_up=mesh_up, cloud_prob=cpv, edge_score=es,
                      silent_while_rising=sil_latch and mesh_up, upstream_burst=burst_on)
        state = step(state, ev)
        if state.changed:
            transitions.append({"time": t.strftime("%Y-%m-%d %H:%M"), "level": state.level.name, "mode": state.mode,
                                "channels": state.channels, "reasons": state.reasons,
                                "messages": MSG.render(state.level, prev, sc["river"], langs)})
        prev = state.level
        rows.append({"t": t.strftime("%Y-%m-%d %H:%M"), "rain": round(float(d.rain_mmh.iloc[i]), 2),
                     "stage_u": round(float(u.stage_true.iloc[i]), 3),
                     "read_u": None if np.isnan(u.reading.iloc[i]) else round(float(u.reading.iloc[i]), 3),
                     "stage_d": round(float(d.stage_true.iloc[i]), 3),
                     "read_d": None if np.isnan(d.reading.iloc[i]) else round(float(d.reading.iloc[i]), 3),
                     "p_d": None if np.isnan(probs["D"][i]) else round(float(probs["D"][i]), 3),
                     "rule_d": bool(rule_d[i]), "level": state.level.name, "mode": state.mode,
                     "cloud_up": cloud_up, "mesh_up": mesh_up})
    onset = np.where(d.danger.values)[0]
    first_lv = {lv: next((r["t"] for r in rows if Level[r["level"]] >= Level[lv]), None) for lv in ("WATCH", "WARNING", "EVACUATE")}
    rule_first = d.index[np.where(rule_d)[0][0]].strftime("%Y-%m-%d %H:%M") if rule_d.any() else None
    res = {
        "SYNTHETIC": True, "template": sc["template"], "basin": sc["basin"], "river": sc["river"],
        "danger_stage_m": float(S.stage(np.array([dq]), cat)[0]),
        "danger_onset_at_village": d.index[onset[0]].strftime("%Y-%m-%d %H:%M") if len(onset) else None,
        "u_washed_away_at": u.index[u.attrs["washed_at_step"]].strftime("%Y-%m-%d %H:%M") if u.attrs.get("washed_at_step") is not None else None,
        "first_level_time": first_lv, "rate_of_rise_rule_first_alert": rule_first,
        "u_burst_packets": [u.index[k].strftime("%Y-%m-%d %H:%M") for k in np.where(burst_u)[0]],
        "design_storm": sc.get("design_storm"), "travel_min": sc["travel_steps"] * S.DT_MIN,
        "cloud_down_at": sc["cloud_down"], "mesh_down_at": sc["mesh_down"],
        "transitions": transitions, "series": rows,
    }
    # lead time = start of the continuous alert episode (level >= X) that is in force at danger onset
    if res["danger_onset_at_village"]:
        k = int(onset[0])
        lv = [Level[r["level"]] for r in rows]
        for name_, L in (("watch", Level.WATCH), ("warning", Level.WARNING), ("evacuate", Level.EVACUATE)):
            if lv[k] >= L:
                j = k
                while j > 0 and lv[j - 1] >= L:
                    j -= 1
                res[f"{name_}_issued_at"] = rows[j]["t"]
                res[f"{name_}_lead_min"] = (k - j) * S.DT_MIN
            else:
                later = next((jj for jj in range(k, len(rows)) if lv[jj] >= L), None)
                res[f"{name_}_issued_at"] = rows[later]["t"] if later is not None else None
                res[f"{name_}_lead_min"] = -(later - k) * S.DT_MIN if later is not None else None
        if rule_d.any():
            rk = np.where(rule_d)[0]
            before = rk[(rk <= k) & (rk >= k - 2 * S.STEPS_PER_H)]  # rule alerts in the 2 h before onset
            res["rule_lead_min"] = float((k - before.min()) * S.DT_MIN) if len(before) else None
    plot(name, res, C.FIGURES / f"edge_scenario_{name}.png")
    return res


def plot(name, res, path):
    s = pd.DataFrame(res["series"])
    s["t"] = pd.to_datetime(s.t)
    on = pd.Timestamp(res["danger_onset_at_village"]) if res["danger_onset_at_village"] else s.t.iloc[len(s) // 2]
    s = s[(s.t >= on - pd.Timedelta(hours=36)) & (s.t <= on + pd.Timedelta(hours=18))]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(9, 5), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    ax.plot(s.t, s.stage_d, color="black", lw=1.2, label="village node D, true stage")
    ax.plot(s.t, s.read_u, color="#7f7f7f", lw=0.8, label="upstream node U readings")
    ax.axhline(res["danger_stage_m"], color="#b22222", ls="--", lw=1, label="danger level")
    if res["u_washed_away_at"]:
        ax.axvline(pd.Timestamp(res["u_washed_away_at"]), color="#7030a0", lw=1.5, label="U washed away (silent)")
    colors = {"WATCH": "#ffd966", "WARNING": "#f4b183", "EVACUATE": "#ff0000"}
    for lv, c in colors.items():
        t_ = res.get(f"{lv.lower()}_issued_at") or res["first_level_time"][lv]
        if t_:
            ax.axvline(pd.Timestamp(t_), color=c, lw=2, label=f"{lv} issued")
    ax.set_ylabel("stage (m)")
    ax.legend(fontsize=6.5, loc="upper left")
    ax.set_title(f"SYNTHETIC scenario {name}: template {res['template'].split(' (')[0]}", fontsize=8.5, loc="left")
    ax2.bar(s.t, s.rain, width=1 / 96, color="#5b9bd5")
    ax2.set_ylabel("rain mm/h", fontsize=8)
    for col, y, lab in (("cloud_up", -0.15, "cloud"), ("mesh_up", -0.3, "mesh")):
        down = s[~s[col]]
        if len(down):
            ax2.annotate(f"{lab} down from {down.t.iloc[0]:%d %b %H:%M}", (0.01, 0.85 if lab == "cloud" else 0.65),
                         xycoords="axes fraction", fontsize=7)
    ax2.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(model, tfl, thr_q, thr_rule, dy) -> dict:
    out = {}
    for name, sc in SCENARIOS.items():
        if sc.get("design_storm"):
            for mm in DESIGN_STORM_GRID_MM:  # smallest burst that reaches danger (scenario design, logged)
                sc["design_storm"]["total_mm"] = mm
                res = run_one(name, sc, model, tfl, thr_q, thr_rule, dy)
                if res["danger_onset_at_village"]:
                    break
            res["design_storm_grid_mm"] = DESIGN_STORM_GRID_MM
        else:
            res = run_one(name, sc, model, tfl, thr_q, thr_rule, dy)
        out[name] = res
    (C.RESULTS / "edge_scenarios.json").write_text(json.dumps(out, default=float))
    summary = {k: {kk: v for kk, v in r.items() if kk not in ("series",)} for k, r in out.items()}
    (C.RESULTS / "edge_scenarios_summary.json").write_text(json.dumps(summary, indent=2, default=float))
    return out
