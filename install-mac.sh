#!/bin/bash
# Installs or updates UNHINGED.EXE for the current macOS user. No sudo needed.
#   ./install-mac.sh [--ai]        install or update (config and data are kept)
#   ./install-mac.sh --uninstall   remove the program, keep config and data
set -euo pipefail

HOME_DIR="$HOME/.local/share/unhinged" APP="$HOME/Applications/UNHINGED.app"
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BIN="$HOME_DIR/venv/bin/unhinged" EXTRA=""

[[ $(uname) == Darwin ]] || { echo "This is the Mac installer. On Linux use install.sh."; exit 1; }
pkill -f "^$APP/Contents/MacOS/unhinged" || true
[[ -x $BIN ]] && "$BIN" -c "$HOME_DIR/config.toml" stop

case "${1:-}" in
  --uninstall)
    rm -rf "$APP" "$HOME_DIR/venv"
    echo "Removed. Config and data are still in $HOME_DIR."
    exit 0 ;;
  --ai) EXTRA="[ai]" ;;
  "") ;;
  *) echo "Unknown option: $1"; exit 1 ;;
esac

python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
  || { echo "Python 3.11 or newer is required: https://www.python.org/downloads/"; exit 1; }

xcrun --find swiftc >/dev/null 2>&1 || { echo "Apple's command line tools are required: xcode-select --install"; exit 1; }

mkdir -p "$HOME_DIR" "$APP/Contents/MacOS" "$APP/Contents/Resources"
[[ -x $HOME_DIR/venv/bin/python ]] || python3 -m venv "$HOME_DIR/venv"
"$HOME_DIR/venv/bin/pip" install --quiet --disable-pip-version-check --upgrade "$HERE$EXTRA"
[[ -f $HOME_DIR/config.toml ]] || "$BIN" -c "$HOME_DIR/config.toml" init

cat > "$APP/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>UNHINGED</string>
<key>CFBundleIdentifier</key><string>local.unhinged.meshcore</string>
<key>CFBundleExecutable</key><string>unhinged</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0.0</string>
<key>CFBundleIconFile</key><string>icon</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
P
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
swiftc -O "$HERE/mac/UNHINGED.swift" -o "$APP/Contents/MacOS/unhinged"
"$APP/Contents/MacOS/unhinged" --icon "$BUILD/icon.png"
mkdir "$BUILD/icon.iconset"
for size in 16 32 128 256 512; do
  sips -z $size $size "$BUILD/icon.png" --out "$BUILD/icon.iconset/icon_${size}x${size}.png" >/dev/null
  sips -z $((size * 2)) $((size * 2)) "$BUILD/icon.png" --out "$BUILD/icon.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$BUILD/icon.iconset" -o "$APP/Contents/Resources/icon.icns"
codesign --force --sign - "$APP" 2>/dev/null
touch "$APP"
echo "Installed: $APP"
