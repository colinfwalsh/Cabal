#!/usr/bin/env bash
set -euo pipefail

# The checks a change must pass, in the order that finds a problem soonest. CI runs the same script.
#
#   scripts/check.sh                  everything
#   scripts/check.sh types tests      only these steps: fetch, types, lint, tests, build, shaders, smoke, same, replay, fuzz
#
# CI splits `tests` into `packages` (assets and pkg/) and `applications` (apps/).
# `shaders` compiles the Metal shaders without a graphics processor, where Apple's compiler is installed.
# `same` checks that this machine computes the same game as every other one, bit for bit.
# `replay` checks the shot 4 camera, every tick of a three-minute shift with five thread counts, and that a recorded
# shift ends the same when small pictures are prepared for it. No graphics processor draws them.
#
#   JOBS=4          test packages at once
#   FUZZ_SECONDS=40 time for random calls; damaged files get half as much on top
#   FUZZ_SEED=1     another seed covers other calls
#   LTO=full        link-time optimization of the programs, as in ./install.sh; with off the builds take about a third of the time

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if ! command -v blood >/dev/null; then
  export PATH="$ROOT/.toolchain/blood:$HOME/.blood/bin:$PATH"
fi
command -v blood >/dev/null || { echo "Blood isn't installed: run scripts/install-blood.sh" >&2; exit 1; }

OUT="$ROOT/build"
LOGS="$OUT/logs"
mkdir -p "$LOGS"
STEPS=("$@")
[ ${#STEPS[@]} -gt 0 ] || STEPS=(fetch types lint tests build shaders smoke same replay fuzz)

# The Mac apps link against AppKit and Metal.
APPS=(cabal_cli cabal_bench cabal_voxel_bench cabal_sound_bench cabal_ui_bench cabal_demo_web cabal_cowboy_web)
[ "$(uname -s)" = Darwin ] && APPS+=(cabal_studio cabal_demo_mac cabal_cowboy_mac)

# On a new machine the packages in package.lock aren't there yet.
fetch() { blood pkg fetch; }

types() { blood check; }

lint() {
  blood lint >"$LOGS/lint.log" 2>&1 || { cat "$LOGS/lint.log"; return 1; }
  if grep -E "(warning|error) lint" "$LOGS/lint.log"; then return 1; fi
  python3 scripts/file_types.py
}

test_package() {
  local name
  name="$(basename "$1")"
  if blood test "$1" >"$LOGS/test-$name.log" 2>&1; then
    echo "ok      $name: $(tail -1 "$LOGS/test-$name.log")"
  else
    echo "FAILED  $name"
    tail -60 "$LOGS/test-$name.log"
    return 1
  fi
}

test_scripts() {
  python3 -m unittest discover -s examples/load_bearing -p 'test_*.py'
  scripts/build-cowboy-mac-app.sh --audit-only
  python3 scripts/test_audit_assets.py
  python3 scripts/audit_load_bearing.py
  python3 scripts/test_audit_load_bearing.py
  python3 scripts/test_load_bearing_seams.py
  python3 scripts/check_cowboy_meshes.py
  python3 scripts/test_cowboy_meshes.py
  python3 scripts/test_compare_physics.py
  python3 scripts/test_rewind.py
  python3 scripts/test_gpu_runs.py
  python3 scripts/test_check_demo.py
  python3 scripts/test_voxel_rooms.py
}

run_tests() {
  # After a clean build the first Blood test initializes the workspace selection.
  # Concurrent first requests supersede each other before any tests run.
  test_package "$1"
  shift
  if (( $# == 0 )); then return; fi
  export LOGS
  export -f test_package
  # shellcheck disable=SC2016
  printf '%s\n' "$@" | xargs -n 1 -P "${JOBS:-4}" bash -c 'test_package "$0"'
}

packages() {
  test_scripts
  run_tests pkg/*/
}

applications() { run_tests apps/*/; }

tests() {
  test_scripts
  run_tests pkg/*/ apps/*/
}

# One at a time: builds in one workspace cancel each other.
build() {
  local app
  for app in "${APPS[@]}"; do
    echo "$app"
    blood build "$app.main" --release --lto "${LTO:-full}" -o "$OUT/$app" >"$LOGS/build-$app.log" 2>&1 || { tail -40 "$LOGS/build-$app.log"; return 1; }
  done
}

need_cli() { [ -x "$OUT/cabal_cli" ] || { echo "build/cabal_cli is missing: run scripts/check.sh build" >&2; return 1; }; }

shaders() { scripts/check_shaders.sh "$OUT/cabal_bench"; }

# All but the first and the last compare shaders with the software renderer, without a GPU.
smoke() {
  need_cli && python3 scripts/smoke_test.py "$OUT/cabal_cli" && python3 scripts/check_unknown_fields.py "$OUT/cabal_cli" &&
    python3 scripts/check_proof.py "$OUT/cabal_cli" --runs 1 &&
    python3 scripts/check_interface_shader.py "$OUT/cabal_ui_bench" &&
    python3 scripts/check_texture_shader.py "$OUT/cabal_bench" && python3 scripts/check_skin_shader.py "$OUT/cabal_bench" &&
    python3 scripts/check_air_shader.py "$OUT/cabal_bench" && python3 scripts/check_chip_shader.py "$OUT/cabal_bench" &&
    python3 scripts/check_ray_shader.py "$OUT/cabal_bench" && python3 scripts/check_light_shader.py "$OUT/cabal_bench" &&
    python3 scripts/check_cell_shader.py "$OUT/cabal_bench" && python3 scripts/check_probe_shader.py "$OUT/cabal_bench" &&
    python3 scripts/check_mirror_shader.py "$OUT/cabal_bench" && python3 scripts/check_light_frame.py "$OUT/cabal_bench" &&
    python3 scripts/check_ground_shader.py "$OUT/cabal_bench" && python3 scripts/check_collapse_sound.py "$OUT/cabal_cli"
}

# The number of threads must not change a bit, nor must saving and loading.
same() {
  need_cli
  python3 scripts/check_determinism.py "$OUT/cabal_cli" --threads 1
  python3 scripts/check_determinism.py "$OUT/cabal_cli" --threads 8
  python3 scripts/check_saves.py "$OUT/cabal_cli"
}

replay() {
  need_cli
  python3 scripts/check_demo_posts.py "$OUT/cabal_cli"
  python3 scripts/check_demo_replay.py "$OUT/cabal_cli"
  python3 scripts/check_demo_pictures.py "$OUT/cabal_cli"
}

fuzz() {
  need_cli
  local given=("$OUT/cabal_cli" --out "$OUT/fuzz" --workers "${JOBS:-4}" --seed "${FUZZ_SEED:-1}")
  python3 scripts/fuzz_engine.py "${given[@]}" --seconds "${FUZZ_SECONDS:-40}"
  python3 scripts/fuzz_files.py "${given[@]}" --seconds $((${FUZZ_SECONDS:-40} / 2))
}

for step in "${STEPS[@]}"; do
  case "$step" in
    fetch | types | lint | tests | packages | applications | build | shaders | smoke | same | replay | fuzz) ;;
    *) echo "unknown step $step" >&2; exit 2 ;;
  esac
  echo "== $step"
  start=$SECONDS
  # Not `if ! "$step"`: that would switch off errexit inside the step.
  set +e
  (set -e; "$step")
  status=$?
  set -e
  [ $status -eq 0 ] || { echo "== $step FAILED"; exit 1; }
  echo "== $step ok ($((SECONDS - start)) s)"
done
