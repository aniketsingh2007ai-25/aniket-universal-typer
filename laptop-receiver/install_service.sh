#!/usr/bin/env bash
# Install Aniket Universal Typer Receiver as a systemd user service

set -e

SERVICE_DIR="$HOME/.config/systemd/user"
mkdir -p "$SERVICE_DIR"

RECEIVER_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/receiver.py"

cat << EOF > "$SERVICE_DIR/aniket-universal-typer.service"
[Unit]
Description=Aniket Universal Typer Receiver Service
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 $RECEIVER_PATH --pin 1234
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
echo "Service installed at $SERVICE_DIR/aniket-universal-typer.service"
echo "To start now:      systemctl --user start aniket-universal-typer"
echo "To enable on boot: systemctl --user enable aniket-universal-typer"
echo "To check status:   systemctl --user status aniket-universal-typer"
