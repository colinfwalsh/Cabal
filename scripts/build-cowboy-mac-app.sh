#!/usr/bin/env bash
set -euo pipefail

# Build a 100% self-contained, double-clickable native macOS Metal `.app` bundle
# for High Noon Cabal (`apps/cabal_cowboy_mac`).
# Override output directory via OUT_DIR (defaults to "dist").

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

export PATH="$HOME/.blood/bin:$PATH"

OUT_DIR="${OUT_DIR:-dist}"
if [[ "$OUT_DIR" = /* ]]; then
    APP_DIR="$OUT_DIR/HighNoonCabal.app"
else
    APP_DIR="$REPO_ROOT/$OUT_DIR/HighNoonCabal.app"
fi

CONTENTS_DIR="$APP_DIR/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
COWBOY_RES_DIR="$RESOURCES_DIR/cowboy"
BINARY_PATH="$MACOS_DIR/HighNoonCabalBin"
LAUNCHER_PATH="$MACOS_DIR/HighNoonCabal"
PLIST_PATH="$CONTENTS_DIR/Info.plist"
ICON_SRC="$REPO_ROOT/assets/cowboy/hero_cycles.png"
ASSETS_SRC_DIR="$REPO_ROOT/assets/cowboy"

mkdir -p "$MACOS_DIR" "$COWBOY_RES_DIR"

echo "==> Building native macOS Metal binary (cabal_cowboy_mac.main)..."
(
    cd "$REPO_ROOT"
    blood build cabal_cowboy_mac.main --release -o "$BINARY_PATH"
)
chmod +x "$BINARY_PATH"

cat > "$LAUNCHER_PATH" <<'LAUNCHEOF'
#!/bin/sh
set -eu
DIR="$(cd "$(dirname "$0")" && pwd)"
export CABAL_COWBOY_ASSETS="$DIR/../Resources/cowboy"
cd "$DIR/.."
exec "$DIR/HighNoonCabalBin" "$@"
LAUNCHEOF
chmod +x "$LAUNCHER_PATH"

echo "==> Bundling all 8 Baku/Blender 5.3 sculpted .glb meshes into Resources/cowboy/..."
GLB_FILES=(
    "whiskey_bottle.glb"
    "emerald_bottle.glb"
    "ruby_bottle.glb"
    "revolver.glb"
    "saloon_barrel.glb"
    "timber_fence.glb"
    "saguaro_cactus.glb"
    "desert_mesa.glb"
)
for glb in "${GLB_FILES[@]}"; do
    if [[ ! -f "$ASSETS_SRC_DIR/$glb" ]]; then
        echo "error: missing required GLB asset: $ASSETS_SRC_DIR/$glb" >&2
        exit 1
    fi
    cp "$ASSETS_SRC_DIR/$glb" "$COWBOY_RES_DIR/$glb"
    chmod 0644 "$COWBOY_RES_DIR/$glb"
done

ICON_PLIST_ENTRY=""
if [[ -f "$ICON_SRC" ]]; then
    cp "$ICON_SRC" "$RESOURCES_DIR/icon.png"
    if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
        TMP_ICON_DIR="$(mktemp -d)"
        ICONSET_DIR="$TMP_ICON_DIR/AppIcon.iconset"
        mkdir -p "$ICONSET_DIR"
        if sips -z 16 16     "$ICON_SRC" --out "$ICONSET_DIR/icon_16x16.png"      >/dev/null 2>&1 &&
           sips -z 32 32     "$ICON_SRC" --out "$ICONSET_DIR/icon_16x16@2x.png"   >/dev/null 2>&1 &&
           sips -z 32 32     "$ICON_SRC" --out "$ICONSET_DIR/icon_32x32.png"      >/dev/null 2>&1 &&
           sips -z 64 64     "$ICON_SRC" --out "$ICONSET_DIR/icon_32x32@2x.png"   >/dev/null 2>&1 &&
           sips -z 128 128   "$ICON_SRC" --out "$ICONSET_DIR/icon_128x128.png"    >/dev/null 2>&1 &&
           sips -z 256 256   "$ICON_SRC" --out "$ICONSET_DIR/icon_128x128@2x.png" >/dev/null 2>&1 &&
           sips -z 256 256   "$ICON_SRC" --out "$ICONSET_DIR/icon_256x256.png"    >/dev/null 2>&1 &&
           sips -z 512 512   "$ICON_SRC" --out "$ICONSET_DIR/icon_256x256@2x.png" >/dev/null 2>&1 &&
           sips -z 512 512   "$ICON_SRC" --out "$ICONSET_DIR/icon_512x512.png"    >/dev/null 2>&1 &&
           sips -z 1024 1024 "$ICON_SRC" --out "$ICONSET_DIR/icon_512x512@2x.png" >/dev/null 2>&1 &&
           iconutil -c icns "$ICONSET_DIR" -o "$RESOURCES_DIR/AppIcon.icns"       >/dev/null 2>&1; then
            ICON_PLIST_ENTRY="    <key>CFBundleIconFile</key>
    <string>AppIcon</string>"
        else
            echo "note: skipping AppIcon.icns generation (kept Resources/icon.png)"
        fi
        rm -rf "$TMP_ICON_DIR"
    fi
fi

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleDisplayName</key>
    <string>High Noon Cabal</string>
    <key>CFBundleExecutable</key>
    <string>HighNoonCabal</string>
    <key>CFBundleIdentifier</key>
    <string>dev.cabal.highnoon</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>High Noon Cabal</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>0.1.0</string>
    <key>CFBundleVersion</key>
    <string>1</string>
${ICON_PLIST_ENTRY}
    <key>LSMinimumSystemVersion</key>
    <string>15.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
EOF

if command -v plutil >/dev/null 2>&1; then
    plutil -lint "$PLIST_PATH"
fi

echo ""
echo "Built macOS app bundle: $APP_DIR"
echo "Bundled GLBs: $(ls -1 "$COWBOY_RES_DIR"/*.glb | wc -l | tr -d ' ') assets in $COWBOY_RES_DIR"
echo "Launch with: open \"$APP_DIR\""
