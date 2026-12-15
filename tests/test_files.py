"""The repository's data files: services.json fields, JSON validity, the JavaScript parses."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

FIELDS = {"id", "name", "url", "icon_url", "invert", "logo_size", "cover", "label", "font",
          "font_url", "font_weight", "bg", "fg", "hidden"}


class ServicesJson(unittest.TestCase):
    services = json.loads((ROOT / "home/services.json").read_text())

    def test_fields(self):
        for s in self.services:
            with self.subTest(s.get("id")):
                self.assertLessEqual(set(s), FIELDS, "unknown field (typo?)")
                self.assertRegex(s["id"], r"^[a-z0-9-]+$")  # the icon/font URLs depend on it
                self.assertTrue(s["name"])
                self.assertTrue(s["url"].startswith("https://"))
                self.assertIn("bg", s)
                self.assertIn("fg", s)
                icon = s.get("icon_url")
                self.assertTrue(icon is None or icon is False or icon.startswith("https://"))
                if "font_url" in s:
                    self.assertTrue(s["font_url"].startswith("https://"))

    def test_unique_ids(self):
        ids = [s["id"] for s in self.services]
        self.assertEqual(len(ids), len(set(ids)))


class OtherFiles(unittest.TestCase):
    def test_json_files_parse(self):
        for f in ("extension/manifest.json", "system/chromium-policy.json"):
            with self.subTest(f):
                json.loads((ROOT / f).read_text())

    def test_example_settings(self):
        conf = (ROOT / "mediapi.conf.example").read_text()
        self.assertRegex(conf, r"(?m)^UPDATES=(stable|main)$")
        self.assertRegex(conf, r"(?m)^KEYBOARD_LAYOUT=\w+$")
        self.assertRegex(conf, r"(?m)^#? ?VPN=(auto|none|nordvpn|mullvad)\b")

    def test_installer_copies_every_file(self):
        """Each file of home/, remote/ and the scripts the Pi runs is named in install-user.sh
        (a new file left out would be missing on the Pi)."""
        installer = (ROOT / "scripts/install-user.sh").read_text()
        not_installed = {"install-user.sh", "uninstall-user.sh", "update.sh", "remove-1.0.sh"}
        for folder in ("home", "remote", "scripts"):
            for f in sorted((ROOT / folder).iterdir()):
                if f.is_file() and not f.name.startswith(".") and f.name not in not_installed:
                    with self.subTest(f"{folder}/{f.name}"):
                        self.assertIn(f"{folder}/{f.name}", installer)

    def test_service_names(self):
        """All mediapi-*, so they can't clash with services of the Pi's own."""
        for f in (ROOT / "systemd").iterdir():
            with self.subTest(f.name):
                self.assertTrue(f.name.startswith("mediapi-"))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_javascript_parses(self):
        html = (ROOT / "home/index.html").read_text()
        scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
        self.assertTrue(scripts)
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "index.js"
            page.write_text("\n".join(scripts))
            for f in (page, ROOT / "extension/background.js"):
                with self.subTest(f.name):
                    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
