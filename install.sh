#!/bin/bash
# Installs mediapi on a Raspberry Pi running Raspberry Pi OS (Trixie, 64-bit, desktop/labwc).
# Run it on the Pi itself, as the desktop's user (it asks for sudo):
#   git clone https://github.com/ggoulart/mediapi.git ~/mediapi && cd ~/mediapi && ./install.sh
# Safe to run again. After that, updates arrive by themselves: mediapi-update.timer installs
# the newest release (scripts/update.sh, then scripts/install-user.sh). This script (the sudo
# part) only needs to run again when system/ or profiles/ change. ./uninstall.sh removes it all.
# Options:
#   --no-nordvpn   don't install NordVPN (no VPN, or Mullvad: see VPN in mediapi.conf.example)
#   --edid         pin the XGIMI projector's display settings even if it isn't detected
#   --no-edid      never pin them (by default: only when the XGIMI is the screen connected)
#   --force        install even if this isn't the tested system (Pi 5, Trixie, labwc)
set -euo pipefail
cd "$(dirname "$0")"

NORD=1; EDID=auto; FORCE=0
for a in "$@"; do
  case "$a" in
    --no-nordvpn) NORD=0 ;;
    --edid) EDID=1 ;;
    --no-edid) EDID=0 ;;
    --force) FORCE=1 ;;
    *) echo "unknown option: $a"; exit 1 ;;
  esac
done

step() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }

# Install what the daily update would pick: with UPDATES=stable (the default), the newest
# release, not the main branch a fresh clone is on (the update would go back to the
# release the next day). UPDATES=main installs main as it is.
UPDATES=stable
# shellcheck source=/dev/null  # this Pi's own settings, outside the repository
[ -f ~/.config/mediapi/mediapi.conf ] && . ~/.config/mediapi/mediapi.conf
if [ "$UPDATES" = stable ] && git symbolic-ref -q HEAD >/dev/null; then
  newest=$(git tag -l 'v[0-9]*' --sort=-v:refname | head -1)
  if [ -n "$newest" ] && [ "$(git rev-parse HEAD)" != "$(git rev-parse "$newest^{commit}")" ]; then
    echo "Installing the newest release, $newest (UPDATES=main in mediapi.conf to install main)."
    git -c advice.detachedHead=false checkout -q --detach "$newest"
    exec ./install.sh "$@"
  fi
fi

step "Checking the system"
me=$(id -un)  # not $USER: unset under sudo -u, cron or containers
[ "$(id -u)" != 0 ] || { echo "Run it as the desktop's user, not as root: it asks for sudo itself."; exit 1; }
problems=()
model=$(tr -d '\0' 2>/dev/null </proc/device-tree/model || echo "not a Raspberry Pi")
case "$model" in
  "Raspberry Pi 5"*) ;;  # also the Pi 500 (a Pi 5 in a keyboard)
  "Raspberry Pi 4"*) echo "Note: tested on a Pi 5; $model (or a Pi 400) should work." ;;
  *) problems+=("a Raspberry Pi 5 is expected (found: $model)") ;;
esac
[ "$(uname -m)" = aarch64 ] || problems+=("64-bit Raspberry Pi OS is expected (found: $(uname -m))")
# shellcheck source=/dev/null  # the system's own
os=$(. /etc/os-release 2>/dev/null; echo "${VERSION_CODENAME:-unknown} (${PRETTY_NAME:-unknown})")
[ "${os%% *}" = trixie ] || problems+=("Raspberry Pi OS Trixie is expected (found: $os)")
command -v labwc >/dev/null || problems+=("the labwc desktop (Raspberry Pi OS with desktop) is expected")
command -v sudo >/dev/null || problems+=("sudo is needed")
if [ ${#problems[@]} -gt 0 ]; then
  printf 'Not the tested system:\n'
  printf '  - %s\n' "${problems[@]}"
  [ "$FORCE" = 1 ] || { echo "Run with --force to install anyway."; exit 1; }
  echo "--force: installing anyway."
else
  echo "$model, $os, labwc: OK"
fi

# The XGIMI's display settings (EDID) are pinned only when it is the screen connected
# (same manufacturer and product as profiles/xgimi/xgimi-edid.bin), unless --edid / --no-edid.
if [ "$EDID" = auto ]; then
  if python3 - <<'PY'
import glob, sys
want = open("profiles/xgimi/xgimi-edid.bin", "rb").read()[8:12]  # manufacturer + product code
found = [open(f, "rb").read()[8:12] for f in glob.glob("/sys/class/drm/card*-HDMI-A-*/edid")]
sys.exit(0 if want in found else 1)
PY
  then EDID=1; echo "XGIMI projector connected: its display settings will be pinned."
  else EDID=0; echo "No XGIMI projector connected: display settings left alone (--edid to pin them)."
  fi
fi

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
  sudo usermod -aG nordvpn "$me"
fi

if [ "$EDID" = 1 ]; then
  step "Projector EDID (avoids a black screen with a cursor)"
  sudo install -Dm644 profiles/xgimi/xgimi-edid.bin /usr/lib/firmware/edid/xgimi.bin
  sudo install -Dm755 profiles/xgimi/initramfs-hook-edid-xgimi /etc/initramfs-tools/hooks/edid-xgimi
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
sudo loginctl enable-linger "$me"
./scripts/install-user.sh
# the volume bar and the remote need the graphical session: they start at the next login
if [ -n "${WAYLAND_DISPLAY:-}" ]; then
  systemctl --user restart mediapi-volume.service mediapi-cec.service mediapi-remote.service || true
  kill -HUP "$(pidof labwc)" 2>/dev/null || true
fi

step "Done"
cat <<EOF
Next manual steps:
  1. Reboot the Pi (sudo reboot): the home screen opens by itself.
  2. NordVPN: create a token at my.nordaccount.com (Services > NordVPN > access token) and run
       nordvpn set analytics disabled; nordvpn login --token "\$(cat token.txt)"; rm token.txt
       nordvpn set lan-discovery enabled
  3. Sign in to the streaming services in Chromium (logins stay saved in the profile).
EOF
