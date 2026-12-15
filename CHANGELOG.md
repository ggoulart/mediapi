# Changelog

All notable changes to mediapi. Versions follow [semantic versioning](https://semver.org/):
`MAJOR.MINOR.PATCH`. The Pi installs a new version by itself (see *Updates* in the README).

## [Unreleased]

### Fixed
- After a reboot the home screen could stay in a window instead of fullscreen: Chromium took
  longer than the fixed 6 s to open, and the F11 was sent before its window existed. It now
  waits for the window.
- The versions in the home screen's corner were hard to read (contrast 2.3:1): now in the
  same grey as the date (5.9:1), a little larger.

## [1.1.0] - 2026-12-15

### Added
- VPN providers: NordVPN and Mullvad (Mullvad not yet tested on the hardware), chosen with
  `VPN` in `mediapi.conf` (`auto` picks the app installed; `none` hides the VPN footer).
- `VPN_LOCATIONS` in `mediapi.conf`: the VPN buttons and the countries they connect to.
- `CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md`, issue and pull request templates.
- `install.sh` checks the system first (Pi model, 64-bit, Trixie, labwc; `--force` to go on).
- `uninstall.sh` / `scripts/uninstall-user.sh`: remove mediapi and put back the desktop's own config
  files it replaced (`--purge` also removes your settings).
- Tests for installing and uninstalling, in CI; and `tests/test-container.sh`, which runs
  install.sh and uninstall.sh for real in a Raspberry Pi OS container, on every pull request.

### Changed
- The VPN footer's buttons come from the settings instead of being fixed in the page.
- The XGIMI's display settings (EDID) are pinned only when that projector is the screen
  connected (`--edid` / `--no-edid` to choose).
- `cmdline.txt.example` without one installation's own values.
- `install.sh` installs the newest release (what the daily update would pick), not the main
  branch a fresh clone is on; `UPDATES=main` installs main.
- New layout: the repository is split by part (`home/`, `extension/`, `remote/`, `scripts/`,
  `profiles/xgimi/`), mediapi installs into `~/.local/share/mediapi` instead of `~/launcher`
  and `~/bin`, and every service is named `mediapi-*` (`launcher.service` is now
  `mediapi-home.service`, `cec-remote.service` is `mediapi-remote.service`...). An install
  of 1.0 moves over at its next update: its old services and files are removed.
- The updater doesn't go back to a release from before this layout.

### Fixed
- `install-user.sh` failed if `bin/` had a `__pycache__` folder: only scripts are copied.
- `install.sh` stopped halfway when `$USER` wasn't set (under `sudo -u`, cron or containers).
- A fresh install went back to the previous release at its first update.
- Running install.sh over an installed copy kept the old home server running.
- An update stopped halfway when a service couldn't restart (the remote, with the projector
  off): the rest of the update now goes on.

## [1.0.1] - 2026-12-14

### Added
- Tests (standard library) and GitHub Actions: tests, shellcheck and ruff on every push.

### Changed
- README rewritten for people arriving at the project; new home screen picture.

### Fixed
- Logo downloads: any address other than `http(s)` is refused with an explicit error.

## [1.0.0] - 2026-12-14

First public release.

- Home screen with the services as tiles, from `launcher/services.json` (merged with your
  own `~/.config/mediapi/services.json`); the grid adapts to how many there are.
- Logos downloaded at install (none shipped), with the name in brand colours and a free
  font as fallback.
- Projector remote over HDMI-CEC: tile navigation, mouse movement, edge scrolling, OK held
  2 s reloads, Back goes home.
- One-button NordVPN.
- Self-healing: home screen watchdog, daily browser restart, persistent logs.
- Automatic updates from GitHub releases (`UPDATES=stable`) or `main`.

[Unreleased]: https://github.com/ggoulart/mediapi/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/ggoulart/mediapi/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/ggoulart/mediapi/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/ggoulart/mediapi/releases/tag/v1.0.0
