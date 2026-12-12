"""Event scoring and baseline logic, on small SYNTHETIC inputs."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from himal_siren.models import common as M


def rows(n=60):
    return pd.DataFrame({"date": pd.date_range("2021-06-01", periods=n)})


def ev(start, peak, end):
    return pd.DataFrame([{"basin_id": "x", "start": start, "peak": peak, "end": end, "split": "test"}])


def test_hit_with_lead_time():
    r = rows()
    a = r.date.isin(pd.to_datetime(["2021-06-08"]))
    s = M.score_events(r, a, ev("2021-06-10", "2021-06-12", "2021-06-14"))
    assert (s["hits"], s["misses"], s["false_alarms"]) == (1, 0, 0)
    assert s["leads"] == [4]


def test_alert_on_peak_day_is_a_miss():
    r = rows()
    a = r.date.isin(pd.to_datetime(["2021-06-12"]))
    s = M.score_events(r, a, ev("2021-06-10", "2021-06-12", "2021-06-14"))
    assert (s["hits"], s["misses"]) == (0, 1)
    assert s["false_alarms"] == 0  # inside the event window, so not a false alarm either


def test_alert_too_early_is_false_alarm_and_miss():
    r = rows()
    a = r.date.isin(pd.to_datetime(["2021-06-02"]))
    s = M.score_events(r, a, ev("2021-06-20", "2021-06-22", "2021-06-23"))
    assert (s["hits"], s["misses"], s["false_alarms"]) == (0, 1, 1)


def test_episodes_merge_close_alert_days():
    r = rows()
    a = r.date.isin(pd.to_datetime(["2021-06-02", "2021-06-03", "2021-06-05", "2021-06-20"]))
    s = M.score_events(r, a, ev("2021-07-20", "2021-07-22", "2021-07-23"))
    assert s["episodes"] == 2 and s["false_alarms"] == 2


def test_summary_rates():
    out = M.summarise_scores([{"hits": 3, "misses": 1, "false_alarms": 2, "episodes": 5, "leads": [1, 2, 3], "years": 2}])
    assert out["pod"] == 0.75 and out["far"] == 0.4 and out["csi"] == pytest.approx(0.5)
    assert out["median_lead_days"] == 2 and out["median_lead_hours"] == 48
    assert out["false_alarms_per_basin_season"] == 1


def test_nse_kge_perfect_and_mean():
    o = np.array([1.0, 2.0, 3.0, 4.0])
    assert M.nse(o, o) == 1 and M.kge(o, o) == pytest.approx(1)
    assert M.nse(o, np.full(4, o.mean())) == 0
