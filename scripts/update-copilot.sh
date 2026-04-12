#!/usr/bin/env bash
set -euo pipefail
# Idempotent re-run of the installer. Cursor will not auto-update sideloaded
# extensions, so run this whenever you want the latest Copilot / Copilot Chat.
exec "$(dirname "$0")/install-copilot.sh" "$@"
