#!/usr/bin/env bash
# Aniket Universal Typer — Linux Permissions Setup Script
# Grants logged-in user permissions to /dev/uinput for Wayland and X11 virtual keyboard/mouse.

set -e

echo "=== Aniket Universal Typer: Linux Permissions Setup ==="

# Check for root/sudo
if [ "$EUID" -ne 0 ]; then
    echo "This script must be run with sudo to configure udev rules and modules."
    echo "Usage: sudo ./setup_permissions.sh"
    exit 1
fi

# 1. Load uinput kernel module
echo "[1/3] Loading uinput kernel module..."
modprobe uinput || true

# 2. Add udev rule for uaccess (allows logged in desktop users to access uinput without sudo)
echo "[2/3] Installing udev rule /etc/udev/rules.d/99-universaltyper-uinput.rules..."
cat << 'EOF' > /etc/udev/rules.d/99-universaltyper-uinput.rules
# Allow logged-in desktop user access to /dev/uinput
KERNEL=="uinput", SUBSYSTEM=="misc", OPTIONS+="static_node=uinput", TAG+="uaccess", MODE="0660", GROUP="input"
EOF

# 3. Add current user to input group if user variable is present
REAL_USER=${SUDO_USER:-$USER}
if [ -n "$REAL_USER" ] && [ "$REAL_USER" != "root" ]; then
    echo "[3/3] Adding user '$REAL_USER' to 'input' group..."
    usermod -aG input "$REAL_USER" || true
fi

# Reload udev
udevadm control --reload-rules
udevadm trigger

echo "=== Permissions successfully configured! ==="
echo "You can now run receiver.py directly without sudo:"
echo "  python3 receiver.py"
