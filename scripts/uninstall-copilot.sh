#!/usr/bin/env bash
set -euo pipefail

CURSOR_BIN="${CURSOR_BIN:-cursor}"

if ! command -v "$CURSOR_BIN" >/dev/null 2>&1; then
  echo "error: cursor CLI not on PATH" >&2
  exit 1
fi

"$CURSOR_BIN" --uninstall-extension GitHub.copilot-chat || true
"$CURSOR_BIN" --uninstall-extension GitHub.copilot || true

echo "Removed Copilot and Copilot Chat from Cursor. Restart Cursor to finalize."
