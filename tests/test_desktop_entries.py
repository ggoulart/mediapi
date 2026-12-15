"""Desktop shortcuts: one per service, stale ones of ours removed, other files left alone."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import load

de = load("desktop_entries", "scripts/desktop-entries.py")


class DesktopEntries(unittest.TestCase):
    def test_shortcuts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            desktop, config = tmp / "Desktop", tmp / "config"
            dirs = {"user": config / "icons", "site": tmp / "cache/icons"}
            for d in (desktop, *dirs.values()):
                d.mkdir(parents=True)
            (dirs["site"] / "netflix.svg").write_text("<svg/>")
            (desktop / "oldservice.desktop").write_text("[Desktop Entry]\nX-Mediapi-Service=oldservice\n")
            (desktop / "notes.desktop").write_text("[Desktop Entry]\nName=Mine\n")
            with mock.patch.object(de, "DESKTOP", desktop), \
                    mock.patch.multiple(de.server, CONFIG=config, ICON_DIRS=dirs, FONT_DIR=tmp / "fonts"), \
                    mock.patch("sys.stdout"):
                de.main()
            names = {f.name for f in desktop.iterdir()}
            ids = [s["id"] for s in de.server.services()]
            self.assertEqual(names, {f"{i}.desktop" for i in ids} | {"notes.desktop"})
            netflix = (desktop / "netflix.desktop").read_text()
            self.assertIn(f"Icon={dirs['site'] / 'netflix.svg'}\n", netflix)
            self.assertIn("--start-fullscreen https://www.netflix.com/browse\n", netflix)
            self.assertIn("Icon=chromium\n", (desktop / "prime.desktop").read_text())


if __name__ == "__main__":
    unittest.main()
