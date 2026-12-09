#!/usr/bin/env bash
# Phase 2: render a few still frames of a shipped example in Cycles and time them.
# Usage: bash scripts/render_test.sh [slug] [shot ids]    default: sneeze_teleport 1,2,3
set -e
cd "$(dirname "$0")/../engine"
export BLENDER="${BLENDER:-$HOME/blender/blender}"
export RBX_ENGINE=CYCLES
SLUG="${1:-sneeze_teleport}"; IDS="${2:-1,2,3}"
time python3 tools/blend.py "$SLUG" preview "$IDS" 16
echo "Preview PNGs: engine/videos/$SLUG/preview/"
