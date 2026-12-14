#!/bin/bash
# Removes mediapi's user-level part (no sudo): its services, home screen, scripts and
# shortcuts, and puts back the desktop's own config files it replaced. Run by uninstall.sh.
#   uninstall-user.sh           keeps your settings (~/.config/mediapi)
#   uninstall-user.sh --purge   removes them too
set -euo pipefail
cd "$(dirname "$0")"
PURGE=0
for a in "$@"; do
  case "$a" in
    --purge) PURGE=1 ;;
    *) echo "unknown option: $a"; exit 1 ;;
  esac
done

units=()
for f in systemd/*.service systemd/*.timer; do units+=("$(basename "$f")"); done
systemctl --user disable --now "${units[@]}" 2>/dev/null || true
for u in "${units[@]}"; do rm -f ~/.config/systemd/user/"$u"; done
systemctl --user daemon-reload 2>/dev/null || true

for f in bin/*.sh bin/*.py; do rm -f ~/bin/"$(basename "$f")"; done
rm -rf ~/bin/__pycache__
rmdir ~/bin 2>/dev/null || true  # only if nothing else of yours is in it
rm -rf ~/launcher ~/.cache/mediapi
rm -f ~/.config/autostart/mediapi-launcher.desktop ~/Desktop/0-home.desktop
for f in ~/Desktop/*.desktop; do  # the services' shortcuts (marked by desktop-entries.py)
  if [ -f "$f" ] && grep -q '^X-Mediapi-Service=' "$f"; then rm -f "$f"; fi
done

for f in ~/.config/labwc/rc.xml ~/.config/labwc/environment ~/.config/wob/wob.ini; do
  if [ -e "$f.before-mediapi" ]; then
    mv -f "$f.before-mediapi" "$f"   # the desktop's own, from before mediapi
  else
    rm -f "$f"                       # mediapi created it
  fi
done

if [ "$PURGE" = 1 ]; then
  rm -rf ~/.config/mediapi
  echo "Your settings (~/.config/mediapi) were removed too."
else
  echo "Your settings stay in ~/.config/mediapi (--purge removes them)."
fi
