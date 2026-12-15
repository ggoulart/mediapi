#!/bin/sh
# Chromium with the mediapi single-tab extension (going home closes the other tabs).
exec chromium --load-extension="$HOME/.local/share/mediapi/extension" --password-store=basic "$@"
