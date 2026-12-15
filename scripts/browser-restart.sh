#!/bin/sh
# Closes Chromium and opens it again on the home screen, fullscreen.
#   browser-restart.sh           restart now (watchdog: the home screen is stuck)
#   browser-restart.sh --idle    daily restart: only while the home screen is showing, so
#                                nothing being watched is interrupted; retries every 30 min
#                                and gives up at 20:00
#   browser-restart.sh --fresh   also clears the service-worker cache, so Chromium loads the
#                                current code of the single-tab extension (after an update)
# Long-running Chromium sessions end up with stuck pages (blank white home screen).
set -u

IDLE=0; FRESH=0
for a in "$@"; do
  case "$a" in
    --idle) IDLE=1 ;;
    --fresh) FRESH=1 ;;
  esac
done

if [ "$IDLE" = 1 ]; then
  while ! curl -fs --max-time 2 http://127.0.0.1:8080/api/here | grep -q '"home": true'; do
    if [ "$(date +%H)" -ge 20 ]; then
      echo "home screen not showing all day: skipping today's restart"
      exit 0
    fi
    echo "home screen not showing (something is in use): trying again in 30 min"
    sleep 1800
  done
fi

echo "restarting Chromium"
pkill -TERM -x chromium
for _ in $(seq 20); do
  pgrep -x chromium >/dev/null || break
  sleep 0.5
done
pkill -KILL -x chromium 2>/dev/null && echo "Chromium did not close: killed"
if [ "$FRESH" = 1 ]; then
  rm -rf "$HOME/.config/chromium/Default/Service Worker"  # logins live in cookies: kept
fi

# Its own transient unit, so Chromium outlives this oneshot service
systemd-run --user --collect --unit="mediapi-browser-$(date +%s)" \
  -E WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}" -E XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" \
  "$HOME/.local/share/mediapi/scripts/kiosk.sh"
