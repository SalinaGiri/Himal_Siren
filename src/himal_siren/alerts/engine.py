"""Alert state machine: NORMAL -> WATCH -> WARNING -> EVACUATE, with hysteresis and degraded modes.

Evidence per tick (hourly or daily):
- cloud: exceedance probability for the next 1 to 3 days (daily ML forecast), if the cloud is up;
- edge: surge score from the int8 model on a river node, and "silence while rising" flags;
- link state: is the cloud reachable, is the LoRa mesh up.

Modes:
  A  CLOUD_AND_MESH : all evidence, all channels.
  B  MESH_ONLY      : cloud down. Edge models on the mesh decide; gateway SMS via its own GSM modem.
  C  LOCAL_ONLY     : mesh down. Each node decides on its own reading and sounds its own siren.

Rules:
- Escalation is immediate, to whatever level the evidence supports.
- De-escalation is one level at a time, only after the evidence has stayed below the current
  level for `hold_ticks` consecutive ticks (longer for EVACUATE). This avoids flip-flopping.
- The cloud alone can raise at most WARNING: a 1 to 3 day forecast is not an evacuation order.
  EVACUATE needs edge evidence of a surge in progress (or a node going silent on rising water
  combined with a high cloud probability).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class Level(IntEnum):
    NORMAL = 0
    WATCH = 1
    WARNING = 2
    EVACUATE = 3


class Mode:
    CLOUD_AND_MESH = "A_cloud_and_mesh"
    MESH_ONLY = "B_mesh_only"
    LOCAL_ONLY = "C_local_only"


CHANNELS = {
    Mode.CLOUD_AND_MESH: {Level.NORMAL: [], Level.WATCH: ["sms"], Level.WARNING: ["sms", "loudspeaker"],
                          Level.EVACUATE: ["siren", "loudspeaker", "sms"]},
    Mode.MESH_ONLY: {Level.NORMAL: [], Level.WATCH: ["sms"], Level.WARNING: ["sms", "loudspeaker"],
                     Level.EVACUATE: ["siren", "loudspeaker", "sms"]},
    # mesh down: no SMS relay, no remote loudspeakers; the node only has its own siren
    Mode.LOCAL_ONLY: {Level.NORMAL: [], Level.WATCH: [], Level.WARNING: ["siren_short"],
                      Level.EVACUATE: ["siren"]},
}


@dataclass
class Thresholds:
    cloud_watch: float = 0.3
    cloud_warning: float = 0.6
    edge_watch: float = 0.3
    edge_warning: float = 0.6
    edge_evacuate: float = 0.85
    hold_ticks: int = 6
    hold_ticks_evacuate: int = 12


@dataclass
class Evidence:
    cloud_up: bool = True
    mesh_up: bool = True
    cloud_prob: float | None = None  # P(exceed 2-year level in next 1 to 3 days)
    edge_score: float | None = None  # max surge score over reporting nodes (or own node in mode C)
    silent_while_rising: bool = False  # a node went quiet while upstream stage was rising
    upstream_burst: bool = False  # an upstream node sent a burst-mode rapid-rise packet (minute-level check)


@dataclass
class State:
    level: Level = Level.NORMAL
    mode: str = Mode.CLOUD_AND_MESH
    below_count: int = 0
    reasons: list[str] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)
    changed: bool = False


def mode_of(ev: Evidence) -> str:
    if not ev.mesh_up:
        return Mode.LOCAL_ONLY
    if not ev.cloud_up:
        return Mode.MESH_ONLY
    return Mode.CLOUD_AND_MESH


def target_level(ev: Evidence, th: Thresholds, mode: str) -> tuple[Level, list[str]]:
    lvl, why = Level.NORMAL, []
    if mode == Mode.CLOUD_AND_MESH and ev.cloud_prob is not None:
        if ev.cloud_prob >= th.cloud_warning:
            lvl, why = Level.WARNING, why + [f"cloud forecast p={ev.cloud_prob:.2f} >= {th.cloud_warning}"]
        elif ev.cloud_prob >= th.cloud_watch:
            lvl, why = Level.WATCH, why + [f"cloud forecast p={ev.cloud_prob:.2f} >= {th.cloud_watch}"]
    if ev.edge_score is not None:
        e = ev.edge_score
        edge_lvl = (Level.EVACUATE if e >= th.edge_evacuate else Level.WARNING if e >= th.edge_warning
                    else Level.WATCH if e >= th.edge_watch else Level.NORMAL)
        if edge_lvl > Level.NORMAL:
            why.append(f"edge surge score {e:.2f}")
        lvl = max(lvl, edge_lvl)
    if ev.upstream_burst and mode != Mode.LOCAL_ONLY:
        # burst packet: the node saw a fast rise between its 15-minute reports and sent at once
        why.append("upstream node rapid-rise burst packet")
        lvl = max(lvl, Level.WARNING)
    if ev.silent_while_rising and mode != Mode.LOCAL_ONLY:
        # silence is a signal: a node lost on rising water is treated as evidence, not missing data
        sil = Level.EVACUATE if (ev.cloud_prob or 0) >= th.cloud_warning or lvl >= Level.WARNING else Level.WARNING
        why.append("node silent while upstream stage rising")
        lvl = max(lvl, sil)
    return lvl, why


def step(state: State, ev: Evidence, th: Thresholds = Thresholds()) -> State:
    mode = mode_of(ev)
    tgt, why = target_level(ev, th, mode)
    new = State(level=state.level, mode=mode, below_count=state.below_count, reasons=why)
    if tgt > state.level:
        new.level, new.below_count = tgt, 0
    elif tgt < state.level:
        new.below_count = state.below_count + 1
        hold = th.hold_ticks_evacuate if state.level == Level.EVACUATE else th.hold_ticks
        if new.below_count >= hold:
            new.level, new.below_count = Level(state.level - 1), 0
            new.reasons = why + [f"evidence below {state.level.name} for {hold} ticks"]
    else:
        new.below_count = 0
    new.changed = new.level != state.level
    new.channels = CHANNELS[mode][new.level] if new.changed or new.level > Level.NORMAL else []
    return new


def run(evidence: list[Evidence], th: Thresholds = Thresholds()) -> list[State]:
    s, out = State(), []
    for ev in evidence:
        s = step(s, ev, th)
        out.append(s)
    return out
