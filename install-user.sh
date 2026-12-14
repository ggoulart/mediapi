#!/bin/bash
# User-level part of the install, no sudo: home screen, extension, scripts, services and
# shortcuts. Run by install.sh, and by update.sh after pulling a new commit.
#   install-user.sh                      install
#   install-user.sh --restart-changed C  install, then restart what changed since commit C
set -euo pipefail
cd "$(dirname "$0")"
# local settings, kept out of the repository (see mediapi.conf.example)
KEYBOARD_LAYOUT=us
# shellcheck source=/dev/null  # this Pi's own settings, outside the repository
[ -f ~/.config/mediapi/mediapi.conf ] && . ~/.config/mediapi/mediapi.conf

# The desktop's own config files that mediapi replaces are kept once, the first time
# (<file>.before-mediapi), and put back by uninstall-user.sh.
FIRST=1; [ -e ~/launcher/server.py ] && FIRST=0
keep_original() {
  if [ "$FIRST" = 1 ] && [ -f "$1" ] && [ ! -e "$1.before-mediapi" ]; then
    cp -p "$1" "$1.before-mediapi"
  fi
}
keep_original ~/.config/labwc/rc.xml
keep_original ~/.config/labwc/environment
keep_original ~/.config/wob/wob.ini

mkdir -p ~/.config/mediapi ~/launcher/single-tab ~/bin ~/.config/systemd/user ~/.config/labwc ~/.config/wob \
  ~/.config/autostart ~/Desktop
install -m644 launcher/server.py launcher/vpn.py launcher/index.html launcher/services.json ~/launcher/
install -m644 launcher/single-tab/* ~/launcher/single-tab/
install -m755 bin/*.sh bin/*.py ~/bin/
install -m644 systemd/*.service systemd/*.timer ~/.config/systemd/user/
sed "s|~/bin/|$HOME/bin/|g" config/labwc/rc.xml > ~/.config/labwc/rc.xml
sed "s|^XKB_DEFAULT_LAYOUT=.*|XKB_DEFAULT_LAYOUT=$KEYBOARD_LAYOUT|" config/labwc/environment > ~/.config/labwc/environment
install -m644 config/wob/wob.ini ~/.config/wob/wob.ini
install -m644 config/autostart/mediapi-launcher.desktop ~/.config/autostart/
sed "s|~/bin/|$HOME/bin/|g" desktop/0-home.desktop > ~/Desktop/0-home.desktop
# each service's own icon, from its website (tiles without one show the name)
python3 bin/fetch-icons.py || echo "icons: download failed, tiles show the names"
# one desktop shortcut per service, from the same list
python3 bin/desktop-entries.py || echo "desktop shortcuts: failed"
# shown in the home screen's corner, to tell whether an update went in
git describe --tags --always --dirty > ~/launcher/VERSION 2>/dev/null || date +%F > ~/launcher/VERSION

systemctl --user daemon-reload
systemctl --user enable --quiet launcher.service wob.service cec.service cec-remote.service \
  browser-restart-daily.timer mediapi-update.timer
# restart, not start: installing over a running copy must load the new home server
systemctl --user restart launcher.service
systemctl --user start browser-restart-daily.timer mediapi-update.timer

[ "${1:-}" = "--restart-changed" ] || exit 0
changed=$(git diff --name-only "$2" HEAD)
has() { grep -qE "$1" <<<"$changed"; }
echo "updated $(git describe --tags --always "$2") -> $(git describe --tags --always HEAD): $(tr '\n' ' ' <<<"$changed")"

has '^launcher/services\.json$'                      && { python3 bin/fetch-icons.py || true; python3 bin/desktop-entries.py || true; }
has '^(bin/cec-remote\.py|systemd/cec-remote\.service)$' && systemctl --user restart cec-remote.service
has '^(bin/cec-keymap\.py|systemd/cec\.service)$'    && systemctl --user restart cec.service
has '^(bin/wob-run\.sh|config/wob/|systemd/wob\.service)' && systemctl --user restart wob.service
has '^systemd/.*\.timer$'                            && systemctl --user restart browser-restart-daily.timer mediapi-update.timer
has '^config/labwc/'                                 && { kill -HUP "$(pidof labwc)" 2>/dev/null || true; }
if grep -E '^system/' <<<"$changed" | grep -qvE '\.example$'; then  # install.sh itself: not flagged
  echo "WARNING: system files changed: run ~/mediapi/install.sh by hand (needs sudo)"
fi
# Chromium keeps old code of the unpacked extension: restart with a fresh service-worker cache.
# Otherwise just reload the home screen so its corner shows the new version.
if has '^(launcher/single-tab/|bin/kiosk\.sh$)'; then
  ~/bin/browser-restart.sh --fresh
else
  sleep 1; wtype -k F5 || true
fi
