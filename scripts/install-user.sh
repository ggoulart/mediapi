#!/bin/bash
# User-level part of the install, no sudo: home screen, extension, scripts, services and
# shortcuts, into ~/.local/share/mediapi. Run by install.sh, and by scripts/update.sh after pulling
# a new commit.
#   scripts/install-user.sh                      install
#   scripts/install-user.sh --restart-changed C  install, then restart what changed since commit C
set -euo pipefail
cd "$(dirname "$0")/.."
APP=~/.local/share/mediapi
UNITS=~/.config/systemd/user
# local settings, kept out of the repository (see mediapi.conf.example)
KEYBOARD_LAYOUT=us
# shellcheck source=/dev/null  # this Pi's own settings, outside the repository
[ -f ~/.config/mediapi/mediapi.conf ] && . ~/.config/mediapi/mediapi.conf

# The desktop's own config files that mediapi replaces are kept once, the first time
# (<file>.before-mediapi), and put back by uninstall-user.sh.
FIRST=1; [ -e "$APP/home/server.py" ] || [ -e ~/launcher/server.py ] && FIRST=0
keep_original() {
  if [ "$FIRST" = 1 ] && [ -f "$1" ] && [ ! -e "$1.before-mediapi" ]; then
    cp -p "$1" "$1.before-mediapi"
  fi
}
keep_original ~/.config/labwc/rc.xml
keep_original ~/.config/labwc/environment
keep_original ~/.config/wob/wob.ini

# mediapi 1.0 installed elsewhere (~/launcher, ~/bin), under other service names
scripts/remove-1.0.sh

mkdir -p ~/.config/mediapi "$APP"/{home,extension,remote,scripts} "$UNITS" ~/.config/labwc ~/.config/wob \
  ~/.config/autostart ~/Desktop
install -m644 home/server.py home/vpn.py home/index.html home/services.json "$APP/home/"
install -m644 extension/* "$APP/extension/"
install -m755 remote/cec-keymap.py remote/cec-remote.py "$APP/remote/"
install -m755 scripts/browser.sh scripts/browser-restart.sh scripts/kiosk.sh scripts/vol.sh scripts/wob-run.sh \
  scripts/fetch-icons.py scripts/desktop-entries.py "$APP/scripts/"
install -m644 systemd/*.service systemd/*.timer "$UNITS/"
sed "s|~/|$HOME/|g" config/labwc/rc.xml > ~/.config/labwc/rc.xml
sed "s|^XKB_DEFAULT_LAYOUT=.*|XKB_DEFAULT_LAYOUT=$KEYBOARD_LAYOUT|" config/labwc/environment > ~/.config/labwc/environment
install -m644 config/wob/wob.ini ~/.config/wob/wob.ini
install -m644 config/autostart/mediapi-home.desktop ~/.config/autostart/
sed "s|~/|$HOME/|g" config/desktop/0-home.desktop > ~/Desktop/0-home.desktop
# each service's own icon, from its website (tiles without one show the name)
python3 scripts/fetch-icons.py || echo "icons: download failed, tiles show the names"
# one desktop shortcut per service, from the same list
python3 scripts/desktop-entries.py || echo "desktop shortcuts: failed"
# shown in the home screen's corner, to tell whether an update went in
git describe --tags --always --dirty > "$APP/home/VERSION" 2>/dev/null || date +%F > "$APP/home/VERSION"

systemctl --user daemon-reload
systemctl --user enable --quiet mediapi-home.service mediapi-volume.service mediapi-cec.service \
  mediapi-remote.service mediapi-browser-restart-daily.timer mediapi-update.timer
# restart, not start: installing over a running copy must load the new home server
systemctl --user restart mediapi-home.service
systemctl --user start mediapi-browser-restart-daily.timer mediapi-update.timer

[ "${1:-}" = "--restart-changed" ] || exit 0
changed=$(git diff --name-only "$2" HEAD)
has() { grep -qE "$1" <<<"$changed"; }
# one that can't start (the projector off, say) doesn't stop the rest of the update
restart() { systemctl --user restart "$@" || echo "could not restart $* (it starts again at the next login)"; }
echo "updated $(git describe --tags --always "$2") -> $(git describe --tags --always HEAD): $(tr '\n' ' ' <<<"$changed")"

has '^home/services\.json$'                              && { python3 scripts/fetch-icons.py || true; python3 scripts/desktop-entries.py || true; }
has '^(remote/cec-remote\.py|systemd/mediapi-remote\.service)$' && restart mediapi-remote.service
has '^(remote/cec-keymap\.py|systemd/mediapi-cec\.service)$'    && restart mediapi-cec.service
has '^(scripts/wob-run\.sh|config/wob/|systemd/mediapi-volume\.service)' && restart mediapi-volume.service
has '^systemd/.*\.timer$'                                && restart mediapi-browser-restart-daily.timer mediapi-update.timer
has '^config/labwc/'                                     && { kill -HUP "$(pidof labwc)" 2>/dev/null || true; }
if grep -E '^(system|profiles)/' <<<"$changed" | grep -qvE '\.example$'; then  # install.sh itself: not flagged
  echo "WARNING: system files changed: run ~/mediapi/install.sh by hand (needs sudo)"
fi
# Chromium keeps old code of the unpacked extension: restart with a fresh service-worker cache.
# Otherwise just reload the home screen so its corner shows the new version.
if has '^(extension/|scripts/kiosk\.sh$)'; then
  "$APP/scripts/browser-restart.sh" --fresh
else
  sleep 1; wtype -k F5 || true
fi
