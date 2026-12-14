#!/bin/bash
# Installs mediapi on a Raspberry Pi 5 running Raspberry Pi OS (Trixie, 64-bit, desktop/labwc).
# Run it on the Pi itself, as the graphical session's user (with sudo):
#   git clone <your copy of this repository> ~/mediapi && cd ~/mediapi && ./install.sh
# After that, updates arrive by themselves: mediapi-update.timer installs the newest release
# (update.sh) and installs the user-level part (install-user.sh). This script (sudo parts)
# only needs to run again when system/ changes.
# Options:
#   --no-nordvpn   don't install NordVPN (no VPN, or Mullvad: see VPN in mediapi.conf.example)
#   --no-edid      don't pin the projector EDID (use if it isn't the XGIMI)
set -euo pipefail
cd "$(dirname "$0")"

NORD=1; EDID=1
for a in "$@"; do
  case "$a" in
    --no-nordvpn) NORD=0 ;;
    --no-edid) EDID=0 ;;
    *) echo "unknown option: $a"; exit 1 ;;
  esac
done

step() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }

step "Packages"
sudo apt-get update
sudo apt-get install -y chromium libwidevinecdm0 wtype grim wob wlrctl wl-clipboard v4l-utils python3 curl

if [ "$NORD" = 1 ]; then
  step "NordVPN (official repository)"
  if ! command -v nordvpn >/dev/null; then
    sudo curl -fsSL https://repo.nordvpn.com/gpg/nordvpn_public.asc -o /etc/apt/trusted.gpg.d/nordvpn_public.asc
    echo "deb https://repo.nordvpn.com/deb/nordvpn/debian stable main" | sudo tee /etc/apt/sources.list.d/nordvpn-app.list >/dev/null
    sudo apt-get update
    sudo apt-get install -y nordvpn
  fi
  sudo usermod -aG nordvpn "$USER"
fi

if [ "$EDID" = 1 ]; then
  step "Projector EDID (avoids a black screen with a cursor)"
  sudo install -Dm644 system/xgimi-edid.bin /usr/lib/firmware/edid/xgimi.bin
  sudo install -Dm755 system/initramfs-hook-edid-xgimi /etc/initramfs-tools/hooks/edid-xgimi
  CMD=/boot/firmware/cmdline.txt
  if ! grep -q "drm.edid_firmware" "$CMD"; then
    sudo cp "$CMD" "$CMD.bak"
    sudo sed -i '1 s|$| drm.edid_firmware=HDMI-A-1:edid/xgimi.bin video=HDMI-A-1:1920x1080@60D|' "$CMD"
  fi
  sudo update-initramfs -u
fi

step "Wi-Fi power saving off (avoids latency spikes and packet loss)"
sudo install -Dm644 system/wifi-powersave-off.conf /etc/NetworkManager/conf.d/wifi-powersave-off.conf
sudo /usr/sbin/iw dev wlan0 set power_save off 2>/dev/null || true

step "Persistent logs (journalctl keeps history across reboots)"
sudo install -Dm644 system/journald-persistent.conf /etc/systemd/journald.conf.d/mediapi-persistent.conf
sudo mkdir -p /var/log/journal
sudo systemctl restart systemd-journald

step "Chromium policy (home page, no translation, no autofill, no saved passwords)"
sudo install -Dm644 system/chromium-policy.json /etc/chromium/policies/managed/mediapi.json

step "User files and services"
sudo loginctl enable-linger "$USER"
./install-user.sh
# wob, cec and cec-remote need the graphical session: they start at the next login
if [ -n "${WAYLAND_DISPLAY:-}" ]; then
  systemctl --user restart wob.service cec.service cec-remote.service || true
  kill -HUP "$(pidof labwc)" 2>/dev/null || true
fi

step "Done"
cat <<EOF
Next manual steps:
  1. Reboot the Pi (sudo reboot) to apply the EDID and the groups.
  2. NordVPN: create a token at my.nordaccount.com (Services > NordVPN > access token) and run
       nordvpn set analytics disabled; nordvpn login --token "\$(cat token.txt)"; rm token.txt
       nordvpn set lan-discovery enabled
  3. Sign in to the streaming services in Chromium (logins stay saved in the profile).
EOF
