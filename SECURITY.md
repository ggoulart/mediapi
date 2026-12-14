# Security

## Reporting a problem

Please report security problems **privately**, not in a public issue: on GitHub, open the
repository's **Security** tab and choose **Report a vulnerability**. Include what you found,
how to reproduce it, and what an attacker could do with it.

You'll get an answer within a week. Once a fix is released, the report can be made public,
with credit to you if you like.

## Supported versions

Only the latest release gets fixes. Installed Pis update to it by themselves (see *Updates* in
the README), so a fix reaches them within a day of its release.

## What mediapi protects

mediapi runs on a Pi that browses the web, so the main risk is a **website** (open in
Chromium on the Pi) trying to control the Pi through mediapi's local server.

| Part | Protection |
|---|---|
| Home screen server | Listens only on 127.0.0.1:8080. Accepts only requests addressed to `localhost:8080` (blocks DNS rebinding) and, for actions, only from its own page (`Origin`), so other sites can't switch the VPN or restart the browser. The browser restart also accepts the mediapi extension. |
| Files it serves | Only the page, and icons and fonts from their own folders, by fixed patterns (no path traversal). SVG icons are served with a policy that blocks scripts. |
| Logo downloads | Only `http(s)`, and only to public internet addresses, checked on the address actually connected to (no local files, nothing on the Pi or the home network), with size and type limits. |
| Updates | Fetched over HTTPS from GitHub; a Pi installs only release tags (or `main`, if its owner chose so). |
| Secrets | None in the repository. Logins live in each service's cookies on the Pi; Chromium never saves passwords (policy). VPN logins stay in the VPN's own app. |

These protections have tests in `tests/` (`test_server.py`, `test_fetch_icons.py`).

## Out of scope

- Someone with physical access to the Pi, or able to log in to it (SSH, the desktop).
- The streaming services, the VPN apps, Chromium and Raspberry Pi OS themselves: please
  report those to their makers.
