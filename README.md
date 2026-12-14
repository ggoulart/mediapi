# mediapi

A Raspberry Pi 5 connected over HDMI to an XGIMI projector, used as a streaming hub:
a home screen with the services as large tiles, one-button NordVPN, and control
through the projector's own remote (HDMI-CEC) and the Rii mini X1 keyboard.

System: Raspberry Pi OS Trixie 64-bit (labwc/Wayland), Chromium with Widevine.

![Home screen](docs/home-screen.jpg)

## What's included

| Part | Files | What it does |
|---|---|---|
| Home screen | `launcher/server.py`, `launcher/index.html`, `launcher/services.json`, `bin/fetch-icons.py` | Local server (127.0.0.1:8080) with one tile per service (6 per row; default list: Netflix, Prime Video, Disney+, HBO Max, Globoplay, YouTube, Crunchyroll, hayu, Dropout, 2nd Try and Apple TV). VPN footer: off, Brazil, USA, United Kingdom. Arrow-key navigation. See *Services and icons*. |
| VPN | `server.py` (`/api/vpn`) | Calls the official `nordvpn` client (NordLynx). No service turns the VPN on by itself. |
| Projector remote | `bin/cec-keymap.py`, `bin/cec-remote.py`, `systemd/cec*.service` | The Pi presents itself as a libcec adapter so the XGIMI sends it key presses. On the home screen, arrows/OK move between tiles; inside the services, arrows move the mouse (holding accelerates, scrolls the page at the edge), OK clicks (holding it 2 s reloads the page) and Back goes to the home screen. |
| Fullscreen volume | `bin/vol.sh`, `bin/wob-run.sh`, `config/wob/wob.ini`, `systemd/wob.service` | Volume bar in the top-right corner, over the video. |
| Shortcuts | `config/labwc/rc.xml` | F1 = home screen, F2 = fullscreen, Rii volume keys. |
| Autostart | `config/autostart/mediapi-launcher.desktop`, `bin/kiosk.sh` | Opens Chromium on the home screen, fullscreen. |
| Stuck home screen | `launcher/single-tab/background.js`, `bin/browser-restart.sh`, `systemd/browser-restart*.{service,timer}` | Chromium restarts every day at 07:00, only while the home screen is showing (otherwise it retries every 30 min until 20:00). Every 30 s the extension checks the visible home screen; if it stops responding it is reloaded, and after 2 failed reloads Chromium restarts. |
| Logs | `system/journald-persistent.conf` | Persistent journal: `journalctl --user -u cec-remote -u launcher -u browser-restart -u browser-restart-daily -u mediapi-update -u mediapi-update-now`. |
| Updates | `update.sh`, `install-user.sh`, `systemd/mediapi-update.{service,timer}` | The Pi installs the newest release (or `main`) from GitHub once a day, or on request. See below. |
| Desktop icons | `bin/desktop-entries.py`, `desktop/0-home.desktop` | One shortcut per service, generated from the same list as the home screen (with its icon). |
| Black screen with cursor | `system/xgimi-edid.bin`, `system/initramfs-hook-edid-xgimi`, `system/cmdline.txt.example` | Pins the XGIMI EDID to 1080p60 from boot. |
| Single tab | `launcher/single-tab/`, `bin/browser.sh` | Going home closes the other (hidden) tabs. |
| Chromium | `system/chromium-policy.json` | Home page, no translate prompt, no autofill, never saves passwords. |

## Services and icons

The tiles come from `launcher/services.json`:

```json
{ "id": "netflix", "name": "Netflix", "url": "https://www.netflix.com/browse",
  "icon_url": "https://assets.nflxext.com/en_us/layout/ecweb/netflix-app-icon_152.jpg",
  "bg": "#000", "fg": "#e50914" }
```

`icon_url` (optional) is where the service's logo is downloaded from (`false`: no icon,
the tile shows the name); `invert`, `logo_size` and `cover` adjust how it's shown (below);
`bg` is any CSS background (colour or gradient) and `fg` the colour of the name. For the
name shown without an icon: `label` (the text as the logo writes it, default `name`) and
a free font close to the brand's, `font` + `font_url` (a font file or a Google Fonts CSS
link, downloaded at install) + `font_weight`.

To change them on your Pi, create `~/.config/mediapi/services.json` (kept out of the
repository). It is merged with the default list by `id`, so it only needs what differs:

```json
[
  { "id": "hayu", "hidden": true },
  { "id": "disney", "invert": true },
  { "id": "mubi", "name": "MUBI", "url": "https://mubi.com/", "bg": "#001489", "fg": "#fff" }
]
```

An entry with a known `id` changes those fields (`"hidden": true` removes the tile); a new
`id` adds a service at the end.

No logos are shipped, only their addresses (most point to Wikimedia Commons). At install,
`bin/fetch-icons.py` downloads each one into `~/.cache/mediapi/icons/`: the logo from
`icon_url`, or, without one (or if it fails), the app icon the service's website
publishes. Tiles show only the logo; the name, in the service's colours, appears only
when there is no icon or it fails to load. To use your own picture, put it in
`~/.config/mediapi/icons/<id>.svg|png|webp|jpg`: it always wins. Display options:
`"invert": true` turns a dark logo white, `"logo_size": "40%"` makes it smaller (default
70% of the tile's width), `"cover": true` makes the picture fill the whole tile.

## Local settings

`~/.config/mediapi/mediapi.conf` (see `mediapi.conf.example`) holds what is specific to
one Pi, kept out of the repository: the keyboard layout (`KEYBOARD_LAYOUT=us`) and which
updates it takes (`UPDATES=stable` or `main`, see [Updates](#updates)).

## Installing on a fresh SD card

1. Flash **Raspberry Pi OS (64-bit)** with Raspberry Pi Imager: hostname `mediapi`,
   a user with automatic login, Wi-Fi, and key-only SSH.
2. Only for a private repository, a read-only deploy key on the Pi (a public one needs
   no key: clone it over HTTPS, `https://github.com/<you>/mediapi.git`):
   ```sh
   ssh-keygen -t ed25519 -N "" -C "mediapi pi deploy (read-only)" -f ~/.ssh/mediapi_deploy
   printf 'Host github.com\n  IdentityFile ~/.ssh/mediapi_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
   ```
   and add `~/.ssh/mediapi_deploy.pub` to your repository as a read-only deploy key
   (`gh repo deploy-key add <the .pub file> --repo <you>/mediapi --title "mediapi Pi (read-only)"`).
3. On the Pi:
   ```sh
   git clone git@github.com:<you>/mediapi.git ~/mediapi
   cd ~/mediapi && ./install.sh          # --no-nordvpn / --no-edid to skip those
   sudo reboot
   ```
4. Log in to NordVPN with a token (see the end of `install.sh`) and sign in to the services in Chromium.

## Controls

| Key | Action |
|---|---|
| Arrows + OK (projector remote or keyboard) | Pick a tile on the home screen / move the mouse and click inside the services |
| Back (remote), or F1 | Home screen |
| OK (remote) held 2 s | Reload the page (F5) |
| F2 | Enter/exit fullscreen |
| Fn + F3…F8 | Volume and media |

## Notes

- The XGIMI only sends remote key presses if the Pi announces itself as libcec
  (vendor id `0x001582`, `cec-follower` running and "menu active"). This lives in `cec.service`.
- Netflix in Chromium plays at 1080p (Widevine L3).
- Chromium's translate bar and autofill are disabled by policy.
  Autofill interfered with typing through `wtype` (letters went missing).
- When typing logins over SSH, `wtype` drops the dot (`.`) in some fields: paste with
  `wl-copy` + Ctrl+V (package `wl-clipboard`) instead. Passwords go from the Mac clipboard
  straight to the Pi's (`pbpaste | ssh mediapi wl-copy`) and both are cleared right after.
- Chromium never saves passwords: logins live only in each service's cookies.
- Wi-Fi power saving is disabled (`system/wifi-powersave-off.conf`): with it on, the Pi's Wi-Fi
  had latency spikes and packet loss. Check with `/usr/sbin/iw dev wlan0 get power_save`.
  If streams still stall, the signal is the limit (5 GHz at about -69 dBm by the projector):
  use an Ethernet cable, powerline or a mesh/access point near the projector.
- Fullscreen hides the tab strip, so tabs opened by sites piled up unseen. The small
  `launcher/single-tab` extension (loaded with `--load-extension`) leaves tabs alone while a
  service is in use and closes every other tab when one arrives at the home screen
  (F1 / Back). Popup windows (Sign in with Apple/Google) are never touched.
  **Updating it:** Chromium keeps running the old service-worker code of an unpacked
  extension even after a version bump. Quit Chromium, delete
  `~/.config/chromium/Default/Service Worker` (logins live in cookies and are kept), relaunch.
- No tokens, passwords or logins are kept in this repository.

## Updates

The Pi follows releases (or, with `UPDATES=main` in `mediapi.conf`, every commit on `main`).
A release is a version tag:

```sh
git tag -a v1.2.0 -m "v1.2.0"         # MAJOR.MINOR.PATCH
git push origin v1.2.0
gh release create v1.2.0 --generate-notes   # optional: release notes on GitHub
```

- **Once a day**, at 06:45, `mediapi-update.timer` runs `update.sh --wait`: it fetches the
  newest release (or `main`) and installs it **only while the home screen is showing**
  (nothing being watched);
  otherwise it retries every 30 minutes until 20:00. A day missed with the Pi off is
  caught up at the next boot.
- **Right away, on request**, from the Mac:
  ```sh
  ssh <user>@<pi-address> systemctl --user start mediapi-update-now.service
  ```
  This applies immediately, even in the middle of something.
- The new commit's `install-user.sh --restart-changed` restarts only what changed: the home
  server, the remote, wob, labwc's config, the timers. A change to the extension or
  `bin/kiosk.sh` restarts Chromium with a fresh service-worker cache; anything else just
  reloads the home screen.
- Changes under `system/` (Chromium policy, EDID, Wi-Fi, journald) need sudo: the update
  logs a warning, and `~/mediapi/install.sh` has to be run by hand.
- The home screen's bottom-right corner shows `home <version> · ext <version>`: the release
  installed (`v1.2.0`, or `v1.2.0-3-g1a2b3c4` = 3 commits after it on `main`) and the extension version Chromium is actually running (`—` = an old copy).
- History: `journalctl --user -u mediapi-update -u mediapi-update-now`.

## License

MIT, see `LICENSE`.

Netflix, Prime Video, Disney+, HBO Max, Globoplay, YouTube, Crunchyroll, hayu, Dropout,
2nd Try, Apple TV, NordVPN, XGIMI and Raspberry Pi are trademarks of their owners. This
project is not affiliated with or endorsed by any of them; it only links to their
websites, and the icons shown are downloaded from those websites on your own device.
