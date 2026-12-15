#!/bin/bash
# Removes an install of mediapi 1.0, which went into ~/launcher and ~/bin with service names
# of its own (launcher, cec, wob...): stops those services and deletes its files. Does nothing
# otherwise. Run by install-user.sh (moving to the current layout) and uninstall-user.sh.
set -euo pipefail
UNITS=~/.config/systemd/user
if [ -e ~/launcher/server.py ] || grep -qs '%h/launcher/server\.py' "$UNITS/launcher.service"; then
  for u in launcher.service cec.service cec-remote.service wob.service browser-restart.service \
           browser-restart-daily.service browser-restart-daily.timer; do
    [ -f "$UNITS/$u" ] || continue
    systemctl --user disable --now "$u" 2>/dev/null || true
    rm -f "$UNITS/$u"
  done
  rm -rf ~/launcher
  for f in browser.sh browser-restart.sh kiosk.sh vol.sh wob-run.sh fetch-icons.py desktop-entries.py \
           cec-keymap.py cec-remote.py; do
    rm -f ~/bin/"$f" ~/bin/__pycache__/"${f%.py}".*.pyc
  done
  rmdir ~/bin/__pycache__ 2>/dev/null || true
  rmdir ~/bin 2>/dev/null || true  # only if nothing else of yours is in it
  rm -f ~/.config/autostart/mediapi-launcher.desktop
fi
