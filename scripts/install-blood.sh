#!/usr/bin/env bash
set -euo pipefail

# Installs the Blood toolchain that Cabal is built with into DIR (default: .toolchain/blood).
# The archives are pinned by checksum, so a changed release fails here. To move to a new version,
# change VERSION and copy the checksums from the release's SHA256SUMS.txt.
#
#   scripts/install-blood.sh [DIR] && export PATH="DIR:$PATH"

VERSION="0.0.19"
DIR="${1:-.toolchain/blood}"

case "$(uname -sm)" in
  "Darwin arm64") HOST=macos-arm64 SHA=7cbb55dae59d7224e2d1fb1c6a204a4d360105c258f7a8a0e463637ced922128 ;;
  "Linux x86_64") HOST=linux-x86_64 SHA=1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8 ;;
  "Linux aarch64") HOST=linux-arm64 SHA=248d179c4d42c238a05ab8508b5de2c9ee32782290532274e8056393e46d1e90 ;;
  *) echo "Blood $VERSION has no build for $(uname -sm)" >&2; exit 1 ;;
esac

if [ -x "$DIR/blood" ] && "$DIR/blood" --version | grep -qF "$VERSION"; then
  echo "Blood $VERSION is already in $DIR"
  exit 0
fi
if [ -e "$DIR" ]; then
  echo "$DIR exists and doesn't hold Blood $VERSION: remove it first" >&2
  exit 1
fi

mkdir -p "$(dirname "$DIR")"
TMP="$(mktemp -d "$(dirname "$DIR")/blood.XXXXXX")"
trap 'chmod -R u+w "$TMP"; rm -rf "$TMP"' EXIT

ARCHIVE="blood-$VERSION-$HOST.tar.gz"
curl -fsSL --retry 3 "https://github.com/anomalyco/blood/releases/download/v$VERSION/$ARCHIVE" -o "$TMP/$ARCHIVE"
if command -v sha256sum >/dev/null; then
  echo "$SHA  $TMP/$ARCHIVE" | sha256sum -c - >/dev/null
else
  echo "$SHA  $TMP/$ARCHIVE" | shasum -a 256 -c - >/dev/null
fi
mkdir "$TMP/install"
tar -xzf "$TMP/$ARCHIVE" -C "$TMP/install"
mv "$TMP/install" "$DIR"
"$DIR/blood" --version
