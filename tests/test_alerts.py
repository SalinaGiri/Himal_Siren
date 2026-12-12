"""State machine, hysteresis, degraded modes and message templates."""

from __future__ import annotations

import pytest

from himal_siren.alerts import messages as M
from himal_siren.alerts.engine import CHANNELS, Evidence, Level, Mode, State, Thresholds, run, step

TH = Thresholds(hold_ticks=3, hold_ticks_evacuate=5)


def levels(evs):
    return [s.level for s in run(evs, TH)]


def test_starts_normal_and_stays_normal_without_evidence():
    assert levels([Evidence()] * 5) == [Level.NORMAL] * 5


@pytest.mark.parametrize("p,expected", [(0.1, Level.NORMAL), (0.3, Level.WATCH), (0.59, Level.WATCH),
                                        (0.6, Level.WARNING), (0.99, Level.WARNING)])
def test_cloud_levels_and_cloud_never_evacuates_alone(p, expected):
    assert step(State(), Evidence(cloud_prob=p), TH).level == expected


@pytest.mark.parametrize("e,expected", [(0.2, Level.NORMAL), (0.3, Level.WATCH), (0.6, Level.WARNING),
                                        (0.85, Level.EVACUATE)])
def test_edge_levels(e, expected):
    assert step(State(), Evidence(edge_score=e), TH).level == expected


def test_escalation_is_immediate_and_can_skip_levels():
    assert levels([Evidence(), Evidence(edge_score=0.95)]) == [Level.NORMAL, Level.EVACUATE]


def test_deescalation_one_level_at_a_time_after_hold():
    evs = [Evidence(edge_score=0.95)] + [Evidence()] * 20
    lv = levels(evs)
    assert lv[:5] == [Level.EVACUATE] * 5  # evacuate held for 5 ticks (1 + 4 below)
    assert lv[5] == Level.WARNING
    assert lv[5:8] == [Level.WARNING] * 3 and lv[8] == Level.WATCH
    assert lv[-1] == Level.NORMAL
    # never drops two levels in one tick
    assert all(a - b <= 1 for a, b in zip(lv, lv[1:]))


def test_hysteresis_prevents_flip_flop():
    # evidence oscillates around the warning threshold every tick
    evs = [Evidence(cloud_prob=0.65), Evidence(cloud_prob=0.55)] * 10
    lv = levels(evs)
    assert lv.count(Level.WARNING) == len(lv)  # never drops: below-count resets on each high tick


def test_reescalation_resets_hold_counter():
    evs = [Evidence(cloud_prob=0.7), Evidence(), Evidence(), Evidence(cloud_prob=0.7), Evidence(), Evidence()]
    assert levels(evs) == [Level.WARNING] * 6


def test_mode_a_b_c_selection_and_channels():
    a = step(State(), Evidence(cloud_prob=0.7, edge_score=0.9), TH)
    b = step(State(), Evidence(cloud_up=False, cloud_prob=0.7, edge_score=0.9), TH)
    c = step(State(), Evidence(cloud_up=False, mesh_up=False, edge_score=0.9), TH)
    assert (a.mode, b.mode, c.mode) == (Mode.CLOUD_AND_MESH, Mode.MESH_ONLY, Mode.LOCAL_ONLY)
    assert a.level == b.level == c.level == Level.EVACUATE
    assert "sms" in a.channels and "sms" in b.channels
    assert c.channels == ["siren"]  # mesh down: only the node's own siren


def test_mode_b_ignores_stale_cloud_forecast():
    s = step(State(), Evidence(cloud_up=False, cloud_prob=0.95), TH)
    assert s.level == Level.NORMAL  # cloud down: its last forecast is not trusted


def test_mode_c_node_still_evacuates_when_everything_else_is_down():
    s = step(State(), Evidence(cloud_up=False, mesh_up=False, edge_score=0.99), TH)
    assert s.level == Level.EVACUATE and s.channels == ["siren"]


def test_silence_is_a_signal():
    assert step(State(), Evidence(silent_while_rising=True), TH).level == Level.WARNING
    s = step(State(), Evidence(silent_while_rising=True, cloud_prob=0.7), TH)
    assert s.level == Level.EVACUATE
    assert any("silent" in r for r in s.reasons)


def test_channels_defined_for_every_mode_and_level():
    for mode in (Mode.CLOUD_AND_MESH, Mode.MESH_ONLY, Mode.LOCAL_ONLY):
        assert set(CHANNELS[mode]) == set(Level)
        assert CHANNELS[mode][Level.EVACUATE]


def test_templates_complete_and_flagged():
    keys = {"WATCH", "WARNING", "EVACUATE", "ALL_CLEAR"}
    for lang in ("en", "ne", "ur", "ps"):
        assert set(M.TEMPLATES[lang]) == keys
        for k, t in M.TEMPLATES[lang].items():
            if not (lang == "ne" and k not in M.NE_DRAFT_KEYS):  # reviewed Nepali texts name no river
                assert "{river}" in t
            assert "\u2014" not in t  # no em dashes
    assert M.REVIEW_STATUS["ur"] == M.REVIEW_STATUS["ps"] == "machine draft, needs native review"


def test_render_all_clear_only_after_alert():
    assert M.render(Level.NORMAL, Level.NORMAL, "Swat", ["en"]) == []
    out = M.render(Level.NORMAL, Level.WATCH, "Swat", ["en", "ur"])
    assert out[0]["text"].startswith("The flood danger") and out[1]["review_status"].startswith("machine")
    ev = M.render(Level.EVACUATE, Level.WARNING, "Bagmati", M.LANGS_BY_COUNTRY["Nepal"])
    assert ev[0]["lang"] == "ne" and ev[0]["text"].startswith("खतरा! बाढी आउँदैछ।")
    assert ev[0]["review_status"] == "reviewed by a native speaker" and "Bagmati" in ev[1]["text"]
    clear = M.render(Level.NORMAL, Level.WATCH, "Bagmati", ["ne"])
    assert clear[0]["review_status"].startswith("draft")


def test_upstream_burst_raises_warning_but_not_in_local_only_mode():
    s = step(State(), Evidence(upstream_burst=True))
    assert s.level == Level.WARNING and "burst" in s.reasons[0]
    s = step(State(), Evidence(upstream_burst=True, mesh_up=False, cloud_up=False))
    assert s.level == Level.NORMAL  # a burst packet cannot arrive without the mesh
