#!/usr/bin/env python3
"""Remaps projector remote keys (HDMI-CEC) to keys the browser understands.

CEC 'select' (OK)  -> Enter
CEC 'exit' (Back)  -> XF86Back (Chromium goes back one page)
Usage: cec-keymap.py [--show]
"""
import fcntl
import glob
from pathlib import Path
import struct
import sys

EVIOCGKEYCODE = 0x80084504  # _IOR('E', 0x04, unsigned int[2])
EVIOCSKEYCODE = 0x40084504  # _IOW('E', 0x04, unsigned int[2])

KEY_ENTER, KEY_BACK = 28, 158
# CEC scancode (UI command) -> new key
REMAP = {0x00: KEY_ENTER, 0x0D: KEY_BACK}
NAMES = {0x00: "select/OK", 0x01: "up", 0x02: "down", 0x03: "left", 0x04: "right", 0x0D: "exit/back"}


def find_device():
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        if Path(path).read_text().strip() == "vc4-hdmi-0":
            return "/dev/input/" + path.split("/")[4]
    sys.exit("CEC device vc4-hdmi-0 not found")


def get(fd, sc):
    buf = bytearray(struct.pack("II", sc, 0))
    fcntl.ioctl(fd, EVIOCGKEYCODE, buf)
    return struct.unpack("II", buf)[1]


dev = find_device()
with open(dev, "rb+", buffering=0) as f:
    if "--show" not in sys.argv:
        for sc, key in REMAP.items():
            fcntl.ioctl(f, EVIOCSKEYCODE, struct.pack("II", sc, key))
    for sc, name in NAMES.items():
        print(f"{dev} {name:12} scancode=0x{sc:02x} -> keycode {get(f, sc)}")
