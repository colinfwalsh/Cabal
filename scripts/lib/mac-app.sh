# shellcheck shell=bash
# Shared steps of the macOS `.app` build scripts. Source it from bash; it is not run on its own.
#
# Environment:
#   OUT_DIR              where to put the bundle (default: dist, relative to the repository root)
#   BLOOD                the blood executable (default: from PATH, then $HOME/.blood/bin/blood)
#   CABAL_SIGN_IDENTITY  codesign identity (default: "-", an ad-hoc signature for this Mac only);
#                        any other value also turns on the hardened runtime

die() {
    echo "error: $*" >&2
    exit 1
}

# Sets BLOOD to a working blood executable and prints its version.
find_blood() {
    if [[ -n "${BLOOD:-}" ]]; then
        BLOOD="$(command -v "$BLOOD")" || die "BLOOD is set, but it is not an executable"
    elif command -v blood >/dev/null 2>&1; then
        BLOOD="$(command -v blood)"
    elif [[ -x "$HOME/.blood/bin/blood" ]]; then
        BLOOD="$HOME/.blood/bin/blood"
    else
        die "blood not found: put it on PATH, install it in $HOME/.blood/bin, or set BLOOD to its path"
    fi
    local version
    version="$("$BLOOD" --version)" || die "$BLOOD --version failed"
    echo "==> Using $version ($BLOOD)"
}

# app_version PACKAGE: prints the version that `version()` in the package's state.blood returns, the
# only place it is written down.
app_version() {
    local source="$REPO_ROOT/apps/$1/src/state.blood" version
    version="$(sed -n '/^pub fn version() -> str {$/,/^}$/s/^ *"\(.*\)"$/\1/p' "$source")"
    [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "no x.y.z version found in $source (got '$version')"
    echo "$version"
}

# begin_app NAME: sets APP_DIR, MACOS_DIR and RESOURCES_DIR for an empty NAME.app, deleting any old one
# so that no stale file ends up in the new bundle.
begin_app() {
    local out="${OUT_DIR:-dist}"
    [[ "$out" = /* ]] || out="$REPO_ROOT/$out"
    APP_DIR="$out/$1.app"
    MACOS_DIR="$APP_DIR/Contents/MacOS"
    RESOURCES_DIR="$APP_DIR/Contents/Resources"
    rm -rf "$APP_DIR"
    mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"
}

# build_executable ENTRY NAME: builds ENTRY as the bundle's main executable.
build_executable() {
    echo "==> Building native macOS Metal binary ($1)..."
    (cd "$REPO_ROOT" && "$BLOOD" build "$1" --release --lto full -o "$MACOS_DIR/$2")
    chmod 0755 "$MACOS_DIR/$2"
    [[ "$(file -b "$MACOS_DIR/$2")" == Mach-O*executable* ]] || die "$MACOS_DIR/$2 is not a Mach-O executable"
}

# add_icon PNG: adds PNG as Resources/icon.png and, when the tools allow it, as AppIcon.icns.
add_icon() {
    local source="$1" work iconset size
    [[ -f "$source" ]] || die "missing icon image: $source"
    cp "$source" "$RESOURCES_DIR/icon.png"
    work="$(mktemp -d)"
    iconset="$work/AppIcon.iconset"
    mkdir "$iconset"
    for size in 16 32 128 256 512; do
        if ! sips -z "$size" "$size" "$source" --out "$iconset/icon_${size}x${size}.png" >/dev/null 2>&1 ||
            ! sips -z "$((size * 2))" "$((size * 2))" "$source" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null 2>&1; then
            break
        fi
    done
    if ! iconutil -c icns "$iconset" -o "$RESOURCES_DIR/AppIcon.icns" >/dev/null 2>&1; then
        echo "note: could not generate AppIcon.icns (kept Resources/icon.png)"
    fi
    rm -rf "$work"
}

# write_info_plist EXECUTABLE BUNDLE_ID NAME DISPLAY_NAME VERSION
write_info_plist() {
    local plist="$APP_DIR/Contents/Info.plist" icon=""
    if [[ -f "$RESOURCES_DIR/AppIcon.icns" ]]; then
        icon="    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
"
    fi
    cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleDisplayName</key>
    <string>$4</string>
    <key>CFBundleExecutable</key>
    <string>$1</string>
    <key>CFBundleIdentifier</key>
    <string>$2</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>$3</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>$5</string>
    <key>CFBundleVersion</key>
    <string>$5</string>
${icon}    <key>LSMinimumSystemVersion</key>
    <string>15.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
PLIST
    plutil -lint "$plist"
}

# sign_app: signs the finished bundle and checks the signature. Nothing may change in it afterwards.
sign_app() {
    local identity="${CABAL_SIGN_IDENTITY:--}"
    local options=(--force --sign "$identity")
    if [[ "$identity" == "-" ]]; then
        echo "==> Signing ad hoc (set CABAL_SIGN_IDENTITY to use a real identity)..."
    else
        echo "==> Signing with the hardened runtime as $identity..."
        options+=(--options runtime)
    fi
    # codesign rejects a bundle whose files carry Finder attributes.
    xattr -cr "$APP_DIR"
    codesign "${options[@]}" "$APP_DIR"
    codesign --verify --deep --strict --verbose=2 "$APP_DIR"
}

finish_app() {
    echo ""
    echo "Built macOS app bundle: $APP_DIR"
    echo "Launch with: open \"$APP_DIR\""
}
