#!/usr/bin/env bash
# Setup udev rule for uinput on Ubuntu Linux

set -e

echo "Configuring Linux /dev/uinput permissions..."

if [ "$EUID" -ne 0 ]; then
    echo "Elevating with sudo..."
    exec sudo bash "$0" "$@"
fi

modprobe uinput || true

cat << 'EOF' > /etc/udev/rules.d/99-universaltyper-uinput.rules
# Aniket Universal Typer — Allow desktop user to simulate keyboard and mouse
KERNEL=="uinput", SUBSYSTEM=="misc", OPTIONS+="static_node=uinput", TAG+="uaccess", MODE="0660", GROUP="input"
EOF

TARGET_USER="${SUDO_USER:-$USER}"
if [ -n "$TARGET_USER" ] && [ "$TARGET_USER" != "root" ]; then
    usermod -aG input "$TARGET_USER" || true
fi

udevadm control --reload-rules
udevadm trigger

echo "Linux uinput permissions successfully configured for $TARGET_USER."
echo "You can now start receiver.py without sudo."
