#!/usr/bin/env bash
# Render a whole video on the GPU, then mix audio + captions.
# Usage: bash scripts/render_full.sh <slug> [shot ids, default all]
set -e
cd "$(dirname "$0")/../engine"
export BLENDER="${BLENDER:-$HOME/blender/blender}"
export RBX_ENGINE=CYCLES
SLUG="$1"; IDS="${2:-all}"
python3 tools/blend.py "$SLUG" cues
python3 tools/blend.py "$SLUG" final "$IDS"
python3 tools/finish.py "$SLUG"
echo "DONE -> engine/videos/$SLUG/out/final.mp4"
