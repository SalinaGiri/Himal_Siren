#!/usr/bin/env python3
"""Make an .srt subtitle file from the scene table in report/video_script.md.

Usage: script_to_srt.py report/video_script.md out.srt [--with-slot]
Each scene's narration is split into lines of at most 42 characters, two lines per subtitle,
spread evenly over the scene's time span (with-slot columns if --with-slot).
"""
import re
import sys
import textwrap


def ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def secs(mmss: str) -> float:
    m, s = mmss.split(":")
    return int(m) * 60 + int(s)


def main() -> None:
    src, out = sys.argv[1], sys.argv[2]
    with_slot = "--with-slot" in sys.argv
    subs = []
    for line in open(src, encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 7 or not re.fullmatch(r"\d+", cells[0]):
            continue
        start, end = (cells[3], cells[4]) if with_slot else (cells[1], cells[2])
        text = cells[6]
        if not text or text.startswith("("):
            continue
        lines = textwrap.wrap(text, 42)
        chunks = ["\n".join(lines[i:i + 2]) for i in range(0, len(lines), 2)]
        t0, t1 = secs(start) + 0.3, secs(end) - 0.3
        step = (t1 - t0) / len(chunks)
        for k, ch in enumerate(chunks):
            subs.append((t0 + k * step, t0 + (k + 1) * step - 0.05, ch))
    with open(out, "w", encoding="utf-8") as f:
        for i, (a, b, ch) in enumerate(subs, 1):
            f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{ch}\n\n")
    print(f"{len(subs)} subtitles written to {out}")


if __name__ == "__main__":
    main()
