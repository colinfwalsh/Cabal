#!/usr/bin/env bash
set -euo pipefail

# Compiles the Metal shaders with Apple's compiler. No graphics processor takes part, so a machine without one can
# do it, and a mistake in a shader is found before the text ever gets near a GPU.
#
#   scripts/check_shaders.sh build/cabal_bench
#
# Without a Metal compiler it says so and passes, except with NEED_METAL=1, as in CI.

BENCH="${1:?usage: scripts/check_shaders.sh build/cabal_bench}"
TEXT="$(dirname "$BENCH")/shaders.metal"

if ! xcrun metal --version >/dev/null 2>&1; then
  echo "no Metal compiler here, so the shaders weren't compiled (it comes with xcodebuild -downloadComponent MetalToolchain)"
  [ -z "${NEED_METAL:-}" ]
  exit
fi

"$BENCH" shaders >"$TEXT"
# The language version is the one in pkg/cabal_metal/native/metal4_mac.m.
xcrun -sdk macosx metal -std=metal3.2 -Wall -Werror -Wno-unused-function -Wno-unused-variable -Wno-unused-const-variable \
  -c "$TEXT" -o "${TEXT%.metal}.air"
echo "$(grep -cE '^(vertex|fragment|kernel) ' "$TEXT") shaders compile"
