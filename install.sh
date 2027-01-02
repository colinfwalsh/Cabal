#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: ./install.sh"
  echo "Build ./cabal in this checkout and run the Orb Run tests. Run again to update."
}

if (( $# )); then
  case "$1" in
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
fi

cd "$(dirname "${BASH_SOURCE[0]}")"
binary=build/cabal_cli
if [[ -L cabal && "$(readlink cabal)" == "$binary" ]]; then
  : # A previous install, possibly with a cleaned build directory.
elif [[ -e cabal || -L cabal ]]; then
  echo "Cannot install ./cabal. Move the existing file or link aside first." >&2
  exit 1
fi
if [[ -d "$binary" || -L "$binary" ]]; then
  echo "Expected a regular file at $binary. Move the directory or link aside first." >&2
  exit 1
fi

require() {
  command -v "$1" >/dev/null || { echo "Missing $1. $2" >&2; exit 1; }
}

case "$(uname -s)" in
  Darwin) xcode-select -p >/dev/null 2>&1 || {
    echo "Install the Command Line Tools with xcode-select --install and try again." >&2
    exit 1
  } ;;
  Linux)
    require clang "Install clang and lld with your package manager."
    require ld.lld "Install lld with your package manager." ;;
esac
for tool in git curl tar; do require "$tool" "Install $tool and try again."; done
command -v sha256sum >/dev/null || require shasum "Install sha256sum or shasum."

echo "==> Installing the pinned Blood compiler"
scripts/install-blood.sh
export PATH="$PWD/.toolchain/blood:$PATH"
echo "==> Fetching Cabal dependencies"
blood pkg fetch

# Only replace a working CLI once its replacement can run a game.
mkdir -p build
stage="$(mktemp -d build/install.XXXXXX)"
trap 'rm -rf "$stage"' EXIT
echo "==> Building Cabal (2 minutes on a fast computer, 5 to 10 with four cores)"
blood build cabal_cli.main --release --lto full -o "$stage/cabal_cli"
echo "==> Testing Orb Run without a display"
"$stage/cabal_cli" test --project examples/orb_run
mv -f "$stage/cabal_cli" "$binary"
if [[ ! -L cabal ]]; then ln -s "$binary" cabal; fi

echo "Cabal is ready in $PWD"
echo "  ./cabal --help"
echo "  ./cabal run load_bearing.game.json --project examples/load_bearing --ticks 60"
echo "  ./cabal play load_bearing.game.json --project examples/load_bearing --http 7777   # the demo, in a window"
if command -v python3 >/dev/null; then echo "  python3 examples/load_bearing/challenge.py"; fi
