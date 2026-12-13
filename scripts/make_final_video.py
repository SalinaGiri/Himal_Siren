#!/usr/bin/env python3
"""Final video: clean the recorded voice-over, fit each scene to its narration, burn subtitles.

Usage: PYTHONPATH=src python scripts/make_final_video.py "report/assets/<recording>.m4a" words.json
words.json: faster-whisper word timestamps [[start, end, word], ...] of the recording.

- Voice: high-pass 80 Hz, afftdn, light compression, presence boost, loudnorm -14 LUFS / TP -1.5.
- Each scene's narration starts 0.5 s after the scene starts. Scenes whose narration is longer than
  planned are lengthened (the words are never cut or sped up beyond 5%). The news slot stays silent.
- Subtitles: the words as spoken, with transcription errors corrected; saved as report/video_final.srt.
"""
import json
import re
import subprocess
import sys
import textwrap

import imageio_ffmpeg

from himal_siren import config as C
from himal_siren.report import video_story as V

FF = imageio_ffmpeg.get_ffmpeg_exe()
LEAD = 0.5
TAIL = 0.8
# first spoken word of each narrated scene in the recording (scene ids from video_story.SCENES)
FIRST = {"title": "This", "rasuwa": "On", "sat": "These", "gap": "Could", "how": "So", "silent": "Sometimes",
         "levels": "There", "tested": "We", "next": "Next,"}
FIXES = [("Hema Al -Siren,", "Himal Siren,"), ("Baudley -Goshi River", "Bhote Koshi river"), ("Rushwa", "Rasuwa"),
         ("1, 451", "1,451"), ("5 ,705", "5,705"), ("We cheat", "We treat"), ("6 .8", "6.8"),
         ("about 2 and 3.", "about two in three."), ("in years. It had never seen.", "on years it had never seen."),
         ("7 minutes", "seven minutes")]
NEPALI_EN = "Danger! A flood is coming. Go to high ground right now. Leave your belongings, save your life."


def segments(words, planned):
    order = [s for s, _, _ in planned if s in FIRST]
    starts, i = {}, 0
    for sid in order:
        while words[i][2] != FIRST[sid]:
            i += 1
        starts[sid] = i
        i += 1
    segs = {}
    for k, sid in enumerate(order):
        a = starts[sid]
        b = starts[order[k + 1]] if k + 1 < len(order) else len(words)
        segs[sid] = words[a:b]
    return segs


def ts(x):
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main():
    rec, wpath = sys.argv[1], sys.argv[2]
    words = json.load(open(wpath))
    segs = segments(words, V.SCENES)
    # 1. scene lengths: planned, or longer when the narration needs it
    scenes, t = [], 0.0
    for sid, a, b in V.SCENES:
        dur = b - a
        if sid in segs:
            need = LEAD + (segs[sid][-1][1] - segs[sid][0][0]) + TAIL
            dur = max(dur, round(need + 0.49))
        scenes.append((sid, t, t + dur))
        t += dur
    V.SCENES[:] = scenes
    V.TOTAL = scenes[-1][2]
    slot = next((a, b) for s, a, b in scenes if s == "slot")
    V.SLOT = slot
    print("scenes:", scenes, flush=True)
    # 2. clean voice
    clean = C.REPORT / "voice_clean.wav"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", rec, "-af",
                    "highpass=f=80,afftdn=nf=-25,acompressor=threshold=-24dB:ratio=3:attack=10:release=200:makeup=4,"
                    "equalizer=f=3500:t=q:w=1.2:g=3,loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000", "-ac", "1", str(clean)],
                   check=True)
    # 3. place each scene's narration at scene start + LEAD
    parts, labels, report, offsets = [], [], [], {}
    for k, (sid, a, b) in enumerate(scenes):
        if sid not in segs:
            continue
        w = segs[sid]
        r0, r1 = max(0.0, w[0][0] - 0.15), w[-1][1] + 0.25
        start = a + LEAD
        offsets[sid] = start - r0 - 0.15
        parts.append(f"[0:a]atrim={r0:.3f}:{r1:.3f},asetpts=PTS-STARTPTS,adelay={int(start * 1000)}:all=1[s{k}]")
        labels.append(f"[s{k}]")
        report.append((sid, a, start, start + (r1 - r0)))
    fc = ";".join(parts) + ";" + "".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad=whole_dur={V.TOTAL}[a]"
    voice = C.REPORT / "voice_placed.wav"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(clean), "-filter_complex", fc, "-map", "[a]",
                    "-t", str(V.TOTAL), str(voice)], check=True)
    # 4. subtitles
    cues = []
    for sid, a, b in scenes:
        if sid not in segs:
            continue
        w = segs[sid]
        text = " ".join(x[2] for x in w)
        for bad, good in FIXES:
            text = text.replace(bad, good)
        sentences = re.split(r"(?<=[.?!])\s+", text)
        # distribute sentence timing proportionally over the scene's spoken words
        t0 = w[0][0] + offsets[sid]
        t1 = w[-1][1] + offsets[sid]
        total_chars = sum(len(s) for s in sentences)
        cur = t0
        for s in sentences:
            lines = textwrap.wrap(s, 42)
            chunks = [lines[i:i + 2] for i in range(0, len(lines), 2)]
            span = (t1 - t0) * len(s) / total_chars
            for ch in chunks:
                d = span * sum(len(x) for x in ch) / max(1, sum(len(x) for x in lines))
                cues.append((cur, cur + d - 0.05, "\n".join(ch)))
                cur += d
        if sid == "levels":
            cues.append((max(t1 + 0.2, a + 5.6), b - 0.3, "\n".join(textwrap.wrap(NEPALI_EN, 42))))
    srt = C.REPORT / "video_final.srt"
    srt.write_text("".join(f"{i}\n{ts(x)} --> {ts(y)}\n{c}\n\n" for i, (x, y, c) in enumerate(cues, 1)), encoding="utf-8")
    # 5. re-render the slides with the new scene lengths, insert the clip, add voice and subtitles
    V.voiceover(V.build_html())
    raw, silent = C.REPORT / "video_story_raw.mp4", C.REPORT / "video.mp4"
    V.record(raw)
    V.composite(raw, silent)
    style = ("FontName=Helvetica,FontSize=15,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,"
             "BorderStyle=1,Outline=1.2,Shadow=1.5,MarginV=22,Alignment=2")
    out = C.REPORT / "video_final.mp4"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(voice), "-vf",
                    f"subtitles={srt}:force_style='{style}'", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "20",
                    "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                    "-t", str(V.TOTAL), str(out)], check=True)
    for sid, a, s, e in report:
        print(f"{sid:8s} scene {a:6.1f}  narration {s:6.1f} to {e:6.1f}  (+{s - a:.1f} s)")
    print("written:", out, srt, flush=True)


if __name__ == "__main__":
    main()
