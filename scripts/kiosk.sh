#!/bin/sh
# Chromium on the home screen, fullscreen. Used at login (autostart) and by browser-restart.sh.
chromium --load-extension="$HOME/.local/share/mediapi/extension" --start-maximized --hide-crash-restore-bubble \
  --noerrdialogs --password-store=basic --disable-features=Translate,TranslateUI http://localhost:8080/ &
sleep 6
wtype -k F11
wait
