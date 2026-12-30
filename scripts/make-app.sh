#!/bin/sh
# Build Godox.app: a self-contained app in ~/Applications.
#
# The bundle carries its own copy of the venv (installed non-editable, without dev
# packages), so it does NOT depend on this checkout: it keeps working after the
# checkout is moved or deleted. Rebuild it after pulling changes.
#
# Usage: scripts/make-app.sh [destination folder]   (default: ~/Applications)

set -eu

repo=$(cd "$(dirname "$0")/.." && pwd)
dest=${1:-"$HOME/Applications"}
app="$dest/Godox.app"

# A non-editable, dev-free install: the bundle must carry real files, not .pth
# links to this checkout.
cd "$repo"
uv sync --no-editable --no-dev --extra gui

# Finder icon: build an .icns from the video light PNG the window also uses for its Dock icon.
iconset=$(mktemp -d)/Godox.iconset
mkdir -p "$iconset"
png="$repo/src/godox_control/gui/icon.png"
for size in 16 32 128 256 512; do
    sips -z $size $size "$png" --out "$iconset/icon_${size}x${size}.png" >/dev/null
    sips -z $((size * 2)) $((size * 2)) "$png" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done

rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
iconutil -c icns "$iconset" -o "$app/Contents/Resources/Godox.icns"
rm -rf "$(dirname "$iconset")"

# The bundle carries its own copy of the venv: nothing in it points back at the checkout.
cp -a "$repo/.venv" "$app/Contents/Resources/venv"

# Nothing in the bundle may point back at the checkout: drop the bytecode caches, point the
# venv's own scripts at the bundle's Python, and make the activate scripts and direct_url.json
# about this bundle (not the checkout).
find "$app/Contents/Resources/venv" -name "__pycache__" -type d -prune -exec rm -rf {} +
find "$app/Contents/Resources/venv/bin" -maxdepth 1 -name "activate*" | while read -r script; do
    sed -i '' "s|$repo/.venv|$app/Contents/Resources/venv|g" "$script"
done
find "$app/Contents/Resources/venv/lib" -name "direct_url.json" | while read -r f; do
    sed -i '' "s|\"url\":\"[^\"]*\"|\"url\":\"https://github.com/bimargulies/godox-control\"|" "$f"
done
find "$app/Contents/Resources/venv/bin" -maxdepth 1 -type f | while read -r script; do
    if head -n 1 "$script" | grep -q '^#!'; then
        tail -n +2 "$script" > "$script.tmp"
        printf '#!%s\n' "$app/Contents/Resources/venv/bin/python" > "$script"
        cat "$script.tmp" >> "$script"
        rm "$script.tmp"
    fi
done

# The launcher replaces itself with the bundled Python (exec), so the window runs as this
# app: one Dock icon, and macOS asks about Bluetooth for "Godox" instead of a terminal.
# The launcher lives in the bundle and refers to the bundle by its own path, so it does
# not need the checkout either.
cat > "$app/Contents/MacOS/godox" <<'LAUNCHER'
#!/bin/sh
here=$(cd "$(dirname "$0")" && pwd)
log="$HOME/Library/Logs/godox.log"
echo "--- $(date) starting" >> "$log"
exec "$here/../Resources/venv/bin/python" -c "from godox_control.gui import main; main()" >> "$log" 2>&1
LAUNCHER
chmod +x "$app/Contents/MacOS/godox"

# NSBluetoothAlwaysUsageDescription is required: without it macOS kills the app when it uses Bluetooth.
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>Godox</string>
    <key>CFBundleDisplayName</key>
    <string>Godox</string>
    <key>CFBundleIdentifier</key>
    <string>io.github.bimargulies.godox-control</string>
    <key>CFBundleExecutable</key>
    <string>godox</string>
    <key>CFBundleIconFile</key>
    <string>Godox</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleVersion</key>
    <string>0.1.0</string>
    <key>CFBundleShortVersionString</key>
    <string>0.1.0</string>
    <key>LSMinimumSystemVersion</key>
    <string>13.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSBluetoothAlwaysUsageDescription</key>
    <string>Godox uses Bluetooth to control your Godox LE300Bi light.</string>
</dict>
</plist>
PLIST

# Ad-hoc signature: enough for an app built on this Mac (it is not quarantined, so Gatekeeper does not check it).
codesign --force --sign - "$app"

# Tell Finder and Launchpad about it.
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$app" || true

echo "Built $app"
echo "Errors go to ~/Library/Logs/godox.log"
