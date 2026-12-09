#!/usr/bin/env bash
# Installs Blender 5.x (Linux x64) into ~/blender and prints its path.
# Usage: bash scripts/install_blender.sh            (auto-picks newest 5.x)
#        BLENDER_VERSION=5.2.0 bash scripts/install_blender.sh
set -e
DEST="${BLENDER_DIR:-$HOME/blender}"
BASE="https://download.blender.org/release"
mkdir -p "$DEST"
if [ -x "$DEST/blender" ]; then echo "$DEST/blender"; exit 0; fi

# system libraries Blender needs even when running headless
(apt-get update -qq && apt-get install -y -qq libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 \
  libsm6 libgl1 libegl1 libxext6 xz-utils ffmpeg >/dev/null) 2>/dev/null || echo "apt skipped (not root?)"

if [ -n "$BLENDER_VERSION" ]; then
  MAJ="${BLENDER_VERSION%.*}"; FILE="blender-${BLENDER_VERSION}-linux-x64.tar.xz"; DIR="Blender${MAJ}"
else
  DIR=$(curl -fsSL "$BASE/" | grep -o 'Blender5\.[0-9]*' | sort -uV | tail -1)
  FILE=$(curl -fsSL "$BASE/$DIR/" | grep -o 'blender-5\.[0-9.]*-linux-x64\.tar\.xz' | sort -uV | tail -1)
fi
[ -n "$FILE" ] || { echo "Could not find a Blender 5.x linux build at $BASE" >&2; exit 1; }
echo "Downloading $DIR/$FILE ..." >&2
curl -fL "$BASE/$DIR/$FILE" -o /tmp/blender.tar.xz
tar -xf /tmp/blender.tar.xz -C "$DEST" --strip-components=1
rm -f /tmp/blender.tar.xz
"$DEST/blender" -b --factory-startup --version | head -1 >&2
echo "$DEST/blender"
