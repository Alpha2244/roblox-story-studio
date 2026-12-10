#!/usr/bin/env bash
# Installs Blender (Linux x64) into ~/blender and prints its path.
#   BLENDER_VERSION   pinned version, default 5.3.1 (no directory listing, so no rate-limit trouble)
#   BLENDER_TARBALL   path of a downloaded .tar.xz to reuse (GitHub cache) or to create
#   BLENDER_DOWNLOAD_ONLY=1   only download the tarball (used once, then shared with the 20 workers via cache)
# Tries several mirrors, with a browser-like user agent and retries, because download.blender.org
# answers 403 when many CI jobs hit it at the same moment.
set -e
DEST="${BLENDER_DIR:-$HOME/blender}"
VER="${BLENDER_VERSION:-5.3.1}"
MAJ="${VER%.*}"
FILE="blender-${VER}-linux-x64.tar.xz"
TAR="${BLENDER_TARBALL:-/tmp/blender.tar.xz}"
MIRRORS=("https://download.blender.org/release" "https://mirrors.ocf.berkeley.edu/blender/release" \
         "https://ftp.nluug.nl/pub/graphics/blender/release" "https://mirror.freedif.org/blender/release")
mkdir -p "$DEST"
if [ -x "$DEST/blender" ] && [ -z "$BLENDER_DOWNLOAD_ONLY" ]; then echo "$DEST/blender"; exit 0; fi

if [ ! -s "$TAR" ]; then
  ok=0
  for round in 1 2 3; do
    for m in "${MIRRORS[@]}"; do
      echo "downloading $m/Blender$MAJ/$FILE" >&2
      if curl -fL -A "Mozilla/5.0" --retry 2 --retry-delay 3 --connect-timeout 20 "$m/Blender$MAJ/$FILE" -o "$TAR.part"; then
        mv "$TAR.part" "$TAR"; ok=1; break 2
      fi
    done
    sleep $((round * 10))
  done
  [ "$ok" = 1 ] || { echo "Blender download failed on every mirror" >&2; exit 1; }
fi
if [ -n "$BLENDER_DOWNLOAD_ONLY" ]; then echo "downloaded $TAR" >&2; exit 0; fi

# system libraries Blender needs even when running headless (needs root; CI installs them in an earlier step)
(apt-get update -qq && apt-get install -y -qq libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 \
  libsm6 libgl1 libegl1 libxext6 xz-utils ffmpeg >/dev/null) 2>/dev/null || echo "apt skipped (not root?)" >&2

tar -xf "$TAR" -C "$DEST" --strip-components=1
"$DEST/blender" -b --factory-startup --version | head -1 >&2
echo "$DEST/blender"
