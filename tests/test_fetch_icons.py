"""Icon and font downloads: only public http(s), the best icon first, invalid files skipped."""
import json
import struct
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from helpers import load

fi = load("fetch_icons", "scripts/fetch-icons.py")


def png(width):
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", width, width) + b"\x00" * 64


class OnlyPublicHttp(unittest.TestCase):
    def test_other_schemes_are_refused(self):
        for url in ("file:///etc/passwd", "ftp://example.com/x.png", "data:image/png;base64,AA", "http://"):
            with self.assertRaises(ValueError, msg=url):
                fi.get(url)

    def test_no_file_handler_even_if_called_directly(self):
        with self.assertRaises(urllib.error.URLError):
            fi.OPENER.open("file:///etc/passwd")

    def test_redirect_to_a_local_file_is_refused(self):
        with self.assertRaises(ValueError):
            fi.CheckedRedirect().redirect_request(None, None, 302, "Found", {}, "file:///etc/passwd")

    def test_this_machine_is_refused_before_sending_anything(self):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                received.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass

        httpd = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_port
        # also when the host is disguised (percent-encoded): what counts is where it connected
        for url in (f"http://127.0.0.1:{port}/secret", f"http://localhost:{port}/secret",
                    f"http://%31%32%37.0.0.1:{port}/secret"):
            with self.assertRaises(ValueError, msg=url):
                fi.get(url)
        self.assertEqual(received, [])


class Picking(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(fi.size_of("16x16 192x192"), 192)
        self.assertEqual(fi.size_of(""), 0)
        self.assertEqual(fi.png_size(png(512)), 512)
        self.assertIsNone(fi.png_size(b"GIF89a"))

    def test_candidates_best_first(self):
        page = """<html><head>
          <link rel="icon" href="/favicon-32.png" sizes="32x32">
          <link rel="apple-touch-icon" href="/touch.png">
          <link rel="mask-icon" href="/mask.svg">
          <link rel="icon" type="image/svg+xml" href="/logo.svg">
          <link rel="manifest" href="/app.webmanifest">
        </head></html>"""
        manifest = {"icons": [{"src": "/icon-512.png", "sizes": "512x512"},
                              {"src": "/mono.png", "sizes": "1024x1024", "purpose": "monochrome"}]}
        pages = {"https://tv.example/": page, "https://tv.example/app.webmanifest": json.dumps(manifest)}

        def get(url):
            return url, "text/html", pages[url].encode()

        with mock.patch.object(fi, "get", get):
            urls = fi.candidates("https://tv.example/")
        self.assertEqual(urls, ["https://tv.example/logo.svg", "https://tv.example/icon-512.png",
                                "https://tv.example/touch.png", "https://tv.example/apple-touch-icon.png",
                                "https://tv.example/favicon-32.png"])

    def test_fetch_skips_unusable_files(self):
        files = {
            "https://logo.example/a.png": ("image/png", png(64)),         # too small
            "https://logo.example/b.svg": ("image/svg+xml", b"<html>"),   # not an svg
            "https://logo.example/c.png": ("text/html", png(512)),        # wrong type
            "https://logo.example/d.png": ("image/png", png(256)),        # good
        }

        def get(url):
            return url, *files[url]

        with mock.patch.object(fi, "get", get), \
                mock.patch.object(fi, "candidates", return_value=list(files)[1:]):
            got = fi.fetch({"id": "x", "url": "https://tv.example/", "icon_url": "https://logo.example/a.png"})
        self.assertEqual(got, ("png", png(256)))

    def test_google_fonts_css_picks_the_latin_file(self):
        css = ("/* cyrillic */\n@font-face { src: url(https://fonts.example/cyr.woff2) format('woff2'); }\n"
               "/* latin */\n@font-face { src: url(https://fonts.example/latin.woff2) format('woff2'); }\n")
        files = {"https://fonts.example/css": ("text/css", css.encode()),
                 "https://fonts.example/latin.woff2": ("font/woff2", b"wOF2" + b"\x00" * 100)}

        def get(url):
            return url, *files[url]

        with mock.patch.object(fi, "get", get):
            ext, data = fi.fetch_font({"font_url": "https://fonts.example/css"})
        self.assertEqual(ext, "woff2")
        self.assertTrue(data.startswith(b"wOF2"))


class Main(unittest.TestCase):
    def test_own_icons_and_no_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            services = tmp / "services.json"
            services.write_text(json.dumps([
                {"id": "mine", "url": "https://a.example/"},
                {"id": "none", "url": "https://b.example/", "icon_url": False},
                {"id": "new", "url": "https://c.example/"},
            ]))
            user, cache, fonts = tmp / "user", tmp / "cache", tmp / "fonts"
            user.mkdir()
            cache.mkdir()
            (user / "mine.svg").write_text("<svg/>")
            (cache / "none.png").write_bytes(png(256))  # left over: removed
            with mock.patch.multiple(fi, SERVICES=[services], USER_ICONS=user, CACHE=cache, FONTS=fonts), \
                    mock.patch.object(fi, "fetch", return_value=("png", png(256))) as fetch, \
                    mock.patch("sys.stdout"):
                fi.main()
            self.assertEqual([c.args[0]["id"] for c in fetch.call_args_list], ["new"])
            self.assertEqual(sorted(f.name for f in cache.iterdir()), ["new.png"])


if __name__ == "__main__":
    unittest.main()
