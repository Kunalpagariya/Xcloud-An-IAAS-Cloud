#!/bin/sh
# Run as the ordinary Ubuntu login user in a fresh SSH session.
set -eu
cd "$(dirname "$0")/.."
test "$(id -u)" != 0 || { echo "Use an unprivileged login"; exit 1; }
sudo apt-get update
sudo apt-get install -y podman uidmap slirp4netns fuse-overlayfs curl python3-venv
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
sh setup-client.sh
podman build -t localhost/xcloud-xfce:1 oracle
PYTHONPATH=. .venv/bin/python oracle/check.py
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/xcloud.service" <<UNIT
[Unit]
Description=Xcloud browser desktops

[Service]
WorkingDirectory=$PWD
Environment=XCLOUD_BACKEND=podman
ExecStart="$PWD/.venv/bin/python" "$PWD/server.py"
Restart=on-failure
RestartSec=5
Delegate=yes
UMask=0077

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
echo "Desktop test passed. Create an account before starting the service."
