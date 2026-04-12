#!/usr/bin/env bash
set -euo pipefail

# Sideload GitHub Copilot and Copilot Chat into Cursor.
# Pulls the latest VSIX from GitHub's gallery CDN, installs via the Cursor CLI,
# and patches engines.vscode on engine-mismatch failure.

CURSOR_BIN="${CURSOR_BIN:-cursor}"

if ! command -v "$CURSOR_BIN" >/dev/null 2>&1; then
  echo "error: cursor CLI not on PATH. Open Cursor, Command Palette, run 'Shell Command: Install cursor command'." >&2
  exit 1
fi

CURSOR_VSCODE_VERSION=""
PRODUCT_JSON="/Applications/Cursor.app/Contents/Resources/app/product.json"
if [[ -f "$PRODUCT_JSON" ]]; then
  CURSOR_VSCODE_VERSION="$(python3 -c "import json; print(json.load(open('$PRODUCT_JSON')).get('vscodeVersion',''))")"
fi
if [[ -z "$CURSOR_VSCODE_VERSION" ]]; then
  echo "warning: could not detect Cursor's bundled VS Code version, engine-patch fallback will use 1.105.0" >&2
  CURSOR_VSCODE_VERSION="1.105.0"
fi
echo "Cursor bundles VS Code $CURSOR_VSCODE_VERSION"

WORKDIR="$(mktemp -d -t cursor-copilot.XXXXXX)"
trap 'rm -rf "$WORKDIR"' EXIT

download_vsix() {
  local publisher="$1"
  local ext="$2"
  local out="$3"
  local url="https://${publisher}.gallery.vsassets.io/_apis/public/gallery/publisher/${publisher}/extension/${ext}/latest/assetbyname/Microsoft.VisualStudio.Services.VSIXPackage"
  echo "Downloading ${publisher}.${ext}"
  curl -fsSL --retry 3 --retry-delay 2 -o "$out" "$url"
}

patch_engine() {
  local vsix="$1"
  local patched="$2"
  local target_version="$3"
  python3 - "$vsix" "$patched" "$target_version" <<'PY'
import json, re, sys, zipfile

src, dst, target = sys.argv[1], sys.argv[2], sys.argv[3]
# Signature-related files invalidate the signature the moment we touch the
# archive, so we drop them. Cursor does not enforce VSIX signatures.
STRIP_PREFIXES = (".signature.p7s", ".signature.manifest", ".signature.sig")

with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        name = item.filename
        if any(name == p or name.endswith("/" + p) for p in STRIP_PREFIXES):
            continue
        data = zin.read(name)
        if name == "extension/package.json":
            obj = json.loads(data)
            obj.setdefault("engines", {})["vscode"] = f"^{target}"
            # Proposed APIs on Copilot Chat reference VS Code 1.115+ internals
            # that Cursor's older base does not know about, so the extension
            # scanner rejects the whole extension. Dropping the declaration
            # disables the proposed-API surface but lets the rest load.
            obj.pop("enabledApiProposals", None)
            data = json.dumps(obj, indent=2).encode("utf-8")
        elif name == "extension.vsixmanifest":
            text = data.decode("utf-8")
            text = re.sub(
                r'(<Installation\s+Target\s+Id="Microsoft\.VisualStudio\.Code"\s+Version=")[^"]*(")',
                rf'\g<1>[{target},)\g<2>',
                text,
            )
            text = re.sub(
                r'(<Property\s+Id="Microsoft\.VisualStudio\.Code\.Engine"\s+Value=")[^"]*(")',
                rf'\g<1>^{target}\g<2>',
                text,
            )
            data = text.encode("utf-8")
        zout.writestr(item, data)
PY
}

cleanup_stale_extension() {
  local ext_id="$1"
  local ext_dir="$HOME/.cursor/extensions"
  [[ -d "$ext_dir" ]] || return 0
  find "$ext_dir" -maxdepth 1 -type d -name "${ext_id}-*" -print0 2>/dev/null | \
    while IFS= read -r -d '' d; do
      echo "Removing stale extension dir: $(basename "$d")"
      rm -rf "$d"
    done
  local registry="$ext_dir/extensions.json"
  if [[ -f "$registry" ]]; then
    python3 - "$registry" "$ext_id" <<'PY'
import json, sys
path, ext_id = sys.argv[1], sys.argv[2].lower()
with open(path) as f:
    data = json.load(f)
kept = [e for e in data if (e.get("identifier") or {}).get("id", "").lower() != ext_id]
if len(kept) != len(data):
    with open(path, "w") as f:
        json.dump(kept, f)
    print(f"Removed {ext_id} from extensions.json")
PY
  fi
}

install_with_retry() {
  local vsix="$1"
  local ext_id="$2"
  "$CURSOR_BIN" --install-extension "$vsix" 2>&1 | tee "$WORKDIR/last-install.log" || true
  if ! grep -qiE "not compatible|ScanningExtension" "$WORKDIR/last-install.log"; then
    return 0
  fi
  echo "Engine mismatch, patching VSIX to ^${CURSOR_VSCODE_VERSION} and retrying"
  cleanup_stale_extension "$ext_id"
  local patched="${vsix%.vsix}.patched.vsix"
  patch_engine "$vsix" "$patched" "$CURSOR_VSCODE_VERSION"
  "$CURSOR_BIN" --install-extension "$patched"
}

COPILOT_VSIX="$WORKDIR/github.copilot.vsix"
COPILOT_CHAT_VSIX="$WORKDIR/github.copilot-chat.vsix"

download_vsix "GitHub" "copilot" "$COPILOT_VSIX"
download_vsix "GitHub" "copilot-chat" "$COPILOT_CHAT_VSIX"

install_with_retry "$COPILOT_VSIX" "github.copilot"
install_with_retry "$COPILOT_CHAT_VSIX" "github.copilot-chat"

cat <<'EOF'

Done. Next steps:
  1. Fully quit and reopen Cursor (Cmd+Q, not just close window).
  2. Command Palette: "GitHub Copilot: Sign In"
  3. If the chat panel does not appear: "View: Show Copilot Chat"

If sign-in hangs, run: cursor --uninstall-extension GitHub.copilot-chat && re-run this script.
EOF
