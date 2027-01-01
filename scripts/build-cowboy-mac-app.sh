#!/usr/bin/env bash
set -euo pipefail

# Build a double-clickable native macOS Metal `.app` bundle for High Noon Cabal
# (`apps/cabal_cowboy_mac`), with its Baku meshes in Resources/cowboy, where the app looks for them.
# See scripts/lib/mac-app.sh for the environment variables (OUT_DIR, BLOOD, CABAL_SIGN_IDENTITY).

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO_ROOT/scripts/lib/mac-app.sh"

ASSETS_SRC_DIR="$REPO_ROOT/assets/cowboy"
GLB_FILES=(
    whiskey_bottle.glb
    emerald_bottle.glb
    ruby_bottle.glb
    revolver.glb
    saloon_barrel.glb
    timber_fence.glb
    saguaro_cactus.glb
    desert_mesa.glb
)

find_blood
VERSION="$(app_version cabal_cowboy_mac)"
for glb in "${GLB_FILES[@]}"; do
    [[ -f "$ASSETS_SRC_DIR/$glb" ]] || die "missing required GLB asset: $ASSETS_SRC_DIR/$glb"
done

begin_app HighNoonCabal
build_executable cabal_cowboy_mac.main HighNoonCabal

echo "==> Bundling ${#GLB_FILES[@]} Baku meshes into Resources/cowboy..."
mkdir "$RESOURCES_DIR/cowboy"
for glb in "${GLB_FILES[@]}"; do
    install -m 0644 "$ASSETS_SRC_DIR/$glb" "$RESOURCES_DIR/cowboy/$glb"
done

add_icon "$ASSETS_SRC_DIR/hero_cycles.png"
write_info_plist HighNoonCabal dev.cabal.highnoon "High Noon Cabal" "High Noon Cabal" "$VERSION"
sign_app
finish_app
