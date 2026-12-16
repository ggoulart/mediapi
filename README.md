# mediapi

[![CI](https://github.com/ggoulart/mediapi/actions/workflows/ci.yml/badge.svg)](https://github.com/ggoulart/mediapi/actions/workflows/ci.yml)

**A smart TV home screen with no ads and no tracking, on a Raspberry Pi 5, driven by your TV's
own remote.**

Plug the Pi into a TV or projector: your streaming services come up as large tiles, picked with
the arrows and OK of the remote you already have. No keyboard, no mouse, no app store.

![The home screen, driven with the arrows of the remote](docs/demo.gif)

- **The TV's remote, nothing else**: over HDMI-CEC, arrows and OK pick a tile; inside a
  service they move the mouse and click. Back always returns home.
- **Your services**: one JSON list (name, address, colours). The grid adapts to how many
  there are, and their logos are downloaded at install (none are shipped).
- **VPN in one button**: pick a country from the home screen (NordVPN or Mullvad; the
  countries are yours to choose).
- **Looks after itself**: updates once a day from GitHub releases, restarts the browser
  daily, and reloads the home screen if it ever stops responding.

## Requirements

Tested with:

| | |
|---|---|
| Computer | Raspberry Pi 5, Raspberry Pi OS Trixie 64-bit (desktop, labwc/Wayland) |
| Screen | XGIMI MoGo projector, over HDMI, 1080p |
| Remote | The projector's own remote (HDMI-CEC); a Rii mini X1 keyboard for typing |
| Browser | Chromium with Widevine (from Raspberry Pi OS): Netflix plays at 1080p |

Optional: a **VPN app**, NordVPN (installed by `install.sh`, `--no-nordvpn` skips it) or
Mullvad (install its app yourself), for the VPN buttons. Other TVs and remotes that speak
HDMI-CEC should work, but haven't been tested: if you try one, please
[tell us](https://github.com/ggoulart/mediapi/issues/new/choose) how it went.

## Install

1. Flash **Raspberry Pi OS (64-bit)** with Raspberry Pi Imager: a user with automatic
   login, Wi-Fi, and SSH.
2. On the Pi:
   ```sh
   git clone https://github.com/ggoulart/mediapi.git ~/mediapi
   mkdir -p ~/.config/mediapi
   cp ~/mediapi/mediapi.conf.example ~/.config/mediapi/mediapi.conf   # optional: keyboard layout, updates
   cd ~/mediapi && ./install.sh
   sudo reboot
   ```
3. Sign in to each service in Chromium, and to your VPN app (for NordVPN, with a token: the
   end of `install.sh` shows how).

The Pi boots straight into the home screen and keeps itself up to date from then on.

`install.sh` first checks the system (Raspberry Pi 5, 64-bit, Trixie, labwc) and stops if
it isn't the tested one; it is safe to run again. Options:

| Option | |
|---|---|
| `--no-nordvpn` | Don't install NordVPN (no VPN, or Mullvad) |
| `--edid` / `--no-edid` | Pin the XGIMI projector's display settings, or never. By default they are pinned only when the XGIMI is the screen connected |
| `--force` | Install even on a system that isn't the tested one |

### Uninstall

```sh
cd ~/mediapi && ./uninstall.sh            # --purge also removes your settings
sudo reboot
```

It removes mediapi's services, home screen, scripts, shortcuts and system settings, and puts
back the desktop's own config files it had replaced. Chromium and the VPN app stay installed.

## Using it

| Button | On the home screen | Inside a service |
|---|---|---|
| Arrows | Move between tiles | Move the mouse (faster while held; scrolls at the screen's edge) |
| OK | Open the tile | Click |
| OK held 2 s | | Reload the page |
| Back, or F1 | | Back to the home screen |
| F2 | Fullscreen on/off | Fullscreen on/off |
| Fn + F3…F8 | Volume and media | Volume and media |

## Make it yours

### Services

The tiles come from `home/services.json`. To change them on your Pi, create
`~/.config/mediapi/services.json`: it is merged with the default list by `id`, so it only
needs what differs.

```json
[
  { "id": "hayu", "hidden": true },
  { "id": "disney", "invert": true },
  { "id": "mubi", "name": "MUBI", "url": "https://mubi.com/", "bg": "#001489", "fg": "#fff" }
]
```

An entry with a known `id` changes those fields (`"hidden": true` removes the tile); a new
`id` adds a service at the end. The fields:

| Field | |
|---|---|
| `id`, `name`, `url` | Required. `id` uses `a-z`, `0-9` and `-` |
| `bg`, `fg` | The tile's background (any CSS colour or gradient) and the name's colour |
| `icon_url` | Where to download the logo from; `false` for none |
| `invert` | `true` turns a dark logo white |
| `logo_size` | The logo's width, e.g. `"40%"` (default 70% of the tile) |
| `cover` | `true` makes the picture fill the whole tile |
| `label` | The name as the logo writes it (shown when there's no logo) |
| `font`, `font_url`, `font_weight` | A free font close to the brand's, for that name (a font file or a Google Fonts link) |

### Logos

No logos are shipped, only their addresses (most point to Wikimedia Commons). At install,
`scripts/fetch-icons.py` downloads each one into `~/.cache/mediapi/icons/`: from `icon_url`, or,
without one, the icon the service's website publishes. Tiles show only the logo; the name,
in the service's colours, appears only when there is no logo or it fails to load.

To use your own picture, put it in `~/.config/mediapi/icons/<id>.svg|png|webp|jpg`: it
always wins.

### Settings

`~/.config/mediapi/mediapi.conf` (see `mediapi.conf.example`) holds what is specific to one
Pi:

| Setting | |
|---|---|
| `KEYBOARD_LAYOUT` | XKB layout, e.g. `us`, `de`, `br` |
| `UPDATES` | `stable` (newest release, the default) or `main` (every commit) |
| `VPN` | `auto` (the VPN app installed, the default), `nordvpn`, `mullvad` or `none` (no VPN footer) |
| `VPN_LOCATIONS` | The buttons: `"label=location"` separated by `;`, the location as the VPN app names it. NordVPN: `"Brazil=Brazil; US=United_States; UK=United_Kingdom"` (the default); Mullvad: `"Brazil=br; US=us; UK=gb"` |

Your `services.json`, icons and settings stay outside the repository: updates never touch
them.

## Updates

The Pi installs new **releases** (version tags `vX.Y.Z`) by itself:

- **Once a day**, at 06:45, but only while the home screen is showing, so nothing being
  watched is cut off. Otherwise it retries every 30 minutes until 20:00, and a day missed
  with the Pi off is caught up at the next boot.
- **Right away**, from another computer:
  ```sh
  ssh <user>@<pi-address> systemctl --user start mediapi-update-now.service
  ```

Only what changed is restarted (the home server, the remote, the browser…). Changes under
`system/` need sudo: the update logs a warning and `~/mediapi/install.sh` has to be run by
hand. The home screen's bottom-right corner shows the version installed (`home v1.2.0`) and
the browser extension's (`ext 1.5`). A release deleted on GitHub makes the Pi go back to the
previous one. History: `journalctl --user -u mediapi-update -u mediapi-update-now`.

For a private copy of this repository, the Pi needs a read-only deploy key:
```sh
ssh-keygen -t ed25519 -N "" -C "mediapi (read-only)" -f ~/.ssh/mediapi_deploy
printf 'Host github.com\n  IdentityFile ~/.ssh/mediapi_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
gh repo deploy-key add ~/.ssh/mediapi_deploy.pub --repo <you>/mediapi --title "mediapi (read-only)"
```
and the clone uses `git@github.com:<you>/mediapi.git`.

## How it works

```
install.sh  uninstall.sh   what you run
home/           the home screen: server, page, services list, VPN
extension/      the Chromium extension (single tab, self-healing)
remote/         the HDMI-CEC remote
scripts/        browser, volume, logos, shortcuts; update and user-level install
config/         labwc keys and settings, volume bar, autostart, desktop shortcut
systemd/        user services and timers (all mediapi-*)
system/         system-wide settings, installed with sudo
profiles/xgimi/ the XGIMI MoGo's display settings (EDID)
tests/  docs/
```

Installed into `~/.local/share/mediapi` (the clone in `~/mediapi` is what updates).

| Part | Files | What it does |
|---|---|---|
| Home screen | `home/server.py`, `home/index.html`, `home/services.json` | A local server (127.0.0.1:8080) serving the page, the services list, the icons and the VPN controls. Accepts only requests addressed to itself (Host/Origin checks). |
| Logos | `scripts/fetch-icons.py` | Downloads logos and fonts at install, only from public `http(s)` addresses. |
| VPN | `home/vpn.py`, `home/server.py` (`/api/vpn`) | Calls the VPN's official app (NordVPN; Mullvad is supported but not yet tested on the hardware). Nothing turns the VPN on by itself. Another VPN is one small class in `vpn.py` (`status`, `connect`, `disconnect`). |
| Remote | `remote/`, `systemd/mediapi-cec.service`, `systemd/mediapi-remote.service` | The Pi presents itself to the TV as a CEC adapter so it receives the remote's keys, and turns them into tile navigation or mouse movement. |
| Volume | `scripts/vol.sh`, `scripts/wob-run.sh`, `config/wob/`, `systemd/mediapi-volume.service` | A volume bar over the video. |
| Keys and startup | `config/labwc/`, `config/autostart/`, `scripts/kiosk.sh` | F1/F2 shortcuts; opens Chromium fullscreen on the home screen. |
| Single tab | `extension/`, `scripts/browser.sh` | A small extension: going home closes the hidden tabs sites opened. It also watches the home screen. |
| Self-healing | `extension/background.js`, `scripts/browser-restart.sh`, `systemd/mediapi-browser-restart*` | Every 30 s the extension checks the home screen; if it stops responding it is reloaded, and after 2 failed reloads Chromium restarts. Chromium also restarts daily at 07:00 (only while home is showing). |
| Updates | `scripts/update.sh`, `scripts/install-user.sh`, `systemd/mediapi-update*` | Fetches the newest release (or `main`) and restarts only what changed. |
| Desktop | `scripts/desktop-entries.py`, `config/desktop/0-home.desktop` | One desktop shortcut per service, from the same list. |
| System | `system/`, `profiles/xgimi/` | Chromium policy (no translate prompt, no autofill, never saves passwords), persistent logs, Wi-Fi power saving off; the XGIMI's display settings. |

Logs: `journalctl --user -u 'mediapi-*'`.

## Known issues

- **Black screen with only a cursor** (XGIMI): the projector's display settings didn't
  arrive at boot. `install.sh` pins them (EDID, 1080p60) from `profiles/xgimi/xgimi-edid.bin` when
  the XGIMI is connected (`--edid` to pin them anyway).
- **The remote does nothing**: the XGIMI only sends key presses to a device that announces
  itself as a libcec adapter (vendor id `0x001582`, `cec-follower` running, "menu active").
  `mediapi-cec.service` does this; other TVs may need something different.
- **Streams stall**: Wi-Fi power saving is turned off (`system/wifi-powersave-off.conf`),
  since it caused latency spikes. If it still stalls, the Wi-Fi signal is the limit: use a
  cable or an access point near the screen. Check with `iw dev wlan0 get power_save`.
- **Letters go missing when typing over SSH** with `wtype` (often the `.`): paste with
  `wl-copy` + Ctrl+V instead. This is also why Chromium's autofill is off.
- **A change to the extension doesn't take effect**: Chromium keeps running the old code of
  an unpacked extension. Updates handle this; by hand: quit Chromium, delete
  `~/.config/chromium/Default/Service Worker` (logins are kept), start it again.

## Development

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Security problems:
[SECURITY.md](SECURITY.md).

```sh
python3 -m unittest discover -s tests     # home server, VPN, remote, logos, shortcuts, data files
bash tests/test-update.sh                 # the updater, against a fake GitHub
bash tests/test-install.sh                # install and uninstall, in a fake home folder
bash tests/test-container.sh              # install.sh/uninstall.sh for real, in a Raspberry Pi OS container (Docker)
shellcheck *.sh scripts/*.sh tests/*.sh
ruff check .
```

Tests use only Python's standard library. Changes reach `main` through pull requests:
GitHub Actions runs all of this on each one (the container test is skipped when only docs
change), and `main` only accepts them when everything passes. To publish a release, move the *Unreleased* notes in `CHANGELOG.md` under the
new version, commit, then:

```sh
git tag -a v1.2.0 -m "v1.2.0" && git push origin v1.2.0
gh release create v1.2.0 --notes "See CHANGELOG.md"
```

No tokens, passwords or logins are kept in this repository: logins live only in each
service's cookies on the Pi, and Chromium never saves passwords.

## License

MIT, see `LICENSE`.

Netflix, Prime Video, Disney+, HBO Max, Globoplay, YouTube, Crunchyroll, hayu, Dropout,
2nd Try, Apple TV, NordVPN, XGIMI and Raspberry Pi are trademarks of their owners. This
project is not affiliated with or endorsed by any of them. It only links to their websites;
the logos are downloaded on your own device, from Wikimedia Commons or the services'
websites.
