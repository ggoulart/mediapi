#!/usr/bin/env python3
"""mediapi home screen: serves the page and controls the VPN (localhost only)."""
import json
import os
import shutil
import re
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import vpn

ROOT = Path(__file__).resolve().parent
CONFIG = Path.home() / ".config/mediapi"
# Icons: your own (~/.config/mediapi/icons) win over the ones fetch-icons.py downloaded
ICON_DIRS = {"user": CONFIG / "icons", "site": Path.home() / ".cache/mediapi/icons"}
ICON_TYPES = {"svg": "image/svg+xml", "png": "image/png", "webp": "image/webp", "jpg": "image/jpeg"}
FONT_DIR = Path.home() / ".cache/mediapi/fonts"
FONT_TYPES = {"woff2": "font/woff2", "woff": "font/woff", "ttf": "font/ttf", "otf": "font/otf"}
FONT_PATH = re.compile(r"/fonts/([a-z0-9-]+)\.(woff2|woff|ttf|otf)")
ICON_PATH = re.compile(r"/icons/(user|site)/([a-z0-9-]+)\.(svg|png|webp|jpg)")
# busy: the button being applied; chosen: the last location connected through this
# server (some providers report a country that doesn't match the button's name)
state = {"busy": None, "error": None, "chosen": None, "home_seen": 0.0}
lock = threading.Lock()


def vpn_status():
    """The footer: the provider (None = no VPN: hidden), its buttons, and what is active."""
    provider, locations = vpn.configured()
    status = {"provider": provider and provider.command,
              "locations": [{"id": x["id"], "label": x["label"]} for x in locations],
              "connected": False, "country": None, "active": "off",
              "busy": state["busy"], "error": state["error"]}
    if provider is None:
        return status
    try:
        connected, country = provider.status()
    except FileNotFoundError:
        status["error"] = f"{provider.command} is not installed"
        return status
    except Exception as e:  # daemon down, timeout...
        status["error"] = str(e)
        return status
    status["connected"], status["country"] = connected, country
    if connected:
        ids = [x["id"] for x in locations]
        status["active"] = (vpn.matching(locations, country)
                            or (state["chosen"] if state["chosen"] in ids else None))
    return status


def run_vpn(provider, target):
    """target: a location dict, or None to disconnect."""
    try:
        code, out = provider.connect(target["location"]) if target else provider.disconnect()
        state["error"] = None if code == 0 else vpn.last_line(out)
        if code == 0:
            state["chosen"] = target and target["id"]
    except Exception as e:
        state["error"] = str(e)
    finally:
        state["busy"] = None
        lock.release()


ALLOWED = {"localhost:8080", "127.0.0.1:8080"}


WLRCTL = shutil.which("wlrctl") or os.path.expanduser("~/.local/opt/wlrctl/usr/bin/wlrctl")
WAYLAND_ENV = {**os.environ, "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-0"),
               "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")}


def nudge_pointer():
    """Move the pointer 1 px and back: Chromium only refreshes the cursor shape on
    mouse movement, so without this the previous page's cursor stays on the home screen."""
    for dx in ("1", "-1"):
        subprocess.run([WLRCTL, "pointer", "move", dx, "0"], env=WAYLAND_ENV,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)


def services():
    """The tiles: the default list (services.json) merged with ~/.config/mediapi/services.json,
    by id: an entry there changes fields of a default one ("hidden": true removes it) or, with
    a new id, adds a service at the end. Each gets "icon" (URL) and "icon_kind" (user/site)
    when an icon file exists."""
    items = json.loads((ROOT / "services.json").read_text())
    own_file = CONFIG / "services.json"
    if own_file.exists():
        own = {o["id"]: o for o in json.loads(own_file.read_text())}
        items = [{**d, **own.pop(d["id"], {})} for d in items]
        items += [o for o in own.values() if "name" in o and "url" in o]
        items = [s for s in items if not s.get("hidden")]
    for s in items:
        for kind, folder in ICON_DIRS.items():
            found = [f for f in sorted(folder.glob(s["id"] + ".*")) if f.suffix[1:] in ICON_TYPES]
            if found:
                s["icon"], s["icon_kind"] = f"/icons/{kind}/{found[0].name}", kind
                break
        font = [f for f in sorted(FONT_DIR.glob(s["id"] + ".*")) if f.suffix[1:] in FONT_TYPES]
        if font:
            s["font_file"] = f"/fonts/{font[0].name}"
    return items


class Handler(BaseHTTPRequestHandler):
    def trusted(self, post=False):
        """Blocks DNS rebinding (Host) and outside sites calling the API (Origin)."""
        if self.headers.get("Host") not in ALLOWED:
            return False
        origin = self.headers.get("Origin")
        if post and origin is not None and origin.removeprefix("http://") not in ALLOWED:
            # the single-tab extension's watchdog (no web page can send this Origin)
            return self.path == "/api/browser/restart" and origin.startswith("chrome-extension://")
        return True

    def forbid(self):
        self.send_response(403)
        self.end_headers()

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if ctype == "image/svg+xml":  # downloaded SVGs: never run scripts, even if opened directly
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.trusted():
            return self.forbid()
        if self.path in ("/", "/index.html"):
            self.send(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/vpn":
            self.send(200, json.dumps(vpn_status()))
        elif self.path == "/api/services":
            self.send(200, json.dumps(services()))
        elif m := ICON_PATH.fullmatch(self.path):
            f = ICON_DIRS[m.group(1)] / f"{m.group(2)}.{m.group(3)}"
            if not f.is_file():
                return self.send(404, "{}")
            self.send(200, f.read_bytes(), ICON_TYPES[m.group(3)])
        elif m := FONT_PATH.fullmatch(self.path):
            f = FONT_DIR / f"{m.group(1)}.{m.group(2)}"
            if not f.is_file():
                return self.send(404, "{}")
            self.send(200, f.read_bytes(), FONT_TYPES[m.group(2)])
        elif self.path == "/api/version":
            # written at install time (install.sh / deploy): git commit of the files installed
            try:
                home = (ROOT / "VERSION").read_text().strip()
            except OSError:
                home = "?"
            self.send(200, json.dumps({"home": home}))
        elif self.path == "/api/here":
            # the home screen reports "I'm open" every second while visible
            self.send(200, json.dumps({"home": time.monotonic() - state["home_seen"] < 2.5}))
        else:
            self.send(404, "{}")

    def do_POST(self):
        if not self.trusted(post=True):
            return self.forbid()
        if self.path == "/api/browser/restart":
            # the extension's watchdog: the home screen stays stuck even after reloading
            print("home screen stuck after reloads: restarting Chromium", flush=True)
            subprocess.Popen(["systemctl", "--user", "start", "--no-block",
                              "mediapi-browser-restart.service"])
            return self.send(202, "{}")
        if self.path == "/api/nudge":
            nudge_pointer()
            return self.send(200, "{}")
        if self.path in ("/api/here", "/api/away"):
            state["home_seen"] = time.monotonic() if self.path == "/api/here" else 0.0
            return self.send(200, "{}")
        m = re.fullmatch(r"/api/vpn/([a-z0-9-]+)", self.path)
        if not m:
            return self.send(404, "{}")
        provider, locations = vpn.configured()
        target = next((x for x in locations if x["id"] == m.group(1)), None)
        if provider is None or (target is None and m.group(1) != "off"):
            return self.send(404, "{}")
        if not lock.acquire(blocking=False):
            return self.send(409, json.dumps({"error": "busy"}))
        state["busy"], state["error"] = m.group(1), None
        threading.Thread(target=run_vpn, args=(provider, target), daemon=True).start()
        self.send(202, json.dumps({"ok": True}))


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8080), Handler).serve_forever()
