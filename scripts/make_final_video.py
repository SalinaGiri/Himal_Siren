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


TEMPO = 1.08          # voice speed-up, pitch unchanged (atempo)
NE_TEMPO = 1.0        # the spoken Nepali message is kept untouched
LEAD, TAIL = 0.2, 0.3  # narration starts LEAD after its scene starts; scene ends TAIL after it ends
NEPALI = (128.85, 135.6)  # spoken Nepali EVACUATE message in the recording (from silence detection)


def main():
    rec, wpath = sys.argv[1], sys.argv[2]
    words = json.load(open(wpath))
    segs = segments(words, V.SCENES)
    # pieces of the recording per scene: (r0, r1, tempo, words)
    pieces = {}
    for sid, w in segs.items():
        r0, r1 = max(0.0, w[0][0] - 0.12), w[-1][1] + 0.2
        if sid == "levels":
            eng = [x for x in w if x[1] <= NEPALI[0]]
            pieces[sid] = [(r0, NEPALI[0], TEMPO, eng), (NEPALI[0], NEPALI[1], NE_TEMPO, [])]
        else:
            if sid == "tested":
                r0 = max(r0, NEPALI[1] + 0.1)
            pieces[sid] = [(r0, r1, TEMPO, w)]
    # scene lengths follow the narration; the news slot stays 8 s
    scenes, t = [], 0.0
    for sid, a, b in V.SCENES:
        if sid in pieces:
            dur = LEAD + sum((y - x) / k for x, y, k, _ in pieces[sid]) + TAIL
        else:
            dur = b - a
        dur = round(dur, 2)
        scenes.append((sid, round(t, 2), round(t + dur, 2)))
        t += dur
    V.SCENES[:] = scenes
    V.TOTAL = scenes[-1][2]
    V.SLOT = next((a, b) for s, a, b in scenes if s == "slot")
    print("scenes:", scenes, flush=True)
    clean = C.REPORT / "voice_clean.wav"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", rec, "-af",
                    "highpass=f=80,afftdn=nf=-25,acompressor=threshold=-24dB:ratio=3:attack=10:release=200:makeup=4,"
                    "equalizer=f=3500:t=q:w=1.2:g=3,loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000", "-ac", "1", str(clean)],
                   check=True)
    parts, labels, report, cues = [], [], [], []
    n = 0
    for sid, a, b in scenes:
        if sid not in pieces:
            continue
        cur = a + LEAD
        s0 = cur
        for x, y, k, w in pieces[sid]:
            tempo = f",atempo={k}" if k != 1.0 else ""
            parts.append(f"[0:a]atrim={x:.3f}:{y:.3f},asetpts=PTS-STARTPTS{tempo},adelay={int(cur * 1000)}:all=1[s{n}]")
            labels.append(f"[s{n}]")
            n += 1
            d = (y - x) / k
            if w:
                text = " ".join(z[2] for z in w)
                for bad, good in FIXES:
                    text = text.replace(bad, good)
                sentences = re.split(r"(?<=[.?!])\s+", text)
                t0 = cur + (w[0][0] - x) / k
                t1 = cur + (w[-1][1] - x) / k
                tot = sum(len(z) for z in sentences)
                c = t0
                for sen in sentences:
                    lines = textwrap.wrap(sen, 42)
                    span = (t1 - t0) * len(sen) / tot
                    for i in range(0, len(lines), 2):
                        ch = lines[i:i + 2]
                        dd = span * sum(len(z) for z in ch) / max(1, sum(len(z) for z in lines))
                        cues.append((c, c + dd - 0.05, "\n".join(ch)))
                        c += dd
            else:
                cues.append((cur + 0.1, cur + d, "\n".join(textwrap.wrap(NEPALI_EN, 42))))
            cur += d
        report.append((sid, a, s0, cur, b))
    fc = ";".join(parts) + ";" + "".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad=whole_dur={V.TOTAL}[a]"
    voice = C.REPORT / "voice_placed.wav"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(clean), "-filter_complex", fc, "-map", "[a]",
                    "-t", str(V.TOTAL), str(voice)], check=True)
    srt = C.REPORT / "video_final.srt"
    srt.write_text("".join(f"{i}\n{ts(x)} --> {ts(y)}\n{c}\n\n" for i, (x, y, c) in enumerate(cues, 1)), encoding="utf-8")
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
    for sid, a, s0, e, b in report:
        print(f"{sid:8s} scene {a:6.2f}-{b:6.2f}  narration {s0:6.2f}-{e:6.2f}")
    print("written:", out, srt, "total", V.TOTAL, flush=True)


if __name__ == "__main__":
    main()
