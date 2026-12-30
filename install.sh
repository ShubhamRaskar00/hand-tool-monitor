#!/bin/bash
# Installs packages and sets Hand Tool Monitor to start on boot.
# Usage: sudo bash install.sh
set -e

if [ "$EUID" -ne 0 ] || [ -z "$SUDO_USER" ] || [ "$SUDO_USER" = "root" ]; then
    echo "Run as your normal user with:  sudo bash install.sh"
    exit 1
fi

RUN_USER="$SUDO_USER"
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$RUN_HOME/hand-tool-monitor"

echo "== 1. Checking packages =="
PI5=no
grep -q "Raspberry Pi 5" /proc/device-tree/model 2>/dev/null && PI5=yes

if python3 -c "import pygame, cv2, serial, RPi.GPIO" 2>/dev/null &&
   { [ "$PI5" = no ] || dpkg -s python3-rpi-lgpio >/dev/null 2>&1; }; then
    echo "All packages are already installed. No internet needed."
else
    echo "Installing packages (needs internet)"
    apt-get update
    apt-get install -y python3-pygame python3-opencv python3-serial fonts-liberation
    if [ "$PI5" = yes ]; then
        apt-get install -y python3-rpi-lgpio
    elif ! python3 -c "import RPi.GPIO" 2>/dev/null; then
        apt-get install -y python3-rpi.gpio
    fi
fi

echo "== 2. Copying files to $APP =="
mkdir -p "$APP" "$RUN_HOME/media"
if [ "$SRC" != "$APP" ]; then
    cp "$SRC/hand-tool-monitor.py" "$APP/"
fi
cp -n "$SRC"/media/* "$RUN_HOME/media/" 2>/dev/null || true
chown -R "$RUN_USER": "$APP" "$RUN_HOME/media"

echo "== 3. Permissions =="
for g in video render input gpio dialout tty; do
    if getent group "$g" >/dev/null; then usermod -aG "$g" "$RUN_USER"; fi
done

echo "== 4. Autostart service =="
sed -e "s|__USER__|$RUN_USER|g" -e "s|__APP__|$APP|g" \
    "$SRC/handtool.service" > /etc/systemd/system/handtool.service
systemctl daemon-reload
systemctl enable handtool.service
# Boot to console: the desktop would otherwise hold the screen
systemctl set-default multi-user.target

echo
echo "Done. Media folder: $RUN_HOME/media"
echo "Now reboot:  sudo reboot"
