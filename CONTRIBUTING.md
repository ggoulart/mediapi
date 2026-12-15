# Contributing

Thanks for helping. mediapi is small on purpose: plain Python (standard library only), shell
scripts and one HTML page, so a Raspberry Pi needs nothing beyond its own packages.

## Ways to help

- **Tell us it works (or not) on your hardware**: a TV, projector, remote or Pi model we
  haven't tested. Open an issue with the *Bug report* form, even if everything works.
- **Add a streaming service** to `launcher/services.json`: `id`, `name`, `url`, colours and,
  if there is one, a logo address on Wikimedia Commons (`icon_url`). See *Make it yours* in
  the README for the fields.
- **Add a VPN**: one small class in `launcher/vpn.py` with `command`, `status()`,
  `connect(location)` and `disconnect()`, registered in `PROVIDERS`, with tests in
  `tests/test_vpn.py` for its status text.
- **Fix a bug or improve something**: open an issue first for anything big, so we can agree
  on the approach before you spend time on it.

## Working on it

```sh
git clone https://github.com/ggoulart/mediapi.git && cd mediapi
python3 -m unittest discover -s tests     # Python tests
bash tests/test-update.sh                 # the updater, against a fake GitHub
bash tests/test-install.sh                # install/uninstall, in a fake home folder
bash tests/test-container.sh              # install.sh/uninstall.sh for real, in Docker (5-10 min)
shellcheck *.sh bin/*.sh tests/*.sh
ruff check .
```

None of this needs a Pi. The container test needs Docker; it is fastest on an arm64
machine (a Mac with Apple silicon), like the Pi. To try the home screen on your computer:

```sh
cd launcher && python3 server.py          # then open http://localhost:8080/
```

On a Pi, `./install-user.sh` installs your working copy without sudo; set `UPDATES=main` in
`~/.config/mediapi/mediapi.conf` if you don't want the daily update to replace it with the
latest release.

## Pull requests

`main` is protected: every change goes through a pull request from its own branch, and is
merged (squashed into one commit) only when the checks pass: the tests, shellcheck, ruff and
the container test, which installs and uninstalls mediapi for real in a Raspberry Pi OS
stand-in. A new push to the pull request cancels its run still in progress.

## Guidelines

- **No new dependencies** on the Pi: Python's standard library and Debian packages only.
- **No logos, fonts or other third-party artwork** in the repository: only addresses, which
  are downloaded on the user's device.
- **Nothing personal**: no IP addresses, user names, tokens or passwords, in code, docs or
  tests.
- **Settings over code**: anything that differs between homes (a country, a key layout, a
  screen) belongs in `mediapi.conf` or `services.json`, with today's behaviour as the default.
- **Tests** for new logic; GitHub Actions runs them, shellcheck and ruff on every pull
  request, and they must pass.
- **Changelog**: add a line under *Unreleased* in `CHANGELOG.md`.
- Comments explain *why*; English for code, comments and docs.

## Releases

Maintainers publish releases: move the *Unreleased* notes in `CHANGELOG.md` under the new
version, then tag it (`vMAJOR.MINOR.PATCH`). Installed Pis pick it up by themselves.

## Security

Please don't open a public issue for a security problem: see [SECURITY.md](SECURITY.md).

By contributing, you agree that your contribution is licensed under the MIT license.
