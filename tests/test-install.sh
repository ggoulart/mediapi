#!/bin/bash
# scripts/install-user.sh and uninstall-user.sh in a fake home folder: installs twice (safe
# to repeat), keeps the desktop's own files and puts them back, removes only mediapi's files,
# and moves an install of mediapi 1.0 (~/launcher, ~/bin, other service names) out of the way.
# systemctl and the logo download are replaced by stand-ins.
# shellcheck disable=SC2016  # the checks are strings, expanded when run (by eval)
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME=$tmp/home
mkdir -p "$HOME/.config/labwc" "$HOME/bin" "$HOME/Desktop" "$tmp/stubs"

real_python=$(command -v python3)
printf '#!/bin/bash\nexit 0\n' > "$tmp/stubs/systemctl"
# no network: the logo download is skipped, the rest of Python runs for real
printf '#!/bin/bash\n[ "${1:-}" = scripts/fetch-icons.py ] && exit 0\nexec "%s" "$@"\n' "$real_python" > "$tmp/stubs/python3"
chmod +x "$tmp/stubs/"*
export PATH="$tmp/stubs:$PATH"

# the desktop's own files, from before mediapi
echo "<openbox_config>my own</openbox_config>" > "$HOME/.config/labwc/rc.xml"
echo "#!/bin/sh" > "$HOME/bin/my-script.sh"
echo "[Desktop Entry]" > "$HOME/Desktop/my-shortcut.desktop"

fails=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }

# shellcheck disable=SC2034  # used in the checks
APP=$HOME/.local/share/mediapi UNITS=$HOME/.config/systemd/user
"$here/scripts/install-user.sh" >/dev/null
"$here/scripts/install-user.sh" >/dev/null  # a second time, as an update does
ok "home screen, extension, remote and scripts installed" \
  '[ -f "$APP/home/server.py" ] && [ -f "$APP/home/vpn.py" ] && [ -f "$APP/extension/manifest.json" ] && [ -x "$APP/remote/cec-remote.py" ] && [ -x "$APP/scripts/kiosk.sh" ]'
ok "services installed, all named mediapi-*" '[ -f "$UNITS/mediapi-home.service" ] && [ -z "$(ls "$UNITS" | grep -v "^mediapi-")" ]'
ok "every path the services, keys and shortcuts run is installed" \
  'for p in $(grep -ho "$HOME/[^ \"]*" "$UNITS"/* "$HOME/.config/labwc/rc.xml" "$HOME/Desktop/0-home.desktop" | sort -u); do [ -e "$p" ] || { echo "  missing: $p"; false; } || return 1; done; grep -q "%h/.local/share/mediapi/home/server.py" "$UNITS/mediapi-home.service"'
ok "desktop shortcuts generated" 'grep -q X-Mediapi-Service "$HOME/Desktop/netflix.desktop"'
ok "mediapi's labwc config in place" 'grep -q "<keybind" "$HOME/.config/labwc/rc.xml"'
ok "the original labwc config kept once (not overwritten by the second install)" \
  'grep -q "my own" "$HOME/.config/labwc/rc.xml.before-mediapi"'
ok "no backup of a file that didn't exist" '[ ! -e "$HOME/.config/wob/wob.ini.before-mediapi" ]'

mkdir -p "$HOME/.config/mediapi" && echo "VPN=none" > "$HOME/.config/mediapi/mediapi.conf"
"$here/scripts/uninstall-user.sh" >/dev/null
ok "home screen, scripts and services removed" '[ ! -e "$APP" ] && [ -z "$(ls "$UNITS")" ]'
ok "shortcuts removed" '[ ! -e "$HOME/Desktop/netflix.desktop" ] && [ ! -e "$HOME/Desktop/0-home.desktop" ]'
ok "the original labwc config back" 'grep -q "my own" "$HOME/.config/labwc/rc.xml" && [ ! -e "$HOME/.config/labwc/rc.xml.before-mediapi" ]'
ok "files mediapi created removed" '[ ! -e "$HOME/.config/labwc/environment" ] && [ ! -e "$HOME/.config/wob/wob.ini" ]'
ok "your own files left alone" '[ -f "$HOME/bin/my-script.sh" ] && [ -f "$HOME/Desktop/my-shortcut.desktop" ]'
ok "your settings kept" '[ -f "$HOME/.config/mediapi/mediapi.conf" ]'
"$here/scripts/uninstall-user.sh" --purge >/dev/null
ok "--purge removes your settings" '[ ! -e "$HOME/.config/mediapi" ]'

# an install of mediapi 1.0: ~/launcher, ~/bin, services without the mediapi- prefix
mkdir -p "$HOME/launcher/single-tab" "$HOME/.config/autostart"
mkdir -p "$HOME/bin/__pycache__"
touch "$HOME/launcher/server.py" "$HOME/bin/kiosk.sh" "$HOME/bin/cec-remote.py" "$HOME/bin/__pycache__/cec-remote.cpython-313.pyc" "$HOME/.config/autostart/mediapi-launcher.desktop"
printf '[Service]\nExecStart=/usr/bin/python3 %%h/launcher/server.py\n' > "$UNITS/launcher.service"
printf '[Service]\nExecStart=/usr/bin/python3 %%h/bin/cec-remote.py\n' > "$UNITS/cec-remote.service"
printf '[Timer]\nOnCalendar=daily\n' > "$UNITS/browser-restart-daily.timer"
"$here/install-user.sh" >/dev/null  # as 1.0's updater calls it
ok "from 1.0: its files and services gone, the new ones in place" \
  '[ ! -e "$HOME/launcher" ] && [ ! -e "$HOME/bin/kiosk.sh" ] && [ ! -e "$UNITS/launcher.service" ] && [ ! -e "$UNITS/browser-restart-daily.timer" ] && [ ! -e "$HOME/.config/autostart/mediapi-launcher.desktop" ] && [ -f "$APP/home/server.py" ]'
ok "from 1.0: your own files in ~/bin left alone" '[ -f "$HOME/bin/my-script.sh" ] && [ ! -e "$HOME/bin/__pycache__" ]'

if [ "$fails" != 0 ]; then echo "install/uninstall: $fails failed"; exit 1; fi
echo "install/uninstall: all passed"
