#!/bin/bash
# Removes autostart and brings the desktop back.  Usage: sudo bash uninstall.sh
systemctl disable --now handtool.service
rm -f /etc/systemd/system/handtool.service
systemctl daemon-reload
systemctl set-default graphical.target
systemctl start getty@tty1.service
echo "Removed. Reboot with: sudo reboot"
