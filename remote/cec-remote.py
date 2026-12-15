#!/usr/bin/env python3
"""Projector remote (HDMI-CEC) -> home screen or mouse.

On the home screen: arrows move between tiles, OK opens.
Elsewhere:          arrows move the cursor (accelerates while held), OK clicks;
                    at the screen edge, keeping it held scrolls the page.
OK:                 hold 2 s = reload the page (F5).
Back:               home screen.
"""
import fcntl
import glob
import json
import os
import shutil
import struct
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

# System wlrctl (apt), or extracted into ~/.local/opt when installed without sudo
WLRCTL = shutil.which("wlrctl") or os.path.expanduser("~/.local/opt/wlrctl/usr/bin/wlrctl")
EVIOCGRAB = 0x40044590
EVENT = struct.Struct("llHHi")  # timeval (2 longs), type, code, value
EV_KEY = 1
UP, DOWN, LEFT, RIGHT = 103, 108, 105, 106
OK_KEYS = {28, 352}      # Enter (remapped) or original KEY_OK
BACK_KEYS = {158, 174}   # KEY_BACK (remapped) or original KEY_EXIT
DIRS = {UP: (0, -1), DOWN: (0, 1), LEFT: (-1, 0), RIGHT: (1, 0)}
WTYPE_ARROW = {UP: "Up", DOWN: "Down", LEFT: "Left", RIGHT: "Right"}

held = {}  # key -> time it was pressed
lock = threading.Lock()
SCREEN_W, SCREEN_H = 1920, 1080
step_lock = threading.Lock()
pos = None  # estimated cursor position; None = unknown (startup or touchpad used)


def log(msg):
    print(msg, flush=True)  # goes to the journal (journalctl --user -u mediapi-remote)


def run(*cmd):
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def at_home():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/api/here", timeout=0.5) as r:
            return json.load(r).get("home", False)
    except Exception:
        return False


def center_cursor():
    """Moves the cursor to the corner (known position), then to the center."""
    global pos
    run(WLRCTL, "pointer", "move", "-5000", "-5000")
    run(WLRCTL, "pointer", "move", str(SCREEN_W // 2), str(SCREEN_H // 2))
    pos = [SCREEN_W // 2, SCREEN_H // 2]


def step(dx, dy):
    with step_lock:
        _step(dx, dy)


def _step(dx, dy):
    """Moves the cursor; whatever goes past the edge becomes page scrolling.

    The full movement is always sent: the compositor clamps it at the edge.
    That way, if the estimated position is off (cursor moved by another program),
    pushing into a corner resyncs the two on its own.
    """
    global pos
    if pos is None:
        center_cursor()
    nx = min(max(pos[0] + dx, 0), SCREEN_W - 1)
    ny = min(max(pos[1] + dy, 0), SCREEN_H - 1)
    sx, sy = (pos[0] + dx) - nx, (pos[1] + dy) - ny  # overflow past the edge
    pos = [nx, ny]
    if dx or dy:
        run(WLRCTL, "pointer", "move", str(int(dx)), str(int(dy)))
    if sx or sy:
        edge_scroll(sx, sy)


# Page scrolling at the edge has its own speed: it starts slow when the cursor reaches
# the edge and ramps up gently. (Tying it to the cursor speed made it start at full
# speed, since the cursor is already fast by the time it reaches the edge.)
SCROLL_START = 12   # wheel units per second when it starts (~1 unit = 10 px in Chromium)
SCROLL_RAMP = 10    # added per second while held
SCROLL_MAX = 40     # ceiling
edge = {"since": 0.0, "last": 0.0, "acc": [0.0, 0.0]}


def edge_scroll(sx, sy):
    now = time.monotonic()
    first = now - edge["last"] > 0.15  # a new push into the edge
    if first:
        edge["since"], edge["acc"] = now, [0.0, 0.0]
    dt = min(now - edge["last"], 1 / 30) if not first else 0
    edge["last"] = now
    rate = min(SCROLL_START + (now - edge["since"]) * SCROLL_RAMP, SCROLL_MAX)
    out = []
    for i, v in enumerate((sy, sx)):
        sign = (v > 0) - (v < 0)
        edge["acc"][i] = edge["acc"][i] + sign * rate * dt if sign else 0.0
        whole = int(edge["acc"][i])
        edge["acc"][i] -= whole
        if first and sign:
            whole = sign  # a single tap at the edge still scrolls a little
        out.append(whole)
    if out[0] or out[1]:
        run(WLRCTL, "pointer", "scroll", str(out[0]), str(out[1]))


def mover():
    """While an arrow is held (outside the home screen), moves the cursor with acceleration."""
    while True:
        time.sleep(1 / 30)
        with lock:
            items = list(held.items())
        if not items:
            continue
        now = time.monotonic()
        dx = dy = 0
        for key, t0 in items:
            # 6 px per step at first, reaching 40 px after ~1 s held
            speed = min(6 + (now - t0) * 34, 40)
            ddx, ddy = DIRS[key]
            dx += ddx * speed
            dy += ddy * speed
            if now - t0 > 8:  # safety net: missed key release
                with lock:
                    held.pop(key, None)
        step(dx, dy)


def watch_touchpad():
    """If the touchpad/mouse is used, the estimated position is no longer valid."""
    global pos
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        if "mouse" in Path(path).read_text().lower():
            dev = "/dev/input/" + path.split("/")[4]
            def reader(d=dev):
                global pos
                try:
                    with open(d, "rb", buffering=0) as f:
                        while True:
                            data = f.read(EVENT.size)
                            if not data:
                                return
                            if EVENT.unpack(data)[2] == 2:  # EV_REL
                                pos = None
                except OSError:
                    return
            threading.Thread(target=reader, daemon=True).start()


OK_HOLD = 2.0  # seconds holding OK to reload the page


def later(delay, fn):
    """Runs fn after delay unless cancelled: returns the cancel function."""
    ev = threading.Event()
    def wait():
        if not ev.wait(delay):
            fn()
    threading.Thread(target=wait, daemon=True).start()
    return ev.set


def go_home():
    run("wtype", "-M", "alt", "-k", "Home", "-m", "alt")  # Alt+Home = Chromium home page


class Ok:
    """tap = click (or open the tile on the home screen), hold = reload the page (F5).
    The click happens on release, so a hold doesn't click first."""
    def __init__(self):
        self.cancel_hold = None
        self.fired = False

    def pressed(self):
        self.fired = False
        def hold():
            self.fired = True
            log("OK held: reload (F5)")
            run("wtype", "-k", "F5")
        self.cancel_hold = later(OK_HOLD, hold)

    def released(self):
        if self.cancel_hold:
            self.cancel_hold()
            self.cancel_hold = None
        if self.fired:
            return
        if at_home():
            run("wtype", "-k", "Return")
        else:
            run(WLRCTL, "pointer", "click", "left")


ok = Ok()


def find_device():
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        if Path(path).read_text().strip() == "vc4-hdmi-0":
            return "/dev/input/" + path.split("/")[4]
    raise SystemExit("CEC device vc4-hdmi-0 not found")


def main():
    dev = find_device()
    f = open(dev, "rb", buffering=0)  # noqa: SIM115  (open for the program's whole life)
    fcntl.ioctl(f, EVIOCGRAB, 1)  # only this program receives the remote's keys
    log(f"listening to the projector remote on {dev}")
    threading.Thread(target=mover, daemon=True).start()
    watch_touchpad()
    home = False
    while True:
        data = f.read(EVENT.size)
        if not data:
            break
        _, _, etype, code, value = EVENT.unpack(data)
        if etype != EV_KEY:
            continue
        if value == 0:  # released
            with lock:
                held.pop(code, None)
            if code in OK_KEYS:
                ok.released()
            continue
        if value != 1:  # auto-repeat: ignored (continuous movement handles it)
            continue
        if code in DIRS:
            home = at_home()
            if home:
                run("wtype", "-k", WTYPE_ARROW[code])
            else:
                with lock:
                    held[code] = time.monotonic()
                step(*(v * 6 for v in DIRS[code]))
        elif code in OK_KEYS:
            ok.pressed()    # click on release, or F5 after OK_HOLD
        elif code in BACK_KEYS:
            log("Back: home screen")
            go_home()


if __name__ == "__main__":
    main()
