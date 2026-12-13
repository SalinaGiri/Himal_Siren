"""Plain-language story video (one version, with an 8 s news-footage slot after scene 2).

Every number on screen comes from results/*.json. Animations are computed in JavaScript from the
time t, so frame capture is deterministic. The news clip (report/assets/news_clip.mov) is composited
into the slot with ffmpeg after the slides are recorded; its original audio is never used.

Run: python -m himal_siren.report.video_story   (writes report/video.mp4, report/video_frames.png,
report/voiceover_script.md, report/video/video_story.html)
"""
from __future__ import annotations

import json
import subprocess

from himal_siren import config as C
from himal_siren.alerts.messages import NE_ENGLISH, TEMPLATES
from himal_siren.report.video import FPS, H, PORT, W, context, serve_root

SLOT = (28.0, 36.0)
SCENES = [  # id, start, end
    ("title", 0, 8), ("rasuwa", 8, 28), ("slot", 28, 36), ("sat", 36, 53), ("gap", 53, 73),
    ("how", 73, 103), ("silent", 103, 118), ("levels", 118, 133), ("tested", 133, 148), ("next", 148, 163),
]
TOTAL = SCENES[-1][2]
GITHUB = "github.com/SalinaGiri/Himal_Siren"
DEMO = "salinagiri.github.io/Himal_Siren"
CLIP = C.REPORT / "assets" / "news_clip.mov"
CLIP_CREDIT = "Footage: social media via CNN, 26 August 2026"

# Simplified outline of Nepal (lon, lat), for illustration only.
NEPAL = [(80.06, 28.84), (80.55, 29.45), (81.10, 30.20), (81.55, 30.40), (82.10, 30.10), (83.00, 29.50),
         (83.60, 29.20), (84.20, 28.90), (84.80, 28.60), (85.20, 28.65), (85.90, 28.30), (86.40, 28.00),
         (87.20, 27.85), (88.05, 27.95), (88.20, 27.30), (88.10, 26.70), (87.30, 26.40), (86.40, 26.60),
         (85.60, 26.80), (85.00, 27.05), (84.30, 27.40), (83.40, 27.35), (82.70, 27.50), (81.90, 27.85),
         (81.20, 28.40), (80.50, 28.65)]
RASUWA = (85.35, 28.20)


def numbers() -> dict:
    x = context()
    R, mo, gap = x["R"], x["mo"], x["gap"]
    swat = next(g for g in gap if g["event"] == "swat_2022")
    pod = mo["pod"]
    assert abs(pod - 2 / 3) < 0.02, "scene 9 says '2 in 3': re-word if the test POD changes"
    feas = R["feas"]
    chip = next(i["usd"] for i in feas["items"]["river_node"] if "ESP32" in i["item"])
    return {
        "deaths": f"{x['ras']['deaths']:,}", "missing": f"{x['ras']['missing']:,}",
        "swat_model": round(swat["glofas_peak_q_m3s"]), "swat_real": round(swat["reported_q_m3s"]),
        "swat_factor": round(swat["underestimation_factor"]),
        "ras_ratio": x["rb"]["ratio_to_prior_month_median"] if "ratio_to_prior_month_median" in x["rb"] else None,
        "hits": mo["hits"], "events": mo["events"],
        "kb": f"{x['e']['model']['tflite_int8_bytes'] / 1024:.1f}", "chip_usd": chip, "node_usd": feas["node_usd"],
        "pilot": feas["pilot"],
        "ne": TEMPLATES["ne"]["EVACUATE"], "en": NE_ENGLISH["EVACUATE"],
    }


CSS = """
@font-face { font-family: 'NotoDeva'; src: url('/report/fonts/NotoSansDevanagari-Regular.ttf'); }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { width: 1920px; height: 1080px; overflow: hidden; background: #0b1726; color: #f4f6fa;
       font-family: 'Helvetica Neue', Helvetica, Arial, 'NotoDeva', sans-serif; }
.scene { position: absolute; inset: 0; opacity: 0; overflow: hidden; }
.bg { position: absolute; inset: -40px; background: radial-gradient(ellipse at 40% 35%, #1d3a5c 0%, #0b1726 70%); }
.inner { position: absolute; inset: 0; }
.a { opacity: 0; }
h1 { font-size: 120px; font-weight: 800; letter-spacing: -2px; }
h2 { font-size: 72px; font-weight: 700; }
.big { font-size: 64px; font-weight: 700; line-height: 1.25; }
.mid { font-size: 46px; line-height: 1.35; }
.small { font-size: 28px; color: #9fb3c8; }
.kicker { font-size: 34px; letter-spacing: 4px; text-transform: uppercase; color: #8ab4f8; }
.center { position: absolute; left: 160px; right: 160px; top: 50%; transform: translateY(-50%); }
.accent { color: #ffcc66; }
.chip { display: inline-block; width: 340px; padding: 34px 0; margin-right: 26px; text-align: center;
        border-radius: 22px; font-size: 44px; font-weight: 800; }
.card { background: rgba(255,255,255,0.08); border-left: 8px solid #c62828; border-radius: 14px; padding: 26px 34px; }
.ne { font-family: 'NotoDeva', sans-serif; font-size: 44px; line-height: 1.6; }
.num { font-size: 110px; font-weight: 800; color: #ffcc66; }
"""

JS = r"""
const SC = %SCENES%;
const cl = (x) => Math.max(0, Math.min(1, x));
const ease = (x) => { x = cl(x); return x * x * (3 - 2 * x); };
function show(id, t0, dur) {  // fade + rise; t0 relative to scene start
  return (t) => { const el = document.getElementById(id); const p = ease((t - t0) / (dur || 0.8));
    el.style.opacity = p; el.style.transform = `translateY(${(1 - p) * 30}px)`; };
}
const H = {};  // per-scene animation functions (local time u)
function renderAt(t) {
  for (const [id, s, e] of SC) {
    const el = document.getElementById(id);
    const fade = Math.min(ease((t - s) / 0.6), ease((e - t) / 0.6));
    el.style.opacity = (t >= s - 0.01 && t <= e + 0.01) ? fade : 0;
    if (t < s - 1 || t > e + 1) continue;
    const u = t - s;
    el.querySelector('.bg').style.transform = `scale(${1 + 0.05 * u / (e - s)})`;
    el.querySelectorAll('[data-t]').forEach(a => { const p = ease((u - parseFloat(a.dataset.t)) / 0.9);
      a.style.opacity = p; a.style.transform = `translateY(${(1 - p) * 34}px)`; });
    if (H[id]) H[id](u, e - s);
  }
}
const lerp = (a, b, p) => a + (b - a) * p;
H.rasuwa = (u) => {
  const p = ease((u - 1.5) / 5);
  const g = document.getElementById('nepalg');
  g.setAttribute('transform', `translate(${lerp(0, %RX%, p)},${lerp(0, %RY%, p)}) scale(${lerp(1, 2.0, p)})`);
  document.getElementById('map').style.opacity = lerp(1, 0.25, ease((u - 6) / 1.5));
  const pin = document.getElementById('pin'); const q = (u * 1.4) % 1;
  pin.setAttribute('r', 6 + 10 * q); pin.style.opacity = 1 - q;
};
H.sat = (u, d) => {
  const p = ease((u - 3) / 8);   // wipe from left to right
  document.getElementById('after').style.clipPath = `inset(0 ${100 - p * 100}% 0 0)`;
  document.getElementById('wipe').style.left = `${p * 100}%`;
  document.getElementById('wipe').style.opacity = (p > 0.001 && p < 0.999) ? 1 : 0;
  document.getElementById('satbox').style.transform = `scale(${1 + 0.06 * u / d})`;
};
H.gap = (u) => {
  const p1 = ease((u - 1.5) / 2), p2 = ease((u - 3.5) / 3);
  document.getElementById('bar1').style.width = (%B1% * p1) + 'px';
  document.getElementById('bar2').style.width = (%B2% * p2) + 'px';
  document.getElementById('n1').textContent = Math.round(%V1% * p1).toLocaleString('en-US');
  document.getElementById('n2').textContent = Math.round(%V2% * p2).toLocaleString('en-US');
};
function river(u, prefix, rise) {
  const w = 18 + 26 * rise;
  document.getElementById(prefix + 'river').setAttribute('stroke-width', w);
  document.getElementById(prefix + 'river').setAttribute('stroke-dashoffset', -u * 60);
}
function hop(dotId, pts, p) {  // move a dot along a polyline, p in 0..1
  const dot = document.getElementById(dotId);
  if (p <= 0 || p >= 1) { dot.style.opacity = 0; return; }
  const n = pts.length - 1, k = Math.min(n - 1, Math.floor(p * n)), f = p * n - k;
  dot.setAttribute('cx', lerp(pts[k][0], pts[k + 1][0], f)); dot.setAttribute('cy', lerp(pts[k][1], pts[k + 1][1], f) - 40 * Math.sin(Math.PI * f));
  dot.style.opacity = 1;
}
const NODES = [[430, 360], [800, 520], [1180, 640]], VILLAGE = [1560, 720];
H.how = (u) => {
  river(u, 'h', ease((u - 9) / 5));
  for (let i = 0; i < 3; i++) document.getElementById('hn' + i).style.opacity = ease((u - 3 - i * 1.2) / 0.8);
  hop('hdot', [...NODES, VILLAGE], (u - 15) / 6);
  const on = ease((u - 21) / 0.8);
  ['hsiren', 'hspeak', 'hphone'].forEach((id, i) => {
    const el = document.getElementById(id); const pulse = on * (0.75 + 0.25 * Math.sin(u * 8 + i));
    el.style.opacity = 0.25 + 0.75 * pulse; el.style.transform = `scale(${1 + 0.12 * on * Math.sin(u * 8 + i) ** 2})`; });
};
H.silent = (u) => {
  river(u, 's', 0.4 + 0.6 * ease((u - 1) / 4));
  hop('sdot', [NODES[0], NODES[1], NODES[2], VILLAGE], (u - 2) / 4);
  const n = document.getElementById('sn0'); const g = ease((u - 4.5) / 2);
  n.style.opacity = 1 - g; n.setAttribute('transform', `translate(0, ${60 * g})`);
  document.getElementById('sx').style.opacity = ease((u - 6.5) / 0.6);
  const on = ease((u - 9) / 0.8);
  document.getElementById('salarm').style.opacity = 0.25 + 0.75 * on * (0.75 + 0.25 * Math.sin(u * 8));
};
H.levels = (u) => {
  document.querySelectorAll('.chip').forEach((c, i) => { const p = ease((u - 0.6 - i * 1.0) / 0.7);
    c.style.opacity = p; c.style.transform = `scale(${0.85 + 0.15 * p})`; });
};
H.tested = (u) => {
  [['t1', 1, %HITS%], ['t2', 4.5, %KB%], ['t3', 8, %NODE%]].forEach(([id, t0, v]) => {
    const p = ease((u - t0) / 1.5), el = document.getElementById(id);
    el.textContent = (id === 't2') ? (v * p).toFixed(1) : Math.round(v * p); });
};
"""


def landscape(prefix: str, extra: str = "") -> str:
    nodes = "".join(
        f'<g id="{prefix}n{i}"><rect x="{x - 18}" y="{y - 70}" width="36" height="56" rx="6" fill="#e8eef5"/>'
        f'<rect x="{x - 34}" y="{y - 96}" width="68" height="20" rx="3" fill="#ffcc66"/>'
        f'<line x1="{x}" y1="{y - 14}" x2="{x}" y2="{y + 10}" stroke="#e8eef5" stroke-width="5"/></g>'
        for i, (x, y) in enumerate([(430, 360), (800, 520), (1180, 640)]))
    return f"""<svg width="1920" height="1080" viewBox="0 0 1920 1080"><g transform="translate(0,300)">
      <polygon points="0,700 180,260 330,420 520,120 760,480 900,330 1050,560 1920,760 1920,1080 0,1080" fill="#1c3550"/>
      <polygon points="470,190 520,120 575,200 545,185 520,205 495,185" fill="#e8eef5"/>
      <path id="{prefix}river" d="M330,300 C430,360 600,430 800,520 S1080,620 1180,640 S1500,720 1900,760"
            fill="none" stroke="#3d8bd9" stroke-width="18" stroke-linecap="round" stroke-dasharray="40 14"/>
      {nodes}
      <g transform="translate(1560,720)"><rect x="-70" y="-60" width="60" height="50" fill="#c9a26b"/>
        <polygon points="-78,-60 -40,-92 -2,-60" fill="#8d5a3b"/><rect x="10" y="-50" width="50" height="40" fill="#c9a26b"/>
        <polygon points="4,-50 35,-76 66,-50" fill="#8d5a3b"/></g>
      {extra}
    </g></svg>"""


def build_html() -> dict:
    N = numbers()
    # map projection for the Nepal outline
    x0, x1, y0, y1 = 79.8, 88.4, 26.2, 30.6
    sx = 1500 / (x1 - x0)
    proj = lambda lon, lat: (210 + (lon - x0) * sx, 140 + (y1 - lat) * sx)  # noqa: E731
    pts = " ".join(f"{a:.0f},{b:.0f}" for a, b in (proj(*p) for p in NEPAL))
    rx, ry = proj(*RASUWA)
    k = 2.0
    tx, ty = 960 - rx * k, 540 - ry * k
    b2 = 1450
    b1 = b2 * N["swat_model"] / N["swat_real"]
    p = N["pilot"]
    scenes = {
        "title": f"""<div class="center"><div class="kicker a" data-t="0.3">A flood warning idea for mountain villages</div>
            <h1 class="a" data-t="1">Himal Siren</h1>
            <div class="mid a" data-t="2.2">Warnings that reach mountain villages,<br>even when the internet does not.</div></div>""",
        "rasuwa": f"""<svg id="map" width="1920" height="1080" style="position:absolute;inset:0"><g id="nepalg">
              <polygon points="{pts}" fill="#3a6797" stroke="#bcd4f6" stroke-width="3"/>
              <circle id="pin" cx="{rx:.0f}" cy="{ry:.0f}" r="8" fill="none" stroke="#ff6b6b" stroke-width="3"/>
              <circle cx="{rx:.0f}" cy="{ry:.0f}" r="5" fill="#ff6b6b"/></g>
              <text x="160" y="1000" fill="#9fb3c8" font-size="26">Nepal (simplified outline)</text></svg>
            <div class="center" style="left:200px">
            <div class="kicker a" data-t="0.5">26 August 2026 · Rasuwa, Nepal</div><br>
            <div class="big a" data-t="7">A flash flood came down the Bhote Koshi river.</div><br>
            <div class="big a" data-t="10.5"><span class="accent">{N['deaths']}</span> people died.
              <span class="accent">{N['missing']}</span> are still missing.</div>
            <div class="small a" data-t="11.5">As of 22 September 2026 (UNICEF)</div><br>
            <div class="mid a" data-t="14.5">Near the border, "everything happened in just seven minutes."</div>
            <div class="small a" data-t="15.5">Mongabay, 3 September 2026</div></div>""",
        "slot": """<div class="center" style="text-align:center"><div class="kicker">News footage</div></div>""",
        "sat": f"""<div id="satbox" style="position:absolute;left:0;right:0;top:40px;height:880px">
              <div style="position:absolute;left:50%;top:0;height:880px;width:{1020*880/1428:.0f}px;margin-left:-{1020*880/1428/2:.0f}px">
              <img src="/figures/rasuwa_before.png" style="position:absolute;inset:0;width:100%;height:100%">
              <img id="after" src="/figures/rasuwa_after.png" style="position:absolute;inset:0;width:100%;height:100%;clip-path:inset(0 100% 0 0)">
              <div id="wipe" style="position:absolute;top:0;bottom:0;width:4px;background:#ffcc66;left:0"></div></div></div>
            <div class="mid a" data-t="0.4" style="position:absolute;left:120px;top:380px;width:420px">Before<br><span class="small">November 2025</span></div>
            <div class="mid a" data-t="3" style="position:absolute;right:100px;top:380px;width:440px;text-align:right">After the flood<br><span class="small">November 2026</span></div>
            <div class="mid a" data-t="11" style="position:absolute;right:100px;top:560px;width:440px;text-align:right">The river bed is now much wider.</div>
            <div class="small" style="position:absolute;left:0;right:0;bottom:50px;text-align:center">Contains modified Copernicus Sentinel data 2025/2026</div>""",
        "gap": f"""<div style="position:absolute;left:160px;top:120px;right:160px">
            <h2 class="a" data-t="0.2">The global flood model didn't see it.</h2><br>
            <div class="small a" data-t="0.8">Swat river, Pakistan, August 2022 (cubic metres of water per second)</div><br>
            <div class="mid a" data-t="1.2">What the model saw</div>
            <div style="display:flex;align-items:center;gap:24px;height:90px"><div id="bar1" style="height:70px;background:#8ab4f8;border-radius:8px"></div><div class="mid" id="n1">0</div></div>
            <div class="mid a" data-t="3.2">What really happened</div>
            <div style="display:flex;align-items:center;gap:24px;height:90px"><div id="bar2" style="height:70px;background:#ff6b6b;border-radius:8px"></div><div class="mid" id="n2">0</div></div><br>
            <div class="big a accent" data-t="8">{N['swat_factor']} times too small.</div><br>
            <div class="big a" data-t="13">Rasuwa 2026: no signal at all.</div></div>""",
        "how": landscape("h", extra=f"""
              <circle id="hdot" r="16" fill="#ffcc66" opacity="0"/>
              <g id="hsiren" style="transform-origin:1480px 560px;opacity:0.25"><text x="1440" y="590" font-size="80">🚨</text></g>
              <g id="hspeak" style="transform-origin:1620px 560px;opacity:0.25"><text x="1580" y="590" font-size="80">📢</text></g>
              <g id="hphone" style="transform-origin:1740px 560px;opacity:0.25"><text x="1700" y="590" font-size="80">📱</text></g>
              <text x="470" y="250" font-size="60" class="a" data-t="3">☀️</text>
              """) + """
            <div style="position:absolute;left:120px;top:60px"><h2 class="a" data-t="0.2">How Himal Siren works</h2></div>
            <div class="mid a" data-t="3.5" style="position:absolute;left:120px;top:160px;width:1700px">1. Small solar sensors watch the river upstream.</div>
            <div class="mid a" data-t="9" style="position:absolute;left:120px;top:225px;width:1700px">2. The water starts to rise.</div>
            <div class="mid a" data-t="15" style="position:absolute;left:120px;top:290px;width:1700px">3. The warning hops by radio, sensor to sensor.</div>
            <div class="mid a" data-t="21" style="position:absolute;left:120px;top:355px;width:1700px">4. The village siren, loudspeaker and phones go off.</div>
            <div class="big a accent" data-t="25" style="position:absolute;right:120px;top:440px">Works even when the internet is down.</div>
            <div class="small" style="position:absolute;right:60px;bottom:30px">Illustration</div>""",
        "silent": landscape("s", extra="""
              <circle id="sdot" r="16" fill="#ffcc66" opacity="0"/>
              <text id="sx" x="400" y="330" font-size="90" fill="#ff6b6b" opacity="0">✕</text>
              <g id="salarm" style="opacity:0.25"><text x="1500" y="590" font-size="90">🚨</text></g>""") + """
            <div style="position:absolute;left:120px;top:70px;width:1500px"><h2 class="a" data-t="0.2">When a sensor goes silent,<br>that's a warning too.</h2></div>
            <div class="mid a" data-t="2" style="position:absolute;left:120px;top:290px;width:1000px">It sends one last message...</div>
            <div class="mid a" data-t="5.5" style="position:absolute;left:120px;top:360px;width:1000px">...then the flood takes it.</div>
            <div class="big a accent" data-t="9.5" style="position:absolute;right:120px;top:440px">The village is still warned.</div>
            <div class="small" style="position:absolute;right:60px;bottom:30px">Illustration</div>""",
        "levels": f"""<div style="position:absolute;left:140px;top:90px;right:140px">
            <h2 class="a" data-t="0.1">Four simple alert levels</h2><br><br>
            <div><span class="chip" style="background:#2e7d32;opacity:0">Normal</span><span class="chip" style="background:#f9a825;color:#1a1a1a;opacity:0">Watch</span><span class="chip" style="background:#ef6c00;opacity:0">Warning</span><span class="chip" style="background:#c62828;opacity:0">Evacuate</span></div><br><br>
            <div class="card a" data-t="5.5"><div class="ne">{N['ne']}</div></div><br>
            <div class="card a" data-t="8" style="border-left-color:#8ab4f8"><div class="mid">{N['en']}</div></div>
            <div class="small a" data-t="8.5" style="margin-top:18px">Nepali message written by a native speaker on our team. Also in Urdu, Pashto and English.</div></div>""",
        "tested": f"""<div style="position:absolute;left:140px;top:90px;right:140px">
            <h2 class="a" data-t="0.1">What we tested</h2><br>
            <div class="a" data-t="0.8" style="display:flex;align-items:baseline;gap:40px"><span class="num"><span id="t1">0</span> in {N['events']}</span>
              <span class="mid">floods caught, in years<br>it had never seen (about 2 in 3)</span></div>
            <div class="a" data-t="4.3" style="display:flex;align-items:baseline;gap:40px"><span class="num"><span id="t2">0</span> KB</span>
              <span class="mid">the warning brain, small enough<br>for a ${N['chip_usd']} chip</span></div>
            <div class="a" data-t="7.8" style="display:flex;align-items:baseline;gap:40px"><span class="num">$<span id="t3">0</span></span>
              <span class="mid">per sensor (estimated)</span></div><br>
            <div class="small a" data-t="11.5" style="font-size:34px">We also publish the floods it missed.</div></div>""",
        "next": f"""<div class="center">
            <div class="kicker a" data-t="0.2">Next step</div><br>
            <div class="big a" data-t="0.8">{'One valley' if p['valleys'] == 1 else str(p['valleys']) + ' valleys'} · {p['river_nodes']} sensors · {'one monsoon' if p['monsoons'] == 1 else str(p['monsoons']) + ' monsoons'}</div>
            <div class="mid a" data-t="2">built with the local communities.</div><br><br>
            <div class="mid a" data-t="5" style="font-style:italic">"If only someone could have told them.<br>So I decided to be the one who could."</div><br><br>
            <div class="mid a" data-t="9.5">Salina Giri · Zakaria Shahruri</div>
            <div class="small a" data-t="10.5" style="font-size:32px">{GITHUB} &nbsp;·&nbsp; {DEMO}</div></div>""",
    }
    body = "".join(f'<div class="scene" id="{sid}"><div class="bg"></div><div class="inner">{scenes[sid]}</div></div>'
                   for sid, _, _ in SCENES)
    js = (JS.replace("%SCENES%", json.dumps(SCENES)).replace("%RX%", f"{tx:.1f}").replace("%RY%", f"{ty:.1f}")
          .replace("%B1%", f"{b1:.1f}").replace("%B2%", f"{b2:.1f}").replace("%V1%", str(N["swat_model"]))
          .replace("%V2%", str(N["swat_real"])).replace("%HITS%", str(N["hits"])).replace("%KB%", N["kb"])
          .replace("%NODE%", str(N["node_usd"])))
    html = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body}"
            f"<script>{js}renderAt(0);</script></body></html>")
    out = C.REPORT / "video" / "video_story.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return N


def voiceover(N: dict) -> str:
    def mmss(x):
        return f"{int(x // 60)}:{int(x % 60):02d}"

    p = N["pilot"]
    lines = {
        "title": "This is Himal Siren. Flood warnings for mountain villages, that keep working even when the internet does not.",
        "rasuwa": (f"On the twenty-sixth of August 2026, a flash flood came down the Bhote Koshi river in Rasuwa, Nepal. "
                   f"As of the twenty-second of September, {N['deaths']} people had died, and {N['missing']} were still missing. "
                   "Near the border, one witness said, everything happened in just seven minutes."),
        "slot": "(No narration. News footage plays.)",
        "sat": ("These satellite pictures were taken a year apart, in the same season. "
                "Before the flood, a narrow river. After it, the river bed is much wider, along the whole valley."),
        "gap": (f"Could a global flood model have seen this coming? In Pakistan in 2022, the model showed {N['swat_model']}. "
                f"The real flood was {N['swat_real']:,}. That is {N['swat_factor']} times too small. "
                "And for Rasuwa in 2026, the model showed no signal at all."),
        "how": ("So we put the warning next to the river. Small solar sensors sit upstream and watch the water. "
                "When it starts to rise fast, the warning hops by radio, from sensor to sensor, down the valley. "
                "Then the village siren sounds, the loudspeaker speaks, and phones get a message. "
                "No internet needed. No cloud needed."),
        "silent": ("Sometimes the flood destroys a sensor. It sends one last message, then goes quiet. "
                   "We treat that silence as a warning too, so the village is still warned."),
        "levels": ("There are four simple levels: normal, watch, warning and evacuate. "
                   "Each message is in the local language. This Nepali message was written by a native speaker on our team."),
        "tested": (f"We tested the forecast on years it had never seen. It caught {N['hits']} of {N['events']} floods, about two in three. "
                   f"The warning brain is only {N['kb']} kilobytes, small enough for a {N['chip_usd']} dollar chip. "
                   f"One sensor costs about {N['node_usd']} dollars. We also publish the floods it missed."),
        "next": (f"Next: {'one valley' if p['valleys'] == 1 else p['valleys']}, {p['river_nodes']} sensors, "
                 f"{'one monsoon' if p['monsoons'] == 1 else p['monsoons']}, built with the people who live there. "
                 "If only someone could have told them. So I decided to be the one who could."),
    }
    titles = {"title": "Title", "rasuwa": "26 August 2026, Rasuwa", "slot": "News footage (8 s)", "sat": "Satellite before and after",
              "gap": "The global flood model didn't see it", "how": "How Himal Siren works", "silent": "When a sensor goes silent",
              "levels": "Four alert levels", "tested": "What we tested", "next": "Next step and close"}
    out = ["# Voice-over script (plain English, read slowly)", "",
           "Generated by src/himal_siren/report/video_story.py; numbers come from results/*.json.",
           "Record in one take. Stay silent during the news footage (8 seconds).", ""]
    words = 0
    for sid, a, b in SCENES:
        out += [f"## {mmss(a)} to {mmss(b)}  {titles[sid]}", "", lines[sid], ""]
        if sid != "slot":
            words += len(lines[sid].split())
    out.insert(3, f"Total: {words} words over {mmss(TOTAL)} (about {words / ((TOTAL - (SLOT[1] - SLOT[0])) / 60):.0f} words per minute).")
    (C.REPORT / "voiceover_script.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    # scene table in the format scripts/script_to_srt.py reads (used by scripts/add_voiceover.sh)
    rows = [f"# Video script ({mmss(TOTAL)}, 1920x1080, 30 fps, one version with an 8 s news-footage slot)", "",
            "| # | Start | End | Start | End | Scene | Narration |", "|---|---|---|---|---|---|---|"]
    for i, (sid, a, b) in enumerate(SCENES, 1):
        rows.append(f"| {i} | {mmss(a)} | {mmss(b)} | {mmss(a)} | {mmss(b)} | {titles[sid]} | {lines[sid]} |")
    (C.REPORT / "video_script.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return "\n".join(out)


def record(raw_path) -> None:
    import imageio_ffmpeg
    from playwright.sync_api import sync_playwright

    nframes = int(round(TOTAL * FPS))
    srv = serve_root()
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg",
                             "-i", "-", "-vf", "scale=out_range=tv,format=yuv420p", "-c:v", "libx264", "-crf", "18",
                             "-preset", "veryfast", "-r", str(FPS), str(raw_path)], stdin=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.goto(f"http://127.0.0.1:{PORT}/report/video/video_story.html")
            pg.wait_for_load_state("networkidle")
            pg.wait_for_timeout(1500)
            for i in range(nframes):
                pg.evaluate(f"renderAt({i / FPS})")
                proc.stdin.write(pg.screenshot(type="jpeg", quality=90))
                if i % (FPS * 15) == 0:
                    print(f"frame {i}/{nframes}", flush=True)
            b.close()
    finally:
        proc.stdin.close()
        proc.wait()
        srv.shutdown()
        srv.server_close()


def composite(raw_path, out_path) -> None:
    """Put the news clip into the slot: muted, cropped, centred on a blurred copy, faded, credited."""
    import imageio_ffmpeg

    ff = imageio_ffmpeg.get_ffmpeg_exe()
    s0, s1 = SLOT
    d = s1 - s0
    font = "/System/Library/Fonts/Helvetica.ttc"
    credit = CLIP_CREDIT.replace(":", r"\:")
    fc = (f"[1:v]trim=0:{d - 0.3},setpts=PTS-STARTPTS,fps={FPS},crop=iw:ih*0.955:0:0,tpad=stop_mode=clone:stop_duration=0.4,"
          f"trim=0:{d},setpts=PTS-STARTPTS,split[a][b];"
          f"[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=40:4,eq=brightness=-0.28[bg];"
          f"[b]scale=-2:1000[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p,"
          f"drawtext=fontfile={font}:text='{credit}':x=40:y=h-70:fontsize=30:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=12,"
          f"fade=t=in:st=0:d=0.5,fade=t=out:st={d - 0.6}:d=0.6,setpts=PTS+{s0}/TB[c];"
          f"[0:v][c]overlay=enable='between(t,{s0},{s1})':eof_action=pass,format=yuv420p[v]")
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(raw_path), "-i", str(CLIP), "-filter_complex", fc,
                    "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(out_path)], check=True)


def contact_sheet(video, out_png) -> None:
    import imageio_ffmpeg

    ff = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(video), "-vf",
                    "select='not(mod(n\\,300))',setpts=N/TB,scale=480:-1,drawtext=fontfile=/System/Library/Fonts/Helvetica.ttc:text='%{eif\\:n*10\\:d} s':"
                    "x=8:y=8:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.6,tile=4x5:padding=6",
                    "-frames:v", "1", str(out_png)], check=True)


if __name__ == "__main__":
    import sys

    voiceover(build_html())
    if "--html-only" in sys.argv:
        sys.exit(0)
    raw = C.REPORT / "video_story_raw.mp4"
    if "--composite-only" not in sys.argv:
        record(raw)
    composite(raw, C.REPORT / "video.mp4")
    contact_sheet(C.REPORT / "video.mp4", C.REPORT / "video_frames.png")
    print("written: report/video.mp4, report/video_frames.png", flush=True)
