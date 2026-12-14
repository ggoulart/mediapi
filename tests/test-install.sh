#!/bin/bash
# install-user.sh and uninstall-user.sh in a fake home folder: installs twice (safe to
# repeat), keeps the desktop's own files and puts them back, removes only mediapi's files.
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
printf '#!/bin/bash\n[ "${1:-}" = bin/fetch-icons.py ] && exit 0\nexec "%s" "$@"\n' "$real_python" > "$tmp/stubs/python3"
chmod +x "$tmp/stubs/"*
export PATH="$tmp/stubs:$PATH"

# the desktop's own files, from before mediapi
echo "<openbox_config>my own</openbox_config>" > "$HOME/.config/labwc/rc.xml"
echo "#!/bin/sh" > "$HOME/bin/my-script.sh"
echo "[Desktop Entry]" > "$HOME/Desktop/my-shortcut.desktop"

fails=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }

"$here/install-user.sh" >/dev/null
"$here/install-user.sh" >/dev/null  # a second time, as an update does
ok "home screen installed" '[ -f "$HOME/launcher/server.py" ] && [ -f "$HOME/launcher/vpn.py" ]'
ok "services enabled from the user's unit folder" '[ -f "$HOME/.config/systemd/user/launcher.service" ]'
ok "desktop shortcuts generated" 'grep -q X-Mediapi-Service "$HOME/Desktop/netflix.desktop"'
ok "mediapi's labwc config in place" 'grep -q "<keybind" "$HOME/.config/labwc/rc.xml"'
ok "the original labwc config kept once (not overwritten by the second install)" \
  'grep -q "my own" "$HOME/.config/labwc/rc.xml.before-mediapi"'
ok "no backup of a file that didn't exist" '[ ! -e "$HOME/.config/wob/wob.ini.before-mediapi" ]'

mkdir -p "$HOME/.config/mediapi" && echo "VPN=none" > "$HOME/.config/mediapi/mediapi.conf"
"$here/uninstall-user.sh" >/dev/null
ok "home screen, scripts and services removed" \
  '[ ! -e "$HOME/launcher" ] && [ ! -e "$HOME/bin/kiosk.sh" ] && [ ! -e "$HOME/.config/systemd/user/launcher.service" ]'
ok "shortcuts removed" '[ ! -e "$HOME/Desktop/netflix.desktop" ] && [ ! -e "$HOME/Desktop/0-home.desktop" ]'
ok "the original labwc config back" 'grep -q "my own" "$HOME/.config/labwc/rc.xml" && [ ! -e "$HOME/.config/labwc/rc.xml.before-mediapi" ]'
ok "files mediapi created removed" '[ ! -e "$HOME/.config/labwc/environment" ] && [ ! -e "$HOME/.config/wob/wob.ini" ]'
ok "your own files left alone" '[ -f "$HOME/bin/my-script.sh" ] && [ -f "$HOME/Desktop/my-shortcut.desktop" ]'
ok "your settings kept" '[ -f "$HOME/.config/mediapi/mediapi.conf" ]'
"$here/uninstall-user.sh" --purge >/dev/null
ok "--purge removes your settings" '[ ! -e "$HOME/.config/mediapi" ]'

if [ "$fails" != 0 ]; then echo "install/uninstall: $fails failed"; exit 1; fi
echo "install/uninstall: all passed"
