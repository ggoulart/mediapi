#!/bin/bash
# scripts/update.sh against a fake GitHub (a local bare repository) and a fake Pi (a clone):
# releases, the main channel, version sorting, a deleted release, a rewritten history.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME=$tmp/home GIT_CONFIG_GLOBAL=$tmp/gitconfig
mkdir -p "$HOME/.config/mediapi"
git config --global user.name test
git config --global user.email test@example.com
git config --global init.defaultBranch main
git config --global advice.detachedHead false

git init -q --bare "$tmp/github.git"
git clone -q "$tmp/github.git" "$tmp/dev" 2>/dev/null
cd "$tmp/dev"
mkdir scripts && cp "$here/scripts/update.sh" scripts/
# the real installer is replaced by one that reports what it would install
# shellcheck disable=SC2016  # expanded by the fake installer, not here
printf '#!/bin/bash\necho "install $(git describe --tags --always "$2") -> $(git describe --tags --always HEAD)"\n' > scripts/install-user.sh
chmod +x scripts/update.sh scripts/install-user.sh
git add . && git commit -qm first && git push -q origin main
git clone -q "$tmp/github.git" "$tmp/pi"

fails=0
check() {  # check <description> <expected output, or its end after "*">
  local got
  got=$(cd "$tmp/pi" && scripts/update.sh --now 2>&1) || true
  # shellcheck disable=SC2053  # $2 may be a pattern
  if [[ "$got" == $2 ]]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$got'"; fails=$((fails + 1)); fi
}
settings() { echo "$1" > "$HOME/.config/mediapi/mediapi.conf"; }
commit() { echo "$1" >> f && git add f && git commit -qm "$1" && git push -q origin main; }
release() { git tag -a "$1" -m "$1" "${2:-HEAD}" && git push -q origin "$1"; }

check "no release yet" "no release (vX.Y.Z tag) yet: nothing to update to"
release v1.0.0
check "first release, already on it" "already up to date (v1.0.0)"
commit second
check "stable ignores new commits on main" "already up to date (v1.0.0)"
settings UPDATES=main
check "main takes every commit" "install v1.0.0 -> v1.0.0-1-g$(git rev-parse --short HEAD)"
settings UPDATES=stable
commit third
release v1.10.0
release v1.9.0 HEAD~1
check "newest by version, not by name (v1.10.0 > v1.9.0)" "install * -> v1.10.0"
git push -q origin :v1.10.0
check "a deleted release goes back to the previous one" "install * -> v1.9.0"
git checkout -q --orphan rewritten && git commit -qm rewritten && git push -qf origin rewritten:main
release v2.0.0
check "a rewritten history" "install v1.9.0 -> v2.0.0"
settings UPDATES=beta
check "an invalid setting" "UPDATES=beta: use stable or main"
settings UPDATES=stable
git rm -q scripts/install-user.sh && git commit -qm "1.0 layout" && git push -q origin HEAD:main && release v3.0.0
check "not to a release from before the current layout" "v3.0.0 is from before mediapi's current layout:*"

if [ "$fails" != 0 ]; then echo "update.sh: $fails failed"; exit 1; fi
echo "update.sh: all passed"
