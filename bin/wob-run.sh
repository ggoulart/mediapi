#!/bin/sh
F="$XDG_RUNTIME_DIR/wob.sock"
rm -f "$F"; mkfifo "$F"
# System wob (apt), or extracted into ~/.local/opt when installed without sudo
W=$(command -v wob || echo "$HOME/.local/opt/wob/usr/bin/wob")
exec tail -f "$F" | exec "$W" -c "$HOME/.config/wob/wob.ini"
