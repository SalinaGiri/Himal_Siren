"""`make video`: render report/video.mp4 (1920x1080, 30 fps, no audio) and its scripts.

One scene list drives everything:
- report/video/video_slides.html (generated; scenes as absolutely positioned layers, CSS animations),
- report/video_script.md (scene table with times, on-screen content and narration),
- report/voiceover_script.md (timestamps + narration to read aloud),
- report/video.mp4 (frames captured with Playwright and piped to ffmpeg).
Numbers in slides and narration are filled from results/*.json (same `n` filter as the report).
Frames are rendered deterministically: for every frame we set the time of every CSS animation
(Web Animations API) and the demo sliders, so capture speed does not affect smoothness.
Demo scenes embed the real static demo (demo/index.html) in an iframe served over localhost.
"""

from __future__ import annotations

import functools
import http.server
import subprocess
import threading

from jinja2 import Environment

from himal_siren import config as C
from himal_siren.report.render import load_results, n

FPS = 30
W, H = 1920, 1080
FADE = 0.6  # seconds of cross-fade between scenes
VIDEO_DIR = C.REPORT / "video"
PORT = 8767

# Each scene: id, seconds, title (for scripts), html (Jinja), narration (Jinja), demo (optional driver)
SCENES = [
    {"id": "title", "dur": 8, "title": "Title",
     "html": """<div class="center"><div class="kicker anim fadeup">Global AI & Robotics Hackathon 2026</div>
       <h1 class="anim fadeup d1">Himal Siren</h1>
       <p class="lead anim fadeup d2">Offline-first flash flood and glacial lake outburst warnings for the mountain villages that national systems don't reach.</p></div>""",
     "narration": "Himal Siren: offline-first warnings for floods that arrive in minutes, for the mountain villages that national systems don't reach."},
    {"id": "news_slot", "dur": 5, "title": "[SLOT] News footage (5 s, optional)", "slot": True,
     "html": """<div class="center"><div class="kicker">Slot: 5 seconds</div>
       <p class="lead">[Insert licensed news footage of the Rasuwa flood here, with on-screen credit.]</p>
       <p class="src">This placeholder appears only in video_with_news_slot.mp4. Use footage only with permission.</p></div>""",
     "narration": ""},
    {"id": "remember", "dur": 14, "title": "26 August 2026, Rasuwa",
     "html": """<div class="center narrow"><div class="kicker anim fadeup">26 August 2026 &middot; Bhote Koshi, Rasuwa, Nepal</div>
       <p class="lead anim fadeup d1">A flash flood and debris flow came down the Bhote Koshi from near the border and into the Trishuli.</p>
       <p class="big anim fadeup d2">As of 22 September 2026, government authorities reported {{ ras.deaths|n(0) }} deaths and {{ ras.missing|n(0) }} people missing.</p>
       <p class="src anim fadeup d3">UNICEF Nepal Humanitarian Situation Report No. 5 (22 September 2026), citing NDRRMA. WMO, 27 August 2026.</p></div>""",
     "narration": "On the twenty-sixth of August 2026, a flash flood and debris flow came down the Bhote Koshi in Rasuwa. As of the twenty-second of September, authorities reported {{ ras.deaths|n(0) }} deaths and {{ ras.missing|n(0) }} people missing. We remember them first."},
    {"id": "satellite", "dur": 12, "title": "Satellite view: before and after",
     "html": """<div class="figwrap"><div class="ftitle anim fadeup">Satellite view: before and after</div>
       <div class="imgbox"><img class="anim kenburns" src="../../figures/rasuwa_before_after.png"></div>
       <div class="credit">Contains modified Copernicus Sentinel data 2025/2026. Sentinel-2 L2A, {{ R.sat.before.datetime[:10] }} and {{ R.sat.after.datetime[:10] }}.</div></div>""",
     "narration": "Sentinel-2 images taken a year apart, in the same season, show the river channel widened and scoured from Rasuwagadhi down to Syaphrubesi."},
    {"id": "seen", "dur": 14, "title": "What the data saw",
     "html": """<div class="figwrap"><div class="ftitle anim fadeup">What daily global data saw</div>
       <div class="imgbox"><img class="anim reveal d1" src="../../figures/rasuwa_what_was_seen.png"></div>
       <div class="credit">GloFAS v4 (operational seamless_v4, forecast-driven) and ERA5 via Open-Meteo.</div></div>""",
     "narration": "Daily global data saw almost nothing. River flow on the day was {{ rb.ratio_peak_to_prior_median|n(2) }} times the month before, and rainfall was ordinary. A surge that starts above the border is invisible to daily models."},
    {"id": "gap", "dur": 10, "title": "The reality gap",
     "html": """<div class="figwrap"><div class="ftitle anim fadeup">The reality gap</div>
       <div class="imgbox"><img class="anim reveal d1" src="../../figures/glofas_vs_reported.png"></div>
       <div class="credit">Reported peaks: sources in report/sources.md.</div></div>""",
     "narration": "Even for the Swat flood of 2022, the global model peaked about {{ gap[0].underestimation_factor|n(0) }} times below the reported flow."},
    {"id": "arch", "dur": 20, "title": "Architecture",
     "html": """<div class="figwrap"><div class="ftitle anim fadeup">Two layers that fail independently</div>
       <div class="imgbox white"><img class="anim reveal d1" src="../../figures/architecture.png"></div></div>""",
     "narration": "So Himal Siren has two layers. In the cloud, LightGBM forecasts floods one to three days ahead. In the river, solar sensors run a tiny AI model and talk over a radio mesh to sirens, loudspeakers and SMS. If the internet or the mesh fails, each node can still sound its own siren."},
    {"id": "demo_edge", "dur": 26, "title": "Demo: edge replay, Rasuwa 2026 type (SYNTHETIC)",
     "demo": {"tab": "edge", "select": "#edgeSel", "value": "C_rasuwa_2026_type", "slider": "#edgeSlider",
              "from_frac": 0.60, "to_frac": 0.75},
     "html": """<div class="demo"><div class="dlabel">Live demo &middot; edge replay &middot; <b>SYNTHETIC</b> (real ERA5 rain, simulated river and sensors)</div>
       <iframe id="f_demo_edge" src="/demo/index.html?tab=edge"></iframe></div>""",
     "narration": "Here is a simulated replay modelled on Rasuwa. The upstream node at the border is destroyed by the surge, but burst mode sends one last packet. The village gets a warning {{ scC.warning_lead_min }} minutes before the water arrives, then an evacuation order in Nepali and English as it arrives, even after the mesh goes down."},
    {"id": "demo_replay", "dur": 15, "title": "Demo: event replay, Trishuli July 2024",
     "demo": {"tab": "replay", "select": "#replaySel", "value": "trishuli_betrawati_2024-07-12", "slider": "#replaySlider",
              "from_frac": 0.0, "to_frac": 1.0},
     "html": """<div class="demo"><div class="dlabel">Live demo &middot; event replay &middot; real GloFAS discharge and real model forecasts (test year)</div>
       <iframe id="f_demo_replay" src="/demo/index.html?tab=replay"></iframe></div>""",
     "narration": "For larger monsoon floods the cloud layer gives days. On the Trishuli in July 2024, a year the model never saw, the first alert came {{ trishuli.lead_days }} days before the peak."},
    {"id": "results", "dur": 18, "title": "Results",
     "html": """<div class="center wide"><div class="ftitle anim fadeup">Test period 2020 to May 2025, never used for training or tuning</div>
       <div class="cards">
        <div class="card anim fadeup d1"><div class="v">{{ mo.pod|n(2, pct=True) }}</div><div class="k">of {{ mo.events }} floods detected<br>median lead {{ mo.median_lead_days|n(0) }} days</div></div>
        <div class="card anim fadeup d2"><div class="v">{{ r1.basins_beating_persistence_nse }} of {{ r1.basins }}</div><div class="k">basins where 1-day forecasts beat persistence</div></div>
        <div class="card anim fadeup d3"><div class="v">CSI {{ cl.csi|n(2) }} vs {{ mo.csi|n(2) }}</div><div class="k">a seasonal baseline beats us on this metric</div></div>
        <div class="card anim fadeup d4"><div class="v">{{ cl.alert_day_fraction|n(3, pct=True) }} vs {{ mo.alert_day_fraction|n(3, pct=True) }}</div><div class="k">days on alert: baseline vs model</div></div>
       </div></div>""",
     "narration": "Across {{ mo.events }} test floods the model detected {{ mo.pod|n(2, pct=True) }}, and beat persistence in {{ r1.basins_beating_persistence_nse }} of {{ r1.basins }} basins. A simple seasonal baseline scores higher on our event metric, but it is on alert far more often. We report both."},
    {"id": "edge_numbers", "dur": 13, "title": "On the device",
     "html": """<div class="center wide"><div class="ftitle anim fadeup">On the device <span class="synth">SYNTHETIC</span></div>
       <div class="cards">
        <div class="card anim fadeup d1"><div class="v">{{ e.model.tflite_int8_bytes|n(0) }} bytes</div><div class="k">int8 model on an ESP32</div></div>
        <div class="card anim fadeup d2"><div class="v">{{ e.float_vs_int8.decision_agreement_at_float_thr|n(4) }}</div><div class="k">int8 vs float decision agreement</div></div>
        <div class="card anim fadeup d3"><div class="v">{{ e.silence_is_a_signal.caught_within_2h }} of {{ e.silence_is_a_signal.washed_away_nodes }}</div><div class="k">washed-away nodes caught by "silence is a signal"</div></div>
       </div><p class="src anim fadeup d4">Simulated sensors driven by real ERA5 rainfall. No real sensor data yet.</p></div>""",
     "narration": "On the device, the model is {{ e.model.tflite_int8_bytes|n(0) }} bytes, small enough for an ESP32. All edge results are simulated, so the next step is a real pilot."},
    {"id": "close", "dur": 15, "title": "Next",
     "html": """<div class="center narrow"><div class="kicker anim fadeup">Next</div>
       <p class="lead anim fadeup d1">One valley, {{ R.feas.pilot.river_nodes }} river nodes, one monsoon, with the community, local disaster committees and DHM.</p>
       <p class="quote anim fadeup d2">"In a flood like this, a second is worth more than a million."</p>
       <p class="src anim fadeup d3">Himal Siren &middot; code, data sources and full report in the repository</p></div>""",
     "narration": "Next: one valley, {{ R.feas.pilot.river_nodes }} nodes, one monsoon, with the community, local disaster committees and DHM. In a flood like this, a second is worth more than a million."},
]

CSS = """
@font-face { font-family: "Noto Sans Devanagari"; src: url("../fonts/NotoSansDevanagari-Regular.ttf"); }
html, body { margin:0; width:1920px; height:1080px; overflow:hidden; background:#0f2236;
  font-family: -apple-system, "Helvetica Neue", Arial, "Noto Sans Devanagari", sans-serif; color:#fff; }
.scene { position:absolute; inset:0; opacity:0; background: radial-gradient(ellipse at 30% 20%, #1b3a5c 0%, #0f2236 70%); }
.center { position:absolute; inset:0; display:flex; flex-direction:column; justify-content:center; padding:0 180px; }
.center.narrow { padding:0 260px; } .center.wide { padding:0 120px; }
h1 { font-size:150px; margin:0 0 20px; letter-spacing:2px; }
.kicker { font-size:34px; color:#7fb3e6; text-transform:uppercase; letter-spacing:3px; margin-bottom:24px; }
.lead { font-size:50px; line-height:1.3; margin:0 0 30px; color:#e8eef5; }
.big { font-size:56px; line-height:1.3; font-weight:700; margin:0 0 30px; }
.quote { font-size:58px; font-style:italic; color:#ffd966; margin:10px 0 40px; }
.src { font-size:26px; color:#9fb3c8; }
.figwrap { position:absolute; inset:0; padding:40px 80px; display:flex; flex-direction:column; }
.ftitle { font-size:52px; font-weight:700; margin-bottom:24px; }
.imgbox { flex:1; display:flex; align-items:center; justify-content:center; overflow:hidden; background:#fff; border-radius:16px; }
.imgbox img { max-width:100%; max-height:100%; }
.credit { font-size:24px; color:#9fb3c8; margin-top:14px; }
.cards { display:grid; grid-template-columns: repeat(2, 1fr); gap:40px; margin-top:30px; }
.card { background:#16304d; border:2px solid #2b5079; border-radius:20px; padding:36px 44px; }
.card .v { font-size:72px; font-weight:800; color:#ffd966; } .card .k { font-size:32px; color:#cfdbe8; margin-top:10px; }
.synth { background:#7030a0; font-size:30px; padding:4px 16px; border-radius:8px; vertical-align:middle; }
.demo { position:absolute; inset:0; background:#0f2236; }
.dlabel { position:absolute; top:0; left:0; right:0; height:60px; line-height:60px; padding-left:40px; font-size:28px; background:#7030a0; z-index:2; }
.demo iframe { position:absolute; top:60px; left:0; width:1280px; height:680px; border:0; transform-origin:0 0; transform:scale(1.5); background:#fff; }
.draftmark { position:absolute; right:24px; bottom:16px; font-size:22px; color:#c0392b; z-index:99; }
.anim { animation-duration:1.2s; animation-fill-mode:both; animation-timing-function:cubic-bezier(.2,.7,.2,1); }
.d1 { animation-delay:.5s } .d2 { animation-delay:1.3s } .d3 { animation-delay:2.4s } .d4 { animation-delay:3.4s }
.fadeup { animation-name: fadeup; } @keyframes fadeup { from { opacity:0; transform:translateY(40px);} to { opacity:1; transform:none; } }
.reveal { animation-name: reveal; animation-duration:2.2s; } @keyframes reveal { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0 0 0 0); } }
.kenburns { animation-name: kenburns; animation-duration:13s; animation-timing-function:linear; } @keyframes kenburns { from { transform:scale(1.0);} to { transform:scale(1.08);} }
"""

JS = """
const SC = %SCENES%;
const FADE = %FADE%;
function demoDrive(sc, p) {
  const f = document.getElementById('f_' + sc.id); if (!f || !f.contentWindow) return;
  const d = f.contentDocument; if (!d) return;
  const sel = d.querySelector(sc.demo.select), sl = d.querySelector(sc.demo.slider);
  if (!sel || !sl) return;
  if (sel.value !== sc.demo.value) { sel.value = sc.demo.value; sel.dispatchEvent(new Event('change')); }
  const mx = +sl.max, frac = sc.demo.from_frac + (sc.demo.to_frac - sc.demo.from_frac) * Math.min(1, Math.max(0, p));
  const v = Math.round(mx * frac);
  if (+sl.value !== v) { sl.value = v; sl.dispatchEvent(new Event('input')); }
}
window.renderAt = function(t) {
  SC.forEach(sc => {
    const el = document.getElementById('s_' + sc.id);
    let op = 0;
    if (t >= sc.start - FADE && t <= sc.end + FADE) {
      op = Math.min(1, (t - (sc.start - FADE)) / FADE, ((sc.end + FADE) - t) / FADE);
      if (sc.start === 0) op = Math.min(1, ((sc.end + FADE) - t) / FADE);
      if (sc.last) op = Math.min(1, (t - (sc.start - FADE)) / FADE);
    }
    el.style.opacity = Math.max(0, op);
    el.style.display = op > 0 ? 'block' : 'none';
    const local = Math.max(0, t - sc.start) * 1000;
    el.getAnimations({subtree: true}).forEach(a => { a.pause(); a.currentTime = local; });
    if (sc.demo && op > 0) demoDrive(sc, (t - sc.start) / (sc.end - sc.start));
  });
};
"""


def scenes_with_times(with_slot: bool = False) -> list[dict]:
    t, out = 0.0, []
    for s in SCENES:
        if s.get("slot") and not with_slot:
            continue
        out.append(dict(s, start=t, end=t + s["dur"]))
        t += s["dur"]
    out[-1]["last"] = True
    return out


def context() -> dict:
    R = load_results()
    t = R["metrics"]["temporal_test"]
    ras = R["rasuwa"]["events"][1]
    trishuli = next(e for e in R["bt"]["captured_events"] if e["basin"] == "trishuli_betrawati")
    return {"R": R, "ras": ras, "rb": ras["basins"]["rasuwa_bhotekoshi"], "gap": R["gap"],
            "mo": t["events"]["model"]["overall"], "cl": t["events"]["climatology"]["overall"],
            "r1": t["regression"]["t+1"]["overall"], "e": R["edge"], "scC": R["scen"]["C_rasuwa_2026_type"],
            "trishuli": trishuli}


def mmss(x: float) -> str:
    return f"{int(x // 60)}:{int(x % 60):02d}"


def build_html_and_scripts(with_slot: bool = False) -> list[dict]:
    import json

    env = Environment()
    env.filters["n"] = n
    ctx = context()
    sc = scenes_with_times(with_slot)
    for s in sc:
        s["html_r"] = env.from_string(s["html"]).render(**ctx)
        s["narr_r"] = env.from_string(s["narration"]).render(**ctx)
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    layers = "\n".join(f'<div class="scene" id="s_{s["id"]}">{s["html_r"]}</div>' for s in sc)
    js_sc = json.dumps([{k: s.get(k) for k in ("id", "start", "end", "demo", "last")} for s in sc])
    html = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Himal Siren video slides</title><style>{CSS}</style>"
            f"</head><body>{layers}<div class='draftmark'>DRAFT</div><script>{JS.replace('%SCENES%', js_sc).replace('%FADE%', str(FADE))}"
            f"</script></body></html>")
    (VIDEO_DIR / ("video_slides_with_news_slot.html" if with_slot else "video_slides.html")).write_text(html)
    if with_slot:
        return sc
    slot = {s["id"]: s for s in scenes_with_times(True)}
    total = sc[-1]["end"]
    rows = ["| # | Start | End | Start (with slot) | End (with slot) | Scene | Narration |", "|---|---|---|---|---|---|---|"]
    ss = slot["news_slot"]
    slot_row = f"| - | - | - | {mmss(ss['start'])} | {mmss(ss['end'])} | {ss['title']} | (no narration) |"
    vo = [f"# Voice-over script ({mmss(total)}, read at a calm pace, about 130 to 150 words per minute)", "",
          "Record in one take in a quiet room. Pause briefly between scenes. scripts/add_voiceover.sh trims "
          "leading and trailing silence, normalises loudness and adds subtitles.", ""]
    warn = []
    for i, s in enumerate(sc, 1):
        w = slot[s["id"]]
        rows.append(f"| {i} | {mmss(s['start'])} | {mmss(s['end'])} | {mmss(w['start'])} | {mmss(w['end'])} | {s['title']} | {s['narr_r']} |")
        if s["id"] == "title":
            rows.append(slot_row)
        words = len(s["narr_r"].split())
        wpm = words / (s["dur"] / 60)
        vo += [f"**[{mmss(s['start'])} to {mmss(s['end'])}] {s['title']}** ({words} words, {wpm:.0f} wpm)", "", s["narr_r"], ""]
        if wpm > 165:
            warn.append(f"{s['id']}: {wpm:.0f} wpm")
    (C.REPORT / "video_script.md").write_text(
        f"# Video script ({mmss(total)} without the news slot, {mmss(total + slot['news_slot']['dur'])} with it; 1920x1080, 30 fps)\n\nGenerated by `make video` from the scene list in "
        "src/himal_siren/report/video.py; numbers come from results/*.json. Demo scenes are recordings of the static "
        "demo (demo/index.html). Edge scenes are SYNTHETIC. Satellite images: Contains modified Copernicus Sentinel "
        "data 2025/2026.\n\n" + "\n".join(rows) + "\n")
    (C.REPORT / "voiceover_script.md").write_text("\n".join(vo) + "\n")
    if warn:
        print("narration may be too fast:", warn)
    return sc


def serve_root():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass

    handler = functools.partial(Quiet, directory=str(C.ROOT))
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


def record(sc: list[dict], out_path, slides: str = "video_slides.html") -> None:
    import imageio_ffmpeg
    from playwright.sync_api import sync_playwright

    total = sc[-1]["end"]
    nframes = int(round(total * FPS))
    srv = serve_root()
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg",
                             "-i", "-", "-vf", "scale=out_range=tv,format=yuv420p", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                             "-r", str(FPS), "-movflags", "+faststart", str(out_path)], stdin=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.goto(f"http://127.0.0.1:{PORT}/report/video/{slides}")
            pg.wait_for_load_state("networkidle")
            pg.wait_for_timeout(4000)  # demo iframes and map tiles
            for i in range(nframes):
                pg.evaluate(f"renderAt({i / FPS})")
                proc.stdin.write(pg.screenshot(type="jpeg", quality=92))
                if i % (FPS * 15) == 0:
                    print(f"frame {i}/{nframes}", flush=True)
            b.close()
    finally:
        proc.stdin.close()
        proc.wait()
        srv.shutdown()
        srv.server_close()


def main() -> None:
    sc = build_html_and_scripts(False)
    sc_slot = build_html_and_scripts(True)
    record(sc, C.REPORT / "video.mp4")
    record(sc_slot, C.REPORT / "video_with_news_slot.mp4", "video_slides_with_news_slot.html")
    print("videos written: report/video.mp4, report/video_with_news_slot.mp4")


if __name__ == "__main__":
    import sys

    if "--slot-only" in sys.argv:
        build_html_and_scripts(False)
        record(build_html_and_scripts(True), C.REPORT / "video_with_news_slot.mp4", "video_slides_with_news_slot.html")
    elif "--scripts-only" in sys.argv:
        build_html_and_scripts(False)
        build_html_and_scripts(True)
    else:
        main()
