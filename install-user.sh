#!/bin/bash
# For Pis updating from mediapi 1.0, whose updater runs ./install-user.sh after pulling the new
# version. The installer now lives in scripts/. Remove once 1.0 is no longer around.
exec "$(dirname "$0")/scripts/install-user.sh" "$@"
