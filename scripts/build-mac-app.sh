#!/usr/bin/env bash
set -euo pipefail

# Build a double-clickable native macOS Metal `.app` bundle for Cabal Arena: Loom Siege.
# Override output directory via OUT_DIR (defaults to "dist").

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

export PATH="$HOME/.blood/bin:$PATH"

OUT_DIR="${OUT_DIR:-dist}"
if [[ "$OUT_DIR" = /* ]]; then
    APP_DIR="$OUT_DIR/CabalDemo.app"
else
    APP_DIR="$REPO_ROOT/$OUT_DIR/CabalDemo.app"
fi

CONTENTS_DIR="$APP_DIR/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
BINARY_PATH="$MACOS_DIR/CabalDemo"
PLIST_PATH="$CONTENTS_DIR/Info.plist"
ICON_SRC="$REPO_ROOT/docs/assets/demo_render.png"

mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

echo "==> Building native macOS Metal binary (cabal_demo_mac.main)..."
(
    cd "$REPO_ROOT"
    blood build cabal_demo_mac.main --release -o "$BINARY_PATH"
)
chmod +x "$BINARY_PATH"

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
    <string>Cabal Arena: Loom Siege</string>
    <key>CFBundleExecutable</key>
    <string>CabalDemo</string>
    <key>CFBundleIdentifier</key>
    <string>dev.cabal.arena</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>Cabal Arena</string>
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

echo ""
echo "Built macOS app bundle: $APP_DIR"
echo "Launch with: open \"$APP_DIR\""
