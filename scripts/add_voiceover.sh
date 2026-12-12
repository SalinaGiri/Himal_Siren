#!/usr/bin/env bash
# Add a recorded voice-over to the rendered video, with loudness normalisation, silence trimming
# and burned-in subtitles generated from report/video_script.md.
#
# Usage:
#   scripts/add_voiceover.sh voice.wav                 # -> report/video_final.mp4 (no news slot)
#   scripts/add_voiceover.sh voice.wav --with-slot     # -> report/video_final_with_news_slot.mp4
#
# Record the narration from report/voiceover_script.md in one take. Leading and trailing silence is
# trimmed, so start speaking when scene 1 begins. For the --with-slot version, pause 5 seconds after
# the title line (the news-footage slot has no narration).
set -euo pipefail

VOICE="${1:?usage: scripts/add_voiceover.sh voice.(wav|m4a|mp3) [--with-slot]}"
MODE="${2:-}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-$ROOT/.venv/bin/python}"
FFMPEG="${FFMPEG:-$("$PY" -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())' 2>/dev/null || command -v ffmpeg)}"

if [[ "$MODE" == "--with-slot" ]]; then
  VIDEO="${VIDEO_IN:-$ROOT/report/video_with_news_slot.mp4}"; OUT="${VIDEO_OUT:-$ROOT/report/video_final_with_news_slot.mp4}"
else
  VIDEO="${VIDEO_IN:-$ROOT/report/video.mp4}"; OUT="${VIDEO_OUT:-$ROOT/report/video_final.mp4}"
fi
[[ -f "$VIDEO" ]] || { echo "missing $VIDEO: run make video first"; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# 1. subtitles from the script table
"$PY" "$ROOT/scripts/script_to_srt.py" "$ROOT/report/video_script.md" "$TMP/subs.srt" $MODE

# 2. trim leading and trailing silence, then normalise loudness (EBU R128, -16 LUFS for online video)
"$FFMPEG" -hide_banner -loglevel error -y -i "$VOICE" -af \
  "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.2,areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.3,areverse,loudnorm=I=-16:TP=-1.5:LRA=11" \
  -ar 48000 -ac 2 "$TMP/voice.wav"

# 3. merge: keep the full video length (pad audio with silence to exactly that length), burn in subtitles
DUR="$({ "$FFMPEG" -hide_banner -i "$VIDEO" 2>&1 || true; } | sed -n 's/.*Duration: \([0-9:.]*\).*/\1/p' | awk -F: '{print $1*3600+$2*60+$3}')"
"$FFMPEG" -hide_banner -loglevel error -y -i "$VIDEO" -i "$TMP/voice.wav" \
  -filter_complex "[1:a]apad=whole_dur=${DUR}[a];[0:v]subtitles='$TMP/subs.srt':force_style='FontName=Helvetica,FontSize=16,PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=3,Outline=1,Shadow=0,MarginV=40'[v]" \
  -map "[v]" -map "[a]" -c:v libx264 -crf 20 -preset medium -pix_fmt yuv420p -c:a aac -b:a 192k -t "$DUR" \
  -movflags +faststart "$OUT"

echo "written: $OUT"
