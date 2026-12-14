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


class FakeVpn:
    command = "fakevpn"

    def __init__(self, connected=False, country=None):
        self.connected, self.country, self.calls = connected, country, []

    def status(self):
        return self.connected, self.country

    def connect(self, location):
        self.calls.append(("connect", location))
        return 0, ""

    def disconnect(self):
        self.calls.append(("disconnect",))
        return 0, ""


class VpnStatus(unittest.TestCase):
    def setUp(self):
        self.locations = server.vpn.parse_locations("Brazil=Brazil; US=United_States; Home=se-sto")
        server.state.update(busy=None, error=None, chosen=None)

    def status(self, provider):
        with mock.patch.object(server.vpn, "configured", return_value=(provider, self.locations)):
            return server.vpn_status()

    def test_no_vpn_hides_the_footer(self):
        status = self.status(None)
        self.assertIsNone(status["provider"])

    def test_buttons_and_active_location(self):
        status = self.status(FakeVpn(connected=True, country="United States"))
        self.assertEqual([x["label"] for x in status["locations"]], ["Brazil", "US", "Home"])
        self.assertEqual(status["active"], "us")

    def test_country_that_matches_no_button_uses_the_last_choice(self):
        server.state["chosen"] = "home"
        self.assertEqual(self.status(FakeVpn(connected=True, country="Sweden"))["active"], "home")

    def test_disconnected(self):
        status = self.status(FakeVpn())
        self.assertEqual((status["connected"], status["active"]), (False, "off"))

    def test_app_missing(self):
        broken = FakeVpn()
        broken.status = mock.Mock(side_effect=FileNotFoundError(2, "No such file"))
        status = self.status(broken)
        self.assertFalse(status["connected"])
        self.assertEqual(status["error"], "fakevpn is not installed")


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

    def vpn(self, provider):
        locations = server.vpn.parse_locations("Brazil=Brazil; US=United_States")
        patcher = mock.patch.object(server.vpn, "configured", return_value=(provider, locations))
        patcher.start()
        self.addCleanup(patcher.stop)

    def wait_idle(self):
        with server.lock:  # the connect thread holds it until done
            pass

    def test_vpn_connect_and_disconnect(self):
        fake = FakeVpn()
        self.vpn(fake)
        self.assertEqual(self.request("POST", "/api/vpn/us")[0], 202)
        self.wait_idle()
        self.assertEqual(self.request("POST", "/api/vpn/off")[0], 202)
        self.wait_idle()
        self.assertEqual(fake.calls, [("connect", "United_States"), ("disconnect",)])

    def test_vpn_unknown_button_and_busy(self):
        self.vpn(FakeVpn())
        self.assertEqual(self.request("POST", "/api/vpn/uk")[0], 404)
        self.assertEqual(self.request("POST", "/api/vpn/../x")[0], 404)
        self.assertTrue(server.lock.acquire(blocking=False))
        try:
            self.assertEqual(self.request("POST", "/api/vpn/brazil")[0], 409)
        finally:
            server.lock.release()

    def test_no_vpn_configured(self):
        self.vpn(None)
        self.assertEqual(self.request("POST", "/api/vpn/off")[0], 404)
        self.assertIsNone(json.loads(self.request("GET", "/api/vpn")[2])["provider"])


if __name__ == "__main__":
    unittest.main()
