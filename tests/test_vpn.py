"""VPN providers: settings, button list, which app is used, and each app's status text."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import load

vpn = load("vpn", "launcher/vpn.py")


class Settings(unittest.TestCase):
    def test_reads_the_shell_style_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / "mediapi.conf"
            conf.write_text('# comment\nKEYBOARD_LAYOUT=de\nVPN=mullvad  # mine\n'
                            'VPN_LOCATIONS="Brazil=br; US=us"  # two\nUPDATES=\'main\'\n')
            self.assertEqual(vpn.read_settings(conf), {
                "KEYBOARD_LAYOUT": "de", "VPN": "mullvad", "VPN_LOCATIONS": "Brazil=br; US=us",
                "UPDATES": "main"})

    def test_missing_file(self):
        self.assertEqual(vpn.read_settings(Path("/nonexistent/mediapi.conf")), {})

    def test_locations(self):
        self.assertEqual(vpn.parse_locations(" Brazil = Brazil ;US=United_States; bad; Off=x; US=dup;"), [
            {"id": "brazil", "label": "Brazil", "location": "Brazil"},
            {"id": "us", "label": "US", "location": "United_States"}])


class Choice(unittest.TestCase):
    def installed(self, *apps):
        return mock.patch.object(vpn.shutil, "which", lambda cmd: cmd in apps and "/usr/bin/" + cmd)

    def test_auto_picks_the_installed_app(self):
        with self.installed("mullvad"):
            provider, locations = vpn.configured({})
        self.assertIsInstance(provider, vpn.Mullvad)
        self.assertEqual([x["location"] for x in locations], ["br", "us", "gb"])

    def test_auto_prefers_nordvpn_and_none_without_apps(self):
        with self.installed("nordvpn", "mullvad"):
            self.assertIsInstance(vpn.configured({})[0], vpn.NordVPN)
        with self.installed():
            self.assertEqual(vpn.configured({}), (None, []))

    def test_explicit_choice_and_locations(self):
        provider, locations = vpn.configured({"VPN": "nordvpn", "VPN_LOCATIONS": "Japan=Japan"})
        self.assertIsInstance(provider, vpn.NordVPN)
        self.assertEqual([x["id"] for x in locations], ["japan"])
        self.assertEqual(vpn.configured({"VPN": "none"}), (None, []))
        self.assertEqual(vpn.configured({"VPN": "unknown"}), (None, []))

    def test_matching(self):
        locations = vpn.parse_locations("Brazil=Brazil; US=United_States; UK=gb")
        self.assertEqual(vpn.matching(locations, "United States"), "us")
        self.assertEqual(vpn.matching(locations, "brazil"), "brazil")
        self.assertIsNone(vpn.matching(locations, "United Kingdom"))


class Apps(unittest.TestCase):
    def status(self, provider, out):
        with mock.patch.object(vpn, "run", return_value=(0, out)):
            return provider.status()

    def test_nordvpn(self):
        out = "\n-\n  \nStatus: Connected\nServer: Brazil #12\nCountry: Brazil\nCity: Sao Paulo\n"
        self.assertEqual(self.status(vpn.NordVPN(), out), (True, "Brazil"))
        self.assertEqual(self.status(vpn.NordVPN(), "Status: Disconnected\n"), (False, None))

    def test_mullvad_both_formats(self):
        old = "Connected to se-got-wg-001 in Gothenburg, Sweden\n"
        new = "Connected\n    Relay: br-sao-wg-001\n    Visible location: Brazil, Sao Paulo. IPv4: 1.2.3.4\n"
        self.assertEqual(self.status(vpn.Mullvad(), old), (True, "Sweden"))
        self.assertEqual(self.status(vpn.Mullvad(), new), (True, "Brazil"))
        self.assertEqual(self.status(vpn.Mullvad(), "Disconnected\n"), (False, None))

    def test_commands(self):
        with mock.patch.object(vpn, "run", return_value=(0, "")) as run:
            vpn.NordVPN().connect("United_States")
            vpn.Mullvad().connect("us")
        self.assertEqual([c.args for c in run.call_args_list], [
            ("nordvpn", "connect", "United_States"),
            ("mullvad", "relay", "set", "location", "us"), ("mullvad", "connect", "--wait")])

    def test_mullvad_stops_if_the_location_is_refused(self):
        with mock.patch.object(vpn, "run", return_value=(1, "no such location")) as run:
            self.assertEqual(vpn.Mullvad().connect("xx")[0], 1)
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
