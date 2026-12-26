#!/usr/bin/env bash
set -euo pipefail

# Compiles the Metal shaders with Apple's compiler. No graphics processor takes part, so a machine without one can
# do it, and a mistake in a shader is found before the text ever gets near a GPU.
#
#   scripts/check_shaders.sh build/cabal_bench
#
# Without a Metal compiler clang++ reads them instead, with scripts/lib/metal_stand_in.h in the place of Metal's library.
# That finds wrong names, types, arguments, address spaces and lengths of rows, but not everything that Apple's compiler
# would refuse, so with NEED_METAL=1, as in CI, it doesn't pass.

BENCH="${1:?usage: scripts/check_shaders.sh build/cabal_bench}"
TEXT="$(dirname "$BENCH")/shaders.metal"

STAND_IN="$(cd "$(dirname "$0")" && pwd)/lib/metal_stand_in.h"

read_as_cpp() {
  sed -E 's/^(#include <metal_stdlib>|using namespace metal;)//' "$TEXT" |
    clang++ -x c++ -std=c++20 -fsyntax-only -ferror-limit=100 -include "$STAND_IN" "$@" -Xclang -cl-single-precision-constant \
      -Wno-everything - 2>&1 | grep 'error: ' || true
}

"$BENCH" shaders >"$TEXT"

if ! xcrun metal --version >/dev/null 2>&1; then
  echo "no Metal compiler here, so the shaders weren't compiled (it comes with xcodebuild -downloadComponent MetalToolchain)"
  if command -v clang++ >/dev/null; then
    WRONG="$(read_as_cpp)"
    if [ -z "$WRONG" ]; then
      # C++ can't copy a structure out of another address space or into one, and Metal can, so the second reading leaves
      # that out, in the words of clang 21 and of clang 18. The first one finds what is really missing.
      WRONG="$(read_as_cpp -DWITH_ADDRESS_SPACES |
        grep -vE "no matching constructor for initialization|no viable conversion from '(device|constant) |no viable overloaded '='" || true)"
    fi
    if [ -n "$WRONG" ]; then
      echo "$WRONG"
      exit 1
    fi
    echo "clang++ read their text with a stand-in for Metal's library and found nothing wrong"
  fi
  [ -z "${NEED_METAL:-}" ]
  exit
fi

# The language version is the one in pkg/cabal_metal/native/metal4_mac.m.
xcrun -sdk macosx metal -std=metal3.2 -Wall -Werror -Wno-unused-function -Wno-unused-variable -Wno-unused-const-variable \
  -c "$TEXT" -o "${TEXT%.metal}.air"
echo "$(grep -cE '^(vertex|fragment|kernel) ' "$TEXT") shaders compile"
