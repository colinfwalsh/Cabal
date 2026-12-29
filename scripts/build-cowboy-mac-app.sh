#!/usr/bin/env bash
set -euo pipefail

# Build a double-clickable native macOS Metal `.app` bundle for High Noon Cabal
# (`apps/cabal_cowboy_mac`), with its Baku meshes in Resources/cowboy, where the app looks for them.
# See scripts/lib/mac-app.sh for the environment variables (OUT_DIR, BLOOD, CABAL_SIGN_IDENTITY).

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO_ROOT/scripts/lib/mac-app.sh"

[[ $# == 0 || ( $# == 1 && $1 == --audit-only ) ]] || die "usage: $0 [--audit-only]"
PACK=cowboy
ASSETS_SRC_DIR="$REPO_ROOT/assets/$PACK"
ICON_FILE=hero_cycles.png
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

# Check the same list we install, before begin_app removes the previous bundle.
python3 "$REPO_ROOT/scripts/audit_assets.py" -- "$PACK" "${GLB_FILES[@]}" "$ICON_FILE"
if [[ $# == 1 ]]; then
    exit 0
fi

find_blood
VERSION="$(app_version cabal_cowboy_mac)"
begin_app HighNoonCabal
build_executable cabal_cowboy_mac.main HighNoonCabal

echo "==> Bundling ${#GLB_FILES[@]} Baku meshes into Resources/cowboy..."
mkdir "$RESOURCES_DIR/cowboy"
for glb in "${GLB_FILES[@]}"; do
    install -m 0644 "$ASSETS_SRC_DIR/$glb" "$RESOURCES_DIR/cowboy/$glb"
done

install -m 0644 "$REPO_ROOT/LICENSE" "$RESOURCES_DIR/LICENSE"
add_icon "$ASSETS_SRC_DIR/$ICON_FILE"
write_info_plist HighNoonCabal dev.cabal.highnoon "High Noon Cabal" "High Noon Cabal" "$VERSION"
sign_app
finish_app
