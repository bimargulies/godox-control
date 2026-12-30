#!/bin/sh
# Build Godox.app: a small launcher that opens the window from Finder or the Dock.
#
# The app runs the code in this checkout, so build it on each Mac, after `uv sync --extra gui`,
# and rebuild it if you move the checkout.
#
# Usage: scripts/make-app.sh [destination folder]   (default: ~/Applications)

set -eu

repo=$(cd "$(dirname "$0")/.." && pwd)
dest=${1:-"$HOME/Applications"}
app="$dest/Godox.app"
python="$repo/.venv/bin/python"

if ! "$python" -c "import godox_control.gui, PySide6, qasync" 2>/dev/null; then
    echo "The GUI is not installed in $repo/.venv. Run: uv sync --extra gui" >&2
    exit 1
fi

mkdir -p "$dest"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"

# Finder icon: build an .icns from the light PNG the window also uses for its Dock icon.
iconset=$(mktemp -d)/Godox.iconset
mkdir -p "$iconset"
png="$repo/src/godox_control/gui/icon.png"
for size in 16 32 128 256 512; do
    sips -z $size $size "$png" --out "$iconset/icon_${size}x${size}.png" >/dev/null
    sips -z $((size * 2)) $((size * 2)) "$png" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$app/Contents/Resources/Godox.icns"
rm -rf "$(dirname "$iconset")"

# The launcher replaces itself with Python (exec), so the window runs as this app: one Dock icon,
# and macOS asks about Bluetooth for "Godox" instead of a terminal.
cat > "$app/Contents/MacOS/godox" <<LAUNCHER
#!/bin/sh
log="\$HOME/Library/Logs/godox.log"
echo "--- \$(date) starting" >> "\$log"
cd "$repo"
exec "$python" -c "from godox_control.gui import main; main()" >> "\$log" 2>&1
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
