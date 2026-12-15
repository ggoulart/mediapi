#!/bin/bash
# Removes mediapi: the user-level part (scripts/uninstall-user.sh) and what install.sh put in the
# system (Chromium policy, Wi-Fi and log settings, the XGIMI's display settings).
# Run it on the Pi, as the desktop's user (it asks for sudo). Afterwards: reboot, and
# delete ~/mediapi if you like.
#   --purge   also remove your settings (~/.config/mediapi)
# NordVPN/Mullvad and Chromium stay installed (sudo apt purge nordvpn to remove NordVPN).
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" != 0 ] || { echo "Run it as the desktop's user, not as root: it asks for sudo itself."; exit 1; }

step() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }

step "User files and services"
./scripts/uninstall-user.sh "$@"

step "System settings"
sudo rm -f /etc/chromium/policies/managed/mediapi.json \
  /etc/NetworkManager/conf.d/wifi-powersave-off.conf \
  /etc/systemd/journald.conf.d/mediapi-persistent.conf
sudo systemctl restart systemd-journald

CMD=/boot/firmware/cmdline.txt
if [ -e /etc/initramfs-tools/hooks/edid-xgimi ] || grep -q "edid/xgimi.bin" "$CMD" 2>/dev/null; then
  step "XGIMI display settings"
  sudo sed -i 's| drm.edid_firmware=HDMI-A-1:edid/xgimi.bin video=HDMI-A-1:1920x1080@60D||' "$CMD"
  sudo rm -f /usr/lib/firmware/edid/xgimi.bin /etc/initramfs-tools/hooks/edid-xgimi
  sudo update-initramfs -u
fi

step "Done"
echo "Reboot the Pi (sudo reboot) to finish. ~/mediapi can be deleted."
