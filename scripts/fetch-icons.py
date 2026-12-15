#!/usr/bin/env python3
"""Downloads each service's icon for the home screen: its logo from "icon_url" in
services.json, else the app icon its website publishes. "icon_url": false means no icon
(the tile shows the name). A service's "font_url" (a free font for its name, shown when
there is no icon) is downloaded too: a font file, or a Google Fonts CSS link.

Run at install. Tiles without an icon show the service's name in its colours instead, so
a failure here is harmless. No third-party logos are shipped in the repository.

  fetch-icons.py            only services without an icon yet
  fetch-icons.py --refresh  download them all again

Icons go to ~/.cache/mediapi/icons/<id>.<ext>, fonts to ~/.cache/mediapi/fonts/<id>.<ext>.
Icons of your own in ~/.config/mediapi/icons/<id>.<ext> always win and are never
downloaded over.
"""
import http.client
import ipaddress
import json
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

HOME = Path.home()
SERVICES = [HOME / ".config/mediapi/services.json", HOME / ".local/share/mediapi/home/services.json",
            Path(__file__).resolve().parent.parent / "home/services.json"]
USER_ICONS = HOME / ".config/mediapi/icons"
CACHE = HOME / ".cache/mediapi/icons"
FONTS = HOME / ".cache/mediapi/fonts"
FONT_MAGIC = {b"wOF2": "woff2", b"wOFF": "woff", b"\x00\x01\x00\x00": "ttf", b"OTTO": "otf"}
WIKI_UA = "mediapi-icon-fetch/1.0 (home screen icons; Python urllib)"
UA = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140 Safari/537.36"
TYPES = {"image/png": "png", "image/svg+xml": "svg", "image/webp": "webp", "image/jpeg": "jpg"}
MIN_SIZE = 96      # px: smaller icons (favicons) look blurry on a tile
MAX_BYTES = 2_000_000


def check_url(url):
    """Only http(s): a site's page can't point us at a local file (file:, ftp:, data:)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"not an http(s) address: {url[:80]}")


class PublicOnly(http.client.HTTPConnection):
    """Checks the address actually connected to, before anything is sent (TLS included):
    only public internet hosts, never this machine or a device on the home network."""
    def connect(self):
        super().connect()
        ip = ipaddress.ip_address(self.sock.getpeername()[0].split("%")[0])
        if not ip.is_global:
            self.sock.close()
            raise ValueError(f"not a public address: {self.host}")


class PublicHTTP(PublicOnly):
    pass


class PublicHTTPS(http.client.HTTPSConnection, PublicOnly):  # PublicOnly.connect runs before TLS
    pass


class HTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(PublicHTTP, req)


class HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(PublicHTTPS, req, context=self._context)


class CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)  # each hop connects through the handlers above, checked again
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# http(s) only, no proxies: no file:, ftp: or data: handlers (any other scheme is an error)
OPENER = urllib.request.OpenerDirector()
for handler in (HTTPHandler, HTTPSHandler, CheckedRedirect, urllib.request.UnknownHandler,
                urllib.request.HTTPErrorProcessor, urllib.request.HTTPDefaultErrorHandler):
    OPENER.add_handler(handler())


def get(url, limit=MAX_BYTES):
    check_url(url)
    # Wikimedia asks automated clients to identify themselves; sites get a browser UA
    wiki = "wikimedia.org" in urllib.parse.urlparse(url).netloc
    req = urllib.request.Request(url, headers={"User-Agent": WIKI_UA if wiki else UA, "Accept": "*/*"})
    for wait in (2, 6, 15, None):  # "too many requests"/server errors: wait and retry
        try:
            if wiki:
                time.sleep(1)  # gentle on Commons
            with OPENER.open(req, timeout=15) as r:
                return r.geturl(), r.headers.get_content_type(), r.read(limit + 1)
        except urllib.error.HTTPError as e:
            if wait is None or e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(wait)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.icons, self.manifest = [], None

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        a = dict(attrs)
        rel = (a.get("rel") or "").lower().split()
        href = a.get("href")
        if not href:
            return
        if "manifest" in rel:
            self.manifest = href
        elif "mask-icon" not in rel and ("icon" in rel or "apple-touch-icon" in rel):
            self.icons.append((href, a.get("sizes") or "", "apple-touch-icon" in rel, a.get("type") or ""))


def size_of(sizes):
    m = re.findall(r"(\d+)x\d+", sizes or "")
    return max(map(int, m)) if m else 0


def png_size(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])[0]
    return None


def candidates(page_url):
    """Icon URLs the site publishes, best first."""
    final, ctype, html = get(page_url)
    p = Links()
    p.feed(html.decode("utf-8", "replace"))
    found = []  # (score, url)
    for href, sizes, touch, typ in p.icons:
        url = urllib.parse.urljoin(final, href)
        if "svg" in typ or url.split("?")[0].endswith(".svg"):
            found.append((1000, url))
        else:
            found.append((size_of(sizes) or (180 if touch else 0), url))
    if p.manifest:
        try:
            murl = urllib.parse.urljoin(final, p.manifest)
            _, _, body = get(murl)
            for icon in json.loads(body).get("icons", []):
                if "monochrome" in (icon.get("purpose") or ""):
                    continue
                found.append((size_of(icon.get("sizes")), urllib.parse.urljoin(murl, icon["src"])))
        except Exception:
            pass
    origin = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(final))
    found.append((180, origin + "/apple-touch-icon.png"))
    found.sort(key=lambda c: -c[0])
    seen = set()
    return [u for _, u in found if not (u in seen or seen.add(u))]


def fetch(service):
    urls = [service["icon_url"]] if service.get("icon_url") else []
    try:
        urls += candidates(service["url"])
    except Exception:
        if not urls:
            raise
    for url in urls:
        try:
            _, ctype, data = get(url)
        except Exception:
            continue
        ext = TYPES.get(ctype)
        if not ext or len(data) > MAX_BYTES:
            continue
        if ext == "svg" and b"<svg" not in data[:4096]:
            continue
        w = png_size(data)
        if ext == "png" and (w is None or w < MIN_SIZE):
            continue
        if ext == "jpg" and len(data) < 2000:  # placeholder/tracking pixel
            continue
        return ext, data
    return None


def fetch_font(service):
    """The font file: font_url itself, or the latin file of a Google Fonts CSS link."""
    url = service["font_url"]
    _, ctype, data = get(url)
    if ctype == "text/css":
        css = data.decode("utf-8", "replace")
        blocks = re.findall(r"/\*\s*([\w-]+)\s*\*/\s*@font-face\s*\{([^}]*)\}", css)
        body = next((b for name, b in blocks if name == "latin"), None) or css
        found = re.findall(r"url\(([^)]+)\)", body)
        if not found:
            return None
        _, _, data = get(urllib.parse.urljoin(url, found[-1].strip("'\"")))
    ext = FONT_MAGIC.get(data[:4])
    if not ext or len(data) > MAX_BYTES:
        return None
    return ext, data


def fonts(services, refresh):
    FONTS.mkdir(parents=True, exist_ok=True)
    for s in services:
        if not s.get("font_url"):
            continue
        sid = s["id"]
        old = list(FONTS.glob(sid + ".*"))
        if old and not refresh:
            continue
        try:
            got = fetch_font(s)
        except Exception as e:
            print(f"{sid}: font unreachable ({e.__class__.__name__}): default font")
            continue
        if not got:
            print(f"{sid}: no usable font: default font")
            continue
        for f in old:
            f.unlink()
        (FONTS / f"{sid}.{got[0]}").write_bytes(got[1])
        print(f"{sid}: font {got[0]}, {len(got[1]) // 1024} KB")


def main():
    refresh = "--refresh" in sys.argv
    services = json.loads(next(p for p in SERVICES if p.exists()).read_text())
    CACHE.mkdir(parents=True, exist_ok=True)
    for s in services:
        sid = s["id"]
        if any(USER_ICONS.glob(sid + ".*")):
            print(f"{sid}: your own icon")
            continue
        old = list(CACHE.glob(sid + ".*"))
        if s.get("icon_url") is False:
            for f in old:
                f.unlink()
            print(f"{sid}: no icon (shows its name)")
            continue
        if old and not refresh:
            print(f"{sid}: already downloaded")
            continue
        try:
            got = fetch(s)
        except Exception as e:
            got = None
            print(f"{sid}: site unreachable ({e.__class__.__name__}): the tile shows its name")
            continue
        if not got:
            print(f"{sid}: no usable icon: the tile shows its name")
            continue
        for f in old:
            f.unlink()
        ext, data = got
        (CACHE / f"{sid}.{ext}").write_bytes(data)
        print(f"{sid}: {ext}, {len(data) // 1024} KB")
    fonts(services, refresh)


if __name__ == "__main__":
    main()
