#!/bin/sh
# Chromium on the home screen, fullscreen. Used at login (autostart) and by browser-restart.sh.
chromium --load-extension="$HOME/.local/share/mediapi/extension" --start-maximized --hide-crash-restore-bubble \
  --noerrdialogs --password-store=basic --disable-features=Translate,TranslateUI http://localhost:8080/ &
# F11 once its window is there: at boot Chromium can take well over the usual 6 s, and a key
# sent before the window exists is lost (the home screen stays in a window).
WLRCTL=$(command -v wlrctl || echo "$HOME/.local/opt/wlrctl/usr/bin/wlrctl")
for _ in $(seq 60); do
  "$WLRCTL" toplevel find app_id:chromium 2>/dev/null && break
  sleep 1
done
sleep 3  # the window exists before the page has loaded and can take the key
wtype -k F11
wait
