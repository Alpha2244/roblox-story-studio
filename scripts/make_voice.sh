#!/usr/bin/env bash
# Voice step for one video: tts (ElevenLabs -> Kokoro fallback) -> speed up -> cut silences -> word timestamps.
# Usage: bash scripts/make_voice.sh <slug> [auto|eleven|kokoro]
set -e
cd "$(dirname "$0")/../engine"
SLUG="$1"; ENGINE="${2:-auto}"
python3 tools/tts.py "$SLUG" --engine "$ENGINE"
RAW=$(ls -t videos/$SLUG/audio/raw.* | head -1)
python3 tools/voice_run.py --video "$SLUG" --voice "$RAW" --speed 1.15
python3 tools/tighten.py "$SLUG" --max-gap 0.45 2>/dev/null || echo "(tighten step skipped: check tools/tighten.py usage)"
python3 tools/retempo.py "$SLUG" --wpm 256 2>/dev/null || echo "(retempo step skipped: check tools/retempo.py usage)"
python3 - <<PY
import json; w=json.load(open("videos/$SLUG/audio/words.json")); d=w[-1]["end"]
print(f"voice ready: {len(w)} words, {d:.1f}s = {len(w)/d:.2f} words/sec (target 4.26)")
PY
