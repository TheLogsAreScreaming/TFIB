#!/usr/bin/env bash
# Installs or updates UNHINGED.EXE as a systemd service on Raspberry Pi OS / Debian / Ubuntu.
#   sudo ./install.sh              install or update (your config and data are kept)
#   sudo ./install.sh --ai         also install the optional AI package
#   sudo ./install.sh --uninstall  remove the program, keep config and data
set -euo pipefail

APP=/opt/unhinged ETC=/etc/unhinged UNIT=/etc/systemd/system/unhinged.service
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
EXTRA=""

[[ $EUID -eq 0 ]] || { echo "Run with sudo."; exit 1; }
command -v systemctl >/dev/null || { echo "This installer needs systemd. See README for running by hand."; exit 1; }

case "${1:-}" in
  --uninstall)
    systemctl disable --now unhinged 2>/dev/null || true
    rm -f "$UNIT" /usr/local/bin/unhinged
    rm -rf "$APP"
    systemctl daemon-reload
    echo "Removed. Config is still in $ETC and data in /var/lib/unhinged."
    exit 0 ;;
  --ai) EXTRA="[ai]" ;;
  "") ;;
  *) echo "Unknown option: $1"; exit 1 ;;
esac

if ! python3 -c 'import ensurepip, venv' 2>/dev/null; then
  apt-get update && apt-get install -y python3-venv
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
  || { echo "Python 3.11 or newer is required (Raspberry Pi OS Bookworm or later)."; exit 1; }

id unhinged &>/dev/null || useradd --system --home-dir /var/lib/unhinged --shell /usr/sbin/nologin unhinged
usermod -aG dialout unhinged

install -d -m 755 "$APP"
[[ -x $APP/venv/bin/python ]] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install --quiet --upgrade "$HERE$EXTRA"

install -d -m 750 -g unhinged "$ETC"
if [[ ! -f $ETC/config.toml ]]; then
  install -m 640 -g unhinged "$HERE/unhinged/config.example.toml" "$ETC/config.toml"
fi
install -d -m 750 -o unhinged -g unhinged /var/lib/unhinged

# `sudo unhinged ...` runs as the service user with the service's config
cat > /usr/local/bin/unhinged <<'W'
#!/bin/sh
[ "$(id -u)" -eq 0 ] || { echo "Use: sudo unhinged $*"; exit 1; }
cd /var/lib/unhinged
exec runuser -u unhinged -- env UNHINGED_HOME=/var/lib/unhinged UNHINGED_CONFIG=/etc/unhinged/config.toml \
  /opt/unhinged/venv/bin/unhinged "$@"
W
chmod 755 /usr/local/bin/unhinged

install -m 644 "$HERE/deploy/unhinged.service" "$UNIT"
systemctl daemon-reload
systemctl enable unhinged
systemctl restart unhinged

echo
echo "Installed, and running as a DRY RUN: it listens and logs, but transmits nothing."
echo "  Config:   sudo nano $ETC/config.toml   then: sudo systemctl restart unhinged"
echo "  Log:      journalctl -u unhinged -f"
echo "  Panel:    sudo unhinged panel-url"
