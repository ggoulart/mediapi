#!/usr/bin/env python3
"""Desktop shortcuts (~/Desktop/<id>.desktop), one per service of the home screen: the same
list (home/services.json merged with ~/.config/mediapi/services.json) and icons.
Run by install-user.sh after fetch-icons.py. Shortcuts it made earlier for services no
longer in the list are removed; other files on the Desktop are left alone."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "home"))
import server  # noqa: E402  (services(): the merged list, with icons)

DESKTOP = Path.home() / "Desktop"
MARK = "X-Mediapi-Service"


def main():
    DESKTOP.mkdir(exist_ok=True)
    browser = Path.home() / ".local/share/mediapi/scripts/browser.sh"
    wanted = set()
    for s in server.services():
        icon = "chromium"
        if s.get("icon"):  # /icons/<kind>/<file> -> the file itself
            kind, name = s["icon"].split("/")[2:4]
            icon = str(server.ICON_DIRS[kind] / name)
        path = DESKTOP / f"{s['id']}.desktop"
        path.write_text(
            "[Desktop Entry]\nType=Application\n"
            f"Name={s['name']}\nIcon={icon}\n"
            f"Exec={browser} --start-fullscreen {s['url']}\n"
            f"{MARK}={s['id']}\n")
        wanted.add(path.name)
    for old in DESKTOP.glob("*.desktop"):
        if old.name not in wanted and MARK in old.read_text(errors="replace"):
            old.unlink()
    print(f"desktop: {len(wanted)} shortcuts")


if __name__ == "__main__":
    main()
