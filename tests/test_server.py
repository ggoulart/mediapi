"""Home screen server: the services list (merge, icons, fonts) and the HTTP API's guards."""
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from helpers import ROOT, load

server = load("server", "launcher/server.py")
DEFAULT_IDS = [s["id"] for s in json.loads((ROOT / "launcher/services.json").read_text())]


class Home(unittest.TestCase):
    """A temporary ~/.config/mediapi and ~/.cache/mediapi for each test."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / "config"
        dirs = {"user": self.config / "icons", "site": self.home / "cache/icons"}
        fonts = self.home / "cache/fonts"
        for d in (*dirs.values(), fonts):
            d.mkdir(parents=True)
        for name, value in (("CONFIG", self.config), ("ICON_DIRS", dirs), ("FONT_DIR", fonts)):
            patcher = mock.patch.object(server, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.dirs, self.fonts = dirs, fonts

    def own(self, items):
        (self.config / "services.json").write_text(json.dumps(items))


class Services(Home):
    def test_default_list(self):
        self.assertEqual([s["id"] for s in server.services()], DEFAULT_IDS)

    def test_own_list_is_merged_by_id(self):
        self.own([
            {"id": "hayu", "hidden": True},
            {"id": "disney", "invert": True, "bg": "#000"},
            {"id": "mubi", "name": "MUBI", "url": "https://mubi.com/"},
            {"id": "incomplete"},  # a new id without name/url is ignored
        ])
        items = server.services()
        ids = [s["id"] for s in items]
        self.assertNotIn("hayu", ids)
        self.assertNotIn("incomplete", ids)
        self.assertEqual(ids[-1], "mubi")
        disney = next(s for s in items if s["id"] == "disney")
        self.assertTrue(disney["invert"])
        self.assertEqual(disney["bg"], "#000")
        self.assertEqual(disney["name"], "Disney+")  # other fields kept

    def test_own_icon_wins_over_downloaded(self):
        (self.dirs["user"] / "netflix.svg").write_text("<svg/>")
        (self.dirs["site"] / "netflix.png").write_bytes(b"png")
        (self.dirs["site"] / "prime.svg").write_text("<svg/>")
        (self.dirs["site"] / "youtube.txt").write_text("not an icon")
        by_id = {s["id"]: s for s in server.services()}
        self.assertEqual((by_id["netflix"]["icon"], by_id["netflix"]["icon_kind"]),
                         ("/icons/user/netflix.svg", "user"))
        self.assertEqual(by_id["prime"]["icon"], "/icons/site/prime.svg")
        self.assertNotIn("icon", by_id["youtube"])

    def test_font_file(self):
        (self.fonts / "globoplay.woff2").write_bytes(b"wOF2")
        by_id = {s["id"]: s for s in server.services()}
        self.assertEqual(by_id["globoplay"]["font_file"], "/fonts/globoplay.woff2")
        self.assertNotIn("font_file", by_id["netflix"])


class VpnStatus(unittest.TestCase):
    def test_connected_with_spinner(self):
        out = "\r-\r  \r\\\rStatus: Connected\nServer: Brazil #12\nCountry: Brazil\n"
        with mock.patch.object(server, "nordvpn", return_value=(0, out)):
            status = server.vpn_status()
        self.assertTrue(status["connected"])
        self.assertEqual(status["country"], "Brazil")

    def test_disconnected(self):
        with mock.patch.object(server, "nordvpn", return_value=(0, "Status: Disconnected\n")):
            status = server.vpn_status()
        self.assertFalse(status["connected"])
        self.assertIsNone(status["country"])

    def test_client_missing(self):
        with mock.patch.object(server, "nordvpn", side_effect=FileNotFoundError("nordvpn")):
            status = server.vpn_status()
        self.assertFalse(status["connected"])
        self.assertIn("nordvpn", status["error"])


class Api(Home):
    def setUp(self):
        super().setUp()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def request(self, method, path, host="localhost:8080", origin=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=5)
        headers = {"Host": host}
        if origin:
            headers["Origin"] = origin
        conn.request(method, path, headers=headers)
        r = conn.getresponse()
        body = r.read()
        conn.close()
        return r.status, dict(r.getheaders()), body

    def test_home_page(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"<html", body.lower())

    def test_other_host_is_refused(self):  # DNS rebinding
        self.assertEqual(self.request("GET", "/api/services", host="evil.example:8080")[0], 403)

    def test_services(self):
        status, _, body = self.request("GET", "/api/services")
        self.assertEqual(status, 200)
        self.assertEqual([s["id"] for s in json.loads(body)], DEFAULT_IDS)

    def test_svg_icon_cannot_run_scripts(self):
        (self.dirs["site"] / "netflix.svg").write_text("<svg/>")
        status, headers, _ = self.request("GET", "/icons/site/netflix.svg")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/svg+xml")
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_icon_paths_stay_in_their_folder(self):
        for path in ("/icons/site/../server.py", "/icons/site/..%2fx.svg", "/icons/other/x.svg",
                     "/icons/site/missing.svg", "/fonts/../x.woff2"):
            self.assertEqual(self.request("GET", path)[0], 404, path)

    def test_post_from_a_website_is_refused(self):
        self.assertEqual(self.request("POST", "/api/vpn/br", origin="https://evil.example")[0], 403)

    def test_browser_restart_only_from_the_extension(self):
        with mock.patch.object(server.subprocess, "Popen") as popen, mock.patch("builtins.print"):
            refused = self.request("POST", "/api/browser/restart", origin="https://evil.example")[0]
            popen.assert_not_called()
            accepted = self.request("POST", "/api/browser/restart", origin="chrome-extension://abc")[0]
            popen.assert_called_once()
        self.assertEqual((refused, accepted), (403, 202))

    def test_here_and_away(self):
        self.request("POST", "/api/here", origin="http://localhost:8080")
        self.assertTrue(json.loads(self.request("GET", "/api/here")[2])["home"])
        self.request("POST", "/api/away", origin="http://localhost:8080")
        self.assertFalse(json.loads(self.request("GET", "/api/here")[2])["home"])

    def test_vpn_unknown_target_and_busy(self):
        self.assertEqual(self.request("POST", "/api/vpn/xx")[0], 404)
        self.assertTrue(server.lock.acquire(blocking=False))
        try:
            self.assertEqual(self.request("POST", "/api/vpn/br")[0], 409)
        finally:
            server.lock.release()


if __name__ == "__main__":
    unittest.main()
