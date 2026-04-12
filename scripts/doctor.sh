#!/usr/bin/env bash
set -euo pipefail

# Local health check for the Copilot sideload in Cursor. Prints a status line
# per check. Exits non-zero if anything is wrong so you can wire it into a
# launchd job, git hook, or shell alias.

CURSOR_BIN="${CURSOR_BIN:-cursor}"
PRODUCT_JSON="/Applications/Cursor.app/Contents/Resources/app/product.json"
EXT_DIR="$HOME/.cursor/extensions"

failures=0
pass() { echo "  ok    $1"; }
fail() { echo "  FAIL  $1"; failures=$((failures+1)); }
info() { echo "  info  $1"; }

echo "Cursor + Copilot health check"
echo

echo "[1] cursor CLI"
if command -v "$CURSOR_BIN" >/dev/null 2>&1; then
  pass "$("$CURSOR_BIN" --version 2>/dev/null | head -1)"
else
  fail "cursor CLI not on PATH"
fi

echo "[2] bundled VS Code base"
if [[ -f "$PRODUCT_JSON" ]]; then
  CURSOR_VSCODE_VERSION="$(python3 -c "import json; print(json.load(open('$PRODUCT_JSON')).get('vscodeVersion',''))")"
  pass "VS Code $CURSOR_VSCODE_VERSION"
else
  fail "$PRODUCT_JSON not found"
  CURSOR_VSCODE_VERSION=""
fi

echo "[3] extensions installed"
installed="$("$CURSOR_BIN" --list-extensions 2>/dev/null || true)"
for ext in github.copilot github.copilot-chat; do
  if grep -qix "$ext" <<< "$installed"; then
    pass "$ext"
  else
    fail "$ext not installed, run scripts/install-copilot.sh"
  fi
done

echo "[4] extension directories"
copilot_dir="$(find "$EXT_DIR" -maxdepth 1 -type d -name 'github.copilot-[0-9]*' 2>/dev/null | head -1)"
chat_dir="$(find "$EXT_DIR" -maxdepth 1 -type d -name 'github.copilot-chat-*' 2>/dev/null | head -1)"
if [[ -n "$copilot_dir" ]]; then pass "$(basename "$copilot_dir")"; else fail "no dir for github.copilot"; fi
if [[ -n "$chat_dir" ]]; then pass "$(basename "$chat_dir")"; else fail "no dir for github.copilot-chat"; fi

echo "[5] engine compat on patched package.json"
for d in "$EXT_DIR"/github.copilot-*; do
  [[ -d "$d" ]] || continue
  pkg="$d/package.json"
  [[ -f "$pkg" ]] || continue
  engine="$(python3 -c "import json; print(json.load(open('$pkg')).get('engines',{}).get('vscode',''))")"
  name="$(basename "$d")"
  if [[ -z "$engine" ]]; then
    fail "$name has no engines.vscode"
  else
    info "$name engines.vscode = $engine"
  fi
done

echo "[6] proposed API allowlist (Copilot Chat)"
if [[ -f "$PRODUCT_JSON" ]]; then
  for d in "$EXT_DIR"/github.copilot-chat-*; do
    [[ -d "$d" ]] || continue
    status="$(python3 - "$d/package.json" "$PRODUCT_JSON" <<'PY'
import json, sys
pkg_path, product_path = sys.argv[1], sys.argv[2]
pkg = json.load(open(pkg_path))
product = json.load(open(product_path))
raw = product.get("extensionEnabledApiProposals", {})
ci = {k.lower(): set(v) for k, v in raw.items()}
allowed = ci.get("github.copilot-chat", set())
declared = set(pkg.get("enabledApiProposals", []))
missing = declared - allowed
unused = allowed - declared
lost = [p for p in allowed if p not in declared and p in {"chatStatusItem"}]
print(f"declared={len(declared)} allowed_by_cursor={len(allowed)} declared_not_allowed={len(missing)}")
if "chatStatusItem" in declared:
    print("chatStatusItem: present (status bar icon enabled)")
else:
    print("chatStatusItem: MISSING (no status bar icon)")
PY
    )"
    info "$status"
  done
else
  fail "cannot verify allowlist, $PRODUCT_JSON missing"
fi

echo "[7] upstream version drift"
if command -v python3 >/dev/null 2>&1; then
  probe_json="$(python3 "$(dirname "$0")/monitor-versions.py" 2>/dev/null || echo '{}')"
  upstream_chat="$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(d.get('copilot_chat',''))" "$probe_json")"
  upstream_copilot="$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(d.get('copilot',''))" "$probe_json")"
  upstream_cursor="$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(d.get('cursor',{}).get('darwin-arm64','?'))" "$probe_json")"
  info "upstream Copilot=$upstream_copilot  Copilot-Chat=$upstream_chat  Cursor(darwin-arm64)=$upstream_cursor"

  info "local Copilot dir=$(basename "${copilot_dir:-none}")  Copilot-Chat dir=$(basename "${chat_dir:-none}")"

  if [[ -n "$upstream_chat" && "$(basename "${chat_dir:-}")" != *"$upstream_chat"* ]]; then
    info "Copilot Chat upstream differs, run scripts/update-copilot.sh"
  fi
fi

echo
if [[ $failures -gt 0 ]]; then
  echo "$failures check(s) failed"
  exit 1
fi
echo "all good"
