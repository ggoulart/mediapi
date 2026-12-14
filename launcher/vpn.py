"""VPN providers for the home screen's footer.

Chosen in ~/.config/mediapi/mediapi.conf:
  VPN=auto        the first VPN app installed: nordvpn, then mullvad (the default)
  VPN=nordvpn     NordVPN's official app (`nordvpn`)
  VPN=mullvad     Mullvad's official app (`mullvad`)
  VPN=none        no VPN: the footer is hidden
  VPN_LOCATIONS="Brazil=Brazil; US=United_States; UK=United_Kingdom"
                  the buttons: "label=location", the location as the provider names it
                  (NordVPN: a country/city like United_States; Mullvad: a code like us)

A provider is a class with `command` (its app), `status()`, `connect(location)` and
`disconnect()`; add one to PROVIDERS to support another VPN.
"""
import re
import shutil
import subprocess
from pathlib import Path

SETTINGS = Path.home() / ".config/mediapi/mediapi.conf"


def run(*args, timeout=60):
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    return r.returncode, (r.stdout + r.stderr).replace("\r", "\n")  # drops CLI spinners


def last_line(out):
    lines = [x.strip() for x in out.splitlines() if x.strip()]
    return lines[-1][:200] if lines else "failed"


class NordVPN:
    command = "nordvpn"
    locations = "Brazil=Brazil; US=United_States; UK=United_Kingdom"

    def status(self):
        """(connected, country)"""
        _, out = run(self.command, "status", timeout=10)
        connected = bool(re.search(r"Status:\s*Connected", out))
        m = re.search(r"Country:\s*(.+)", out)
        return connected, (m.group(1).strip() if connected and m else None)

    def connect(self, location):
        return run(self.command, "connect", location, timeout=90)

    def disconnect(self):
        return run(self.command, "disconnect", timeout=90)


class Mullvad:
    """Not tested on the hardware yet: the status text is parsed for both the older
    ("Connected to <relay> in <city>, <country>") and newer ("Visible location: <country>,
    <city>") formats of `mullvad status`."""
    command = "mullvad"
    locations = "Brazil=br; US=us; UK=gb"

    def status(self):
        _, out = run(self.command, "status", timeout=10)
        connected = out.lstrip().startswith("Connected")
        m = (re.search(r"Visible location:\s*([^,.\n]+)", out)
             or re.search(r"Connected to \S+ in [^,\n]+, ([^.\n]+)", out))
        return connected, (m.group(1).strip() if connected and m else None)

    def connect(self, location):
        code, out = run(self.command, "relay", "set", "location", location, timeout=30)
        if code != 0:
            return code, out
        return run(self.command, "connect", "--wait", timeout=90)

    def disconnect(self):
        return run(self.command, "disconnect", "--wait", timeout=90)


PROVIDERS = {"nordvpn": NordVPN, "mullvad": Mullvad}


def read_settings(path=None):
    """KEY=VALUE lines of mediapi.conf (a shell file: quotes and comments allowed)."""
    path = path or SETTINGS
    values = {}
    try:
        text = path.read_text()
    except OSError:
        return values
    for line in text.splitlines():
        m = re.match(r"\s*([A-Z_][A-Z0-9_]*)=(.*)", line)
        if m:
            v = m.group(2).strip()
            quoted = re.match(r"""(["'])(.*?)\1""", v)  # "a; b"  # a comment
            values[m.group(1)] = quoted.group(2) if quoted else v.split(" #")[0].strip()
    return values


def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def parse_locations(text):
    """"Brazil=Brazil; US=United_States" -> [{"id": "brazil", "label": "Brazil", "location": ...}]"""
    out = []
    for part in text.split(";"):
        label, sep, location = part.partition("=")
        label, location = label.strip(), location.strip()
        taken = {x["id"] for x in out} | {"", "off"}
        if sep and label and location and slug(label) not in taken:
            out.append({"id": slug(label), "label": label, "location": location})
    return out


def configured(settings=None):
    """(provider instance or None, locations)"""
    settings = read_settings() if settings is None else settings
    choice = settings.get("VPN", "auto").lower()
    if choice == "auto":
        choice = next((name for name, p in PROVIDERS.items() if shutil.which(p.command)), "none")
    provider = PROVIDERS.get(choice)
    if provider is None:
        return None, []
    provider = provider()
    return provider, parse_locations(settings.get("VPN_LOCATIONS") or provider.locations)


def matching(locations, country):
    """The location whose label or name is the country the provider reports."""
    def norm(s):
        return re.sub(r"[\s_-]+", " ", (s or "").lower()).strip()
    return next((x["id"] for x in locations
                 if norm(country) in (norm(x["label"]), norm(x["location"]))), None)
