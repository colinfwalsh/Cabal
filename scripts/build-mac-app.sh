#!/usr/bin/env bash
set -euo pipefail

# Build a double-clickable native macOS Metal `.app` bundle for Cabal Arena: Loom Siege.
# See scripts/lib/mac-app.sh for the environment variables (OUT_DIR, BLOOD, CABAL_SIGN_IDENTITY).

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO_ROOT/scripts/lib/mac-app.sh"

find_blood
VERSION="$(app_version cabal_demo_mac)"
begin_app CabalDemo
build_executable cabal_demo_mac.main CabalDemo
add_icon "$REPO_ROOT/docs/assets/demo_render.png"
write_info_plist CabalDemo dev.cabal.arena "Cabal Arena" "Cabal Arena: Loom Siege" "$VERSION"
sign_app
finish_app
