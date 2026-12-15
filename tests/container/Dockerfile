# A stand-in for Raspberry Pi OS Trixie (64-bit) with systemd, to test install.sh and
# uninstall.sh for real: apt, sudo, system files, user services. Used by tests/test-container.sh.
# No screen, HDMI-CEC remote or boot: those need a real Pi.
FROM debian:trixie
ENV DEBIAN_FRONTEND=noninteractive
ARG KEYRING=raspberrypi-archive-keyring_2025.1+rpt1_all.deb
ARG KEYRING_SHA256=2e727149d7acb8cc7f604e66d0049161039c8aa1eaf1175e54f9e69d963d60e4
RUN apt-get update && apt-get install -y --no-install-recommends \
      systemd systemd-sysv dbus dbus-user-session sudo git curl ca-certificates python3 \
      iw network-manager initramfs-tools labwc \
 # the Raspberry Pi OS repository (Chromium with Widevine, wob...), as on a real Pi
 && curl -fsSLo /tmp/keyring.deb "https://archive.raspberrypi.com/debian/pool/main/r/raspberrypi-archive-keyring/$KEYRING" \
 && echo "$KEYRING_SHA256  /tmp/keyring.deb" | sha256sum -c - \
 && dpkg -i /tmp/keyring.deb && rm /tmp/keyring.deb \
 && echo "deb [signed-by=/usr/share/keyrings/raspberrypi-archive-keyring.pgp] http://archive.raspberrypi.com/debian/ trixie main" \
      > /etc/apt/sources.list.d/raspi.list \
 # the desktop's user, with sudo, and a boot command line for the EDID step
 && useradd -m -s /bin/bash -G sudo pi && echo "pi ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/pi \
 && mkdir -p /boot/firmware && echo "console=tty1 root=PARTUUID=00000000-02 rootwait quiet" > /boot/firmware/cmdline.txt \
 && rm -rf /var/lib/apt/lists/*
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
