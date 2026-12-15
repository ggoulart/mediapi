#!/bin/bash
# install.sh and uninstall.sh for real, in a Debian Trixie arm64 container with systemd and
# the Raspberry Pi OS repository (tests/container/Dockerfile). Needs Docker; on an arm64
# machine (a Mac with Apple silicon, GitHub's arm runners) it runs natively. 5-10 minutes.
#   1. a fresh clone with the default settings installs the newest release, not main
#   2. that release updates itself to this working copy (UPDATES=main), with its own updater
#      (moving from 1.0's layout is covered by tests/test-install.sh)
#   3. install.sh on this copy: twice, --edid, update on request
#   4. uninstall.sh
# shellcheck disable=SC2016  # the checks are strings, run inside the container
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
name=mediapi-test-$$
tmp=$(mktemp -d)
cleanup() { docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$tmp"; }
trap cleanup EXIT

# This working copy as the "GitHub" the Pi clones from: its commit (plus any uncommitted
# changes, as a commit) on main, and the release tags.
git clone -q --no-local "$here" "$tmp/repo"
(
  cd "$tmp/repo"
  git fetch -q "$here" HEAD  # also a detached HEAD (a pull request's merge commit in CI)
  git checkout -q -B main FETCH_HEAD
  rsync -a --delete --exclude .git --exclude .idea --exclude __pycache__ "$here/" ./
  git add -A
  git -c user.name=test -c user.email=test@example.com commit -qm "working copy" || true
  git bundle create -q "$tmp/mediapi.bundle" --all
)
echo "release tags: $(git -C "$tmp/repo" tag -l 'v*' | tr '\n' ' ')"

docker build -q -t mediapi-test-pi "$here/tests/container" >/dev/null
docker run -d --name "$name" --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw \
  --tmpfs /run --tmpfs /run/lock mediapi-test-pi >/dev/null
for _ in $(seq 60); do
  case "$(docker exec "$name" systemctl is-system-running 2>/dev/null || true)" in running | degraded) break ;; esac
  sleep 1
done
docker cp "$tmp/mediapi.bundle" "$name:/srv/mediapi.bundle"
docker exec "$name" bash -c 'chmod 644 /srv/mediapi.bundle && loginctl enable-linger pi && sleep 2'

pi() {  # runs as the desktop's user, in its session (no $USER: install.sh must not need it)
  docker exec -u pi -w /home/pi -e XDG_RUNTIME_DIR=/run/user/1000 "$name" bash -c "$1"
}
fails=0
ok() { if pi "$2" >/dev/null 2>&1; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
log() { pi "tail -25 $1" | sed 's/^/     | /'; }

APP=.local/share/mediapi
pi 'mkdir -p ~/.config/labwc ~/.config/mediapi && git -c init.defaultBranch=main clone -q /srv/mediapi.bundle ~/mediapi
    echo "<openbox_config>the desktop own config</openbox_config>" > ~/.config/labwc/rc.xml'
newest=$(git -C "$tmp/repo" tag -l 'v[0-9]*' --sort=-v:refname | head -1)
if [ -n "$newest" ]; then
  echo "--- 1. fresh clone, default settings"
  # the release's own installer runs
  pi "cd ~/mediapi && git checkout -q main && ./install.sh --force >/tmp/1.log 2>&1" \
    || { echo "FAIL install of the newest release"; log /tmp/1.log; exit 1; }
  ok "switched to the newest release, $newest" "grep -q 'Installing the newest release, $newest' /tmp/1.log && [ \"\$(git -C ~/mediapi describe --tags)\" = $newest ]"
  ok "home server answers with $newest" "curl -fs -H 'Host: localhost:8080' localhost:8080/api/version | grep -q '\"$newest\"'"

  echo "--- 2. $newest updates itself to this copy (UPDATES=main), with its own updater"
  pi 'echo UPDATES=main > ~/.config/mediapi/mediapi.conf && systemctl --user start mediapi-update-now.service' \
    || { echo "FAIL update from $newest"; pi 'journalctl --user -u mediapi-update-now -n 25 --no-pager' | sed 's/^/     | /'; exit 1; }
  ok "the new home server runs" "curl -fs -H 'Host: localhost:8080' localhost:8080/api/version | grep -q 'g[0-9a-f]'"
  ok "the release's files and services moved out of the way" \
    '[ ! -e ~/launcher ] && [ ! -e ~/bin ] && [ ! -e ~/.config/systemd/user/launcher.service ] && [ -f ~/'$APP'/home/server.py ] && systemctl --user is-active mediapi-home.service'
else
  echo "(no release tag: 1. and 2. skipped)"
  pi 'echo UPDATES=main > ~/.config/mediapi/mediapi.conf'
fi

echo "--- 3. install.sh on this copy"
pi 'cd ~/mediapi && ./install.sh --force >/tmp/2.log 2>&1' || { echo "FAIL install.sh"; log /tmp/2.log; exit 1; }
pi 'cd ~/mediapi && ./install.sh --force >/tmp/3.log 2>&1' || { echo "FAIL install.sh, second time"; log /tmp/3.log; exit 1; }
echo "ok   install.sh, twice"
ok "refuses to run on an untested system without --force" "cd ~/mediapi && ! ./install.sh"
ok "user services enabled and running, all named mediapi-*" \
  'systemctl --user is-enabled mediapi-home.service mediapi-remote.service mediapi-update.timer && systemctl --user is-active mediapi-home.service mediapi-update.timer && [ -z "$(ls ~/.config/systemd/user | grep -v "^mediapi-\|\.wants$")" ]'
ok "home page served" "curl -fs -H 'Host: localhost:8080' localhost:8080/ | grep -qi '<html'"
ok "logos downloaded" '[ -n "$(ls ~/.cache/mediapi/icons)" ]'
ok "the new home server runs" "curl -fs -H 'Host: localhost:8080' localhost:8080/api/version | grep -q 'g[0-9a-f]'"
ok "VPN footer from the NordVPN app" "curl -fs -H 'Host: localhost:8080' localhost:8080/api/vpn | grep -q '\"provider\": \"nordvpn\"'"
ok "system settings installed" \
  '[ -f /etc/chromium/policies/managed/mediapi.json ] && [ -f /etc/systemd/journald.conf.d/mediapi-persistent.conf ]'
ok "update on request" 'systemctl --user start mediapi-update-now.service'
pi 'cd ~/mediapi && ./install.sh --force --edid >/tmp/4.log 2>&1' || { echo "FAIL install.sh --edid"; log /tmp/4.log; exit 1; }
ok "--edid: boot command line set once" '[ "$(grep -o drm.edid_firmware /boot/firmware/cmdline.txt | wc -l)" = 1 ]'

echo "--- 4. uninstall.sh"
pi 'cd ~/mediapi && ./uninstall.sh >/tmp/5.log 2>&1' || { echo "FAIL uninstall.sh"; log /tmp/5.log; exit 1; }
ok "services, files and shortcuts gone" \
  '[ ! -e ~/'$APP' ] && [ -z "$(ls ~/.config/systemd/user | grep "^mediapi-")" ] && ! ls ~/Desktop/*.desktop'
ok "home server stopped" "! curl -fs -m 2 localhost:8080/"
ok "system settings and boot command line back" \
  '[ ! -e /etc/chromium/policies/managed/mediapi.json ] && ! grep -q edid /boot/firmware/cmdline.txt'
ok "the desktop's own config back, your settings kept" \
  'grep -q "the desktop own config" ~/.config/labwc/rc.xml && [ -f ~/.config/mediapi/mediapi.conf ]'

if [ "$fails" != 0 ]; then echo "container: $fails failed"; exit 1; fi
echo "container: all passed"
