#!/bin/bash
# Updates from GitHub and installs. Which version, from ~/.config/mediapi/mediapi.conf:
#   UPDATES=stable   the newest release (a vX.Y.Z tag), the default
#   UPDATES=main     every commit on main (the latest work, less tested)
#   scripts/update.sh --wait   daily (mediapi-update.timer, 06:45): applies only while the home screen
#                      is showing, so nothing being watched is cut off; otherwise retries
#                      every 30 min, giving up at 20:00
#   scripts/update.sh --now    on request (mediapi-update-now.service): applies right away
#   scripts/update.sh --force  reinstalls the current commit even if nothing is new (with --now/--wait)
set -euo pipefail
cd "$(dirname "$0")/.."
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"

WAIT=0; FORCE=0
for a in "$@"; do
  case "$a" in
    --wait) WAIT=1 ;;
    --now) WAIT=0 ;;
    --force) FORCE=1 ;;
    *) echo "unknown option: $a"; exit 1 ;;
  esac
done

UPDATES=stable
CONF=~/.config/mediapi/mediapi.conf
# shellcheck source=/dev/null  # this Pi's own settings, outside the repository
[ -f "$CONF" ] && . "$CONF"

# tags mirror GitHub's: a release deleted there (a bad one) is no longer a candidate here
git fetch -q --prune origin "+refs/heads/main:refs/remotes/origin/main" "+refs/tags/*:refs/tags/*" \
  || { echo "GitHub unreachable"; exit 0; }
case "$UPDATES" in
  main) target=origin/main ;;
  stable)
    target=$(git tag -l 'v[0-9]*' --sort=-v:refname | head -1)
    [ -n "$target" ] || { echo "no release (vX.Y.Z tag) yet: nothing to update to"; exit 0; } ;;
  *) echo "UPDATES=$UPDATES: use stable or main"; exit 1 ;;
esac
old=$(git rev-parse HEAD)
new=$(git rev-parse "$target^{commit}")
name=$(git describe --tags --always "$new")
if ! git cat-file -e "$new:scripts/install-user.sh" 2>/dev/null; then
  # 1.0 installed elsewhere, under other service names: both would run side by side
  echo "$name is from before mediapi's current layout: not going back to it (reinstall by hand)"
  exit 0
fi
if [ "$old" = "$new" ] && [ "$FORCE" = 0 ]; then
  echo "already up to date ($name)"
  exit 0
fi

if [ "$WAIT" = 1 ]; then
  while ! curl -fs --max-time 2 http://127.0.0.1:8080/api/here | grep -q '"home": true'; do
    if [ "$(date +%H)" -ge 20 ]; then
      echo "update to $name: home screen not showing all day, trying again tomorrow"
      exit 0
    fi
    echo "update to $name waiting: home screen not showing (something is in use)"
    sleep 1800
  done
fi

# a checkout, not a merge: also works after a rewritten history, or going back a release
git -c advice.detachedHead=false checkout -q --detach "$new"
# the new commit's own installer does the rest
exec ./scripts/install-user.sh --restart-changed "$old"
