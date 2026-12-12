"""Architecture and degraded-mode diagrams (matplotlib PNG/SVG, plus Mermaid sources)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from himal_siren import config as C  # noqa: E402

COL = {"edge": "#e2efda", "mesh": "#fff2cc", "cloud": "#ddebf7", "out": "#fce4d6", "data": "#ededed"}


def box(ax, x, y, w, h, text, kind, fs=7.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.02",
                                fc=COL[kind], ec="#404040", lw=0.9))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, wrap=True)
    return (x, y, w, h)


def arrow(ax, a, b, text="", style="-|>", color="#404040", ls="-", rad=0.0, fs=6.5):
    (x1, y1, w1, h1), (x2, y2, w2, h2) = a, b
    p1 = (x1 + w1 / 2, y1 + h1 / 2)
    p2 = (x2 + w2 / 2, y2 + h2 / 2)
    # clip to box edges approximately
    def edge(p, q, w, h):
        dx, dy = q[0] - p[0], q[1] - p[1]
        tx = (w / 2) / abs(dx) if dx else 1e9
        ty = (h / 2) / abs(dy) if dy else 1e9
        t = min(tx, ty)
        return (p[0] + dx * t, p[1] + dy * t)
    s, e = edge(p1, p2, w1, h1), edge(p2, p1, w2, h2)
    ax.add_patch(FancyArrowPatch(s, e, arrowstyle=style, mutation_scale=9, color=color, lw=1.0, ls=ls,
                                 connectionstyle=f"arc3,rad={rad}"))
    if text:
        ax.text((s[0] + e[0]) / 2, (s[1] + e[1]) / 2 + 0.012, text, fontsize=fs, ha="center", color=color,
                bbox=dict(fc="white", ec="none", pad=0.5))


def architecture(path_png, path_svg):
    fig, ax = plt.subplots(figsize=(12, 6.8))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.text(0.01, 0.97, "Himal Siren architecture: cloud forecasting + offline-first edge warning", fontsize=11, weight="bold")
    # edge layer
    ax.text(0.02, 0.88, "EDGE (works offline)", fontsize=8, color="#375623", weight="bold")
    n1 = box(ax, 0.02, 0.72, 0.16, 0.12, "Upstream river node\n(border / glacier outlet)\nESP32 + radar/ultrasonic\nint8 surge model", "edge", 6.8)
    n2 = box(ax, 0.02, 0.52, 0.16, 0.12, "Village river node\nESP32 + ultrasonic\nint8 surge model\nlocal siren relay", "edge", 6.8)
    sir = box(ax, 0.02, 0.30, 0.16, 0.12, "Sirens\n(node GPIO relay,\nsolar + battery)", "out")
    # mesh
    ax.text(0.24, 0.88, "LoRa MESH", fontsize=8, color="#7f6000", weight="bold")
    mesh = box(ax, 0.24, 0.62, 0.15, 0.14, "LoRa mesh\n(relay nodes,\nseveral km per hop)", "mesh")
    gw = box(ax, 0.24, 0.38, 0.15, 0.14, "Village gateway\nalert engine copy\nGSM modem (SMS)\nsolar + battery", "mesh", 6.8)
    ls = box(ax, 0.24, 0.16, 0.15, 0.12, "Mosque / temple\nloudspeakers", "out")
    sms = box(ax, 0.02, 0.10, 0.16, 0.12, "SMS in Nepali, Urdu,\nPashto, English", "out")
    # cloud
    ax.text(0.47, 0.88, "CLOUD (when reachable)", fontsize=8, color="#1f4e79", weight="bold")
    ing = box(ax, 0.47, 0.70, 0.17, 0.12, "Ingestion\nGloFAS discharge, ERA5\nrain / snow / soil, node data", "cloud", 6.8)
    feat = box(ax, 0.47, 0.50, 0.17, 0.12, "Leakage-safe features\n(Q to t-1, rain to t)\ntraining-only thresholds", "cloud", 6.8)
    mdl = box(ax, 0.68, 0.50, 0.17, 0.12, "LightGBM forecasts t+1..t+3\nexceedance probability\nconformal 80% bands", "cloud", 6.8)
    eng = box(ax, 0.68, 0.30, 0.17, 0.12, "Alert engine\nNORMAL > WATCH >\nWARNING > EVACUATE\nhysteresis", "cloud", 6.8)
    api = box(ax, 0.68, 0.70, 0.17, 0.12, "FastAPI + static demo\n/forecast /alerts /validation", "cloud", 6.8)
    src = box(ax, 0.88, 0.70, 0.11, 0.12, "Open-Meteo\nGloFAS v4\nERA5", "data")
    auth = box(ax, 0.88, 0.30, 0.11, 0.12, "DHM / NDMA /\nlocal authorities", "data")
    # arrows: data flow
    arrow(ax, n1, mesh, "stage + p")
    arrow(ax, n2, mesh, "stage + p")
    arrow(ax, mesh, gw)
    arrow(ax, gw, ing, "uplink (cell / sat)", rad=-0.15)
    arrow(ax, src, ing, "", rad=0.55)
    arrow(ax, ing, feat)
    arrow(ax, feat, mdl)
    arrow(ax, mdl, eng)
    arrow(ax, mdl, api)
    arrow(ax, eng, gw, "level + messages", rad=0.1)
    arrow(ax, eng, auth, "bulletins")
    arrow(ax, gw, ls, "mode A / B")
    arrow(ax, gw, sms, "GSM")
    arrow(ax, gw, sir, "mesh command")
    # degraded paths
    arrow(ax, n2, sir, "mode C: own decision", color="#c00000", ls="--")
    arrow(ax, n1, n2, "silence = signal", color="#c00000", ls="--", rad=0.3)
    ax.text(0.47, 0.13, "Degraded modes\n"
            "A  cloud + mesh up: all evidence, all channels\n"
            "B  cloud down: edge models on the mesh decide; gateway sends SMS by GSM\n"
            "C  mesh down: each node decides on its own reading and sounds its own siren\n"
            "Red dashed = paths that keep working when the network fails", fontsize=7.5, va="bottom",
            bbox=dict(fc="#fafafa", ec="#c00000", lw=0.8, boxstyle="round,pad=0.4"))
    fig.savefig(path_png, dpi=170, bbox_inches="tight")
    fig.savefig(path_svg, bbox_inches="tight")
    plt.close(fig)


def degraded_states(path_png):
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.text(0.01, 0.95, "Alert levels and degraded modes", fontsize=11, weight="bold")
    lv = {}
    for i, (name, col) in enumerate([("NORMAL", "#e2efda"), ("WATCH", "#fff2cc"), ("WARNING", "#fce4d6"), ("EVACUATE", "#ff9999")]):
        lv[name] = box(ax, 0.03 + i * 0.24, 0.62, 0.17, 0.14, name, "data", 9)
        ax.patches[-1].set_facecolor(col)
    for a, b in [("NORMAL", "WATCH"), ("WATCH", "WARNING"), ("WARNING", "EVACUATE")]:
        arrow(ax, lv[a], lv[b], "escalate at once", rad=-0.35, color="#c00000")
        arrow(ax, lv[b], lv[a], "one level down after\nhold time (hysteresis)", rad=-0.35, color="#1f4e79")
    arrow(ax, lv["NORMAL"], lv["EVACUATE"], "edge surge p >= 0.85 skips levels", rad=0.45, color="#c00000")
    ma = box(ax, 0.05, 0.10, 0.25, 0.18, "Mode A: cloud + mesh\ncloud p and edge p\nsiren, loudspeaker, SMS", "cloud", 7.5)
    mb = box(ax, 0.38, 0.10, 0.25, 0.18, "Mode B: cloud down\nedge p on mesh only\nsiren, loudspeaker, SMS (GSM)", "mesh", 7.5)
    mc = box(ax, 0.71, 0.10, 0.25, 0.18, "Mode C: mesh down\nown node p only\nown siren only", "edge", 7.5)
    arrow(ax, ma, mb, "cloud unreachable")
    arrow(ax, mb, mc, "no gateway ACK x3")
    arrow(ax, mc, ma, "links restored", rad=0.35, color="#7f7f7f")
    ax.text(0.03, 0.42, "Cloud alone can raise at most WARNING (a 1 to 3 day forecast is not an evacuation order). "
            "A node going silent while upstream water rises escalates to WARNING, or EVACUATE if the forecast is already high.",
            fontsize=7.5, wrap=True)
    fig.savefig(path_png, dpi=170, bbox_inches="tight")
    plt.close(fig)


MERMAID_ARCH = """flowchart LR
  subgraph EDGE[Edge, works offline]
    U[Upstream node<br/>ESP32 + int8 model] ; V[Village node<br/>ESP32 + int8 model] ; S[Sirens]
  end
  subgraph MESH[LoRa mesh]
    M[Relay nodes] ; G[Gateway<br/>alert engine copy + GSM]
  end
  subgraph CLOUD[Cloud]
    I[Ingestion<br/>GloFAS, ERA5, node data] --> F[Leakage-safe features] --> L[LightGBM + conformal] --> E[Alert engine] ; L --> A[FastAPI + demo]
  end
  U --> M ; V --> M ; M --> G ; G -->|uplink| I ; E -->|level + messages| G
  G --> LS[Loudspeakers] ; G --> SMS[SMS ne/ur/ps/en] ; G --> S
  V -. mode C .-> S ; U -. silence is a signal .-> V
"""

MERMAID_STATES = """stateDiagram-v2
  [*] --> NORMAL
  NORMAL --> WATCH: p >= watch
  WATCH --> WARNING: p >= warning
  WARNING --> EVACUATE: edge p >= 0.85 or silence + high forecast
  NORMAL --> EVACUATE: edge p >= 0.85
  EVACUATE --> WARNING: below for 12 ticks
  WARNING --> WATCH: below for 6 ticks
  WATCH --> NORMAL: below for 6 ticks
  state Modes {
    A_cloud_and_mesh --> B_mesh_only: cloud unreachable
    B_mesh_only --> C_local_only: no gateway ACK x3
    C_local_only --> A_cloud_and_mesh: links restored
  }
"""


def main():
    C.FIGURES.mkdir(exist_ok=True)
    architecture(C.FIGURES / "architecture.png", C.FIGURES / "architecture.svg")
    degraded_states(C.FIGURES / "degraded_modes.png")
    (C.REPORT / "architecture.mmd").write_text(MERMAID_ARCH)
    (C.REPORT / "degraded_modes.mmd").write_text(MERMAID_STATES)


if __name__ == "__main__":
    main()
