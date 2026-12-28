#!/bin/bash
# Installs or updates UNHINGED.EXE for the current macOS user. No sudo needed.
#   ./install-mac.sh [--ai]        install or update (config and data are kept)
#   ./install-mac.sh --uninstall   remove the program, keep config and data
set -euo pipefail

HOME_DIR="$HOME/.local/share/unhinged" APP="$HOME/Applications/UNHINGED.app"
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BIN="$HOME_DIR/venv/bin/unhinged" EXTRA=""

[[ $(uname) == Darwin ]] || { echo "This is the Mac installer. On Linux use install.sh."; exit 1; }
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

mkdir -p "$HOME_DIR" "$APP/Contents/MacOS"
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
<key>LSUIElement</key><true/>
<key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>
</dict></plist>
P
cat > "$APP/Contents/MacOS/unhinged" <<'W'
#!/bin/bash
DIR="$HOME/.local/share/unhinged"
if ! ERR=$("$DIR/venv/bin/unhinged" -c "$DIR/config.toml" open 2>&1); then
  osascript -e 'on run argv' -e 'display alert "UNHINGED could not start" message (item 1 of argv)' -e 'end run' "$ERR"
fi
W
chmod 755 "$APP/Contents/MacOS/unhinged"
echo "Installed: $APP"
