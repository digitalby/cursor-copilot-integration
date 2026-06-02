# cursor-copilot-integration

Sideload recipe for running the official GitHub Copilot and Copilot Chat extensions
inside [Cursor](https://cursor.com), which ships with OpenVSX instead of the
Microsoft marketplace and therefore does not list either extension.

No patching of Cursor itself. No rehosting of Microsoft binaries. The installer
pulls the latest VSIX directly from GitHub's own gallery CDN each time it runs.

## Status

- Target: macOS, Cursor 3.x (Apple Silicon or Intel)
- Method: `cursor --install-extension <path-to-vsix>`
- Last verified: 2026-04-12 against Cursor 3.0.16 (bundled VS Code 1.105.1)

## Caveats you should read first

1. **Microsoft's Copilot Terms of Service** only cover use in "official" Copilot
   clients (VS Code, Visual Studio, JetBrains, Neovim, Xcode, Eclipse, the CLI,
   and a handful of others). Cursor is not on that list. Microsoft has not
   publicly moved against sideloaders, but they can revoke API access to
   non-official clients at any time. This repo is a technical recipe, not legal
   advice. You need an active paid Copilot subscription tied to your GitHub
   account for any of this to work.
2. **Cursor's own AI features stay active.** The Copilot Chat sidebar and
   Cursor's chat sidebar coexist; inline Copilot completions may compete with
   Cursor Tab. Disable whichever one you do not want from settings.
3. **Engine version mismatch is common.** The Copilot Chat VSIX targets a
   newer VS Code engine than Cursor bundles. The installer detects this,
   rewrites `engines.vscode` in `extension/package.json`, rewrites the
   `Microsoft.VisualStudio.Code.Engine` property in `extension.vsixmanifest`,
   and drops the signature files so the patched archive still loads.
4. **Proposed APIs are intersected with Cursor's own allowlist.** Cursor's
   `product.json` has an explicit `extensionEnabledApiProposals` map with a
   per-extension list of proposed VS Code APIs it understands. For
   `GitHub.copilot-chat` that list currently holds 41 APIs, including
   `chatStatusItem` (the status bar cat icon). Copilot Chat's VSIX declares
   around 60 proposed APIs, many versioned (`chatParticipantAdditions@3`,
   `chatDebug@4`, etc.) against bleeding-edge VS Code 1.115+ internals.
   The installer intersects the two sets, strips version suffixes so Cursor
   uses its own default version for each proposal, and writes the result back.
   Whatever Cursor knows about stays enabled; the rest is dropped. Features
   that depend on the dropped proposals (agent session workspace, chat debug
   hooks, language model thinking parts, etc.) are inert until a future
   Cursor release adds them to its allowlist, at which point rerunning
   `scripts/update-copilot.sh` picks them up automatically.
4. **Updates are manual.** Run `scripts/update-copilot.sh` whenever you want
   the latest. Cursor will not auto-update sideloaded extensions because they
   are not in its marketplace.
5. **Not affiliated with Microsoft, GitHub, or Cursor.** Upstream changes on
   any side can break this at any moment.

## Quick start

```sh
git clone https://github.com/digitalby/cursor-copilot-integration.git
cd cursor-copilot-integration
./scripts/install-copilot.sh
```

Then restart Cursor, open the Command Palette, run
`GitHub Copilot: Sign In`, and authenticate with your GitHub account.

## Commands

| Script | Purpose |
|---|---|
| `scripts/install-copilot.sh` | Download latest VSIX for `GitHub.copilot` and `GitHub.copilot-chat`, install into Cursor, patch engine version and proposed APIs on failure. |
| `scripts/update-copilot.sh` | Idempotent re-run of the installer. Safe to run anytime. |
| `scripts/uninstall-copilot.sh` | Remove both extensions from Cursor. |
| `scripts/doctor.sh` | Local health check: Cursor CLI, bundled VS Code version, extensions installed, engine compat, proposed-API allowlist state (including `chatStatusItem`), and upstream drift. Exits non-zero on failure so you can wire it into launchd or a shell alias. |
| `scripts/monitor-versions.py` | Probe upstream for latest Copilot, Copilot Chat, and Cursor versions. Used by the GitHub Actions weekly monitor and by `doctor.sh`. |

## When to repatch

- **Cursor app updates (3.0.16 → 3.x.y)**: usually nothing to do. The
  extension files live in `~/.cursor/extensions/` which Cursor does not touch
  on app update, and the patched `engines.vscode` satisfies any newer VS Code
  base. The weekly monitor opens an issue on each new Cursor release so you
  can re-run `doctor.sh` and (optionally) `update-copilot.sh` to pick up any
  new proposed APIs that Cursor just started supporting.
- **Copilot or Copilot Chat VSIX releases**: re-run `scripts/update-copilot.sh`.
  Cursor does not auto-update sideloaded extensions. The monitor workflow
  opens an issue per upstream version so you notice without having to check.
- **Full Cursor reinstall from scratch** (wiping `~/.cursor/`): re-run the
  installer. Not needed on ordinary app updates.

## Automated monitoring

`.github/workflows/monitor-versions.yml` runs every Monday at 09:00 UTC (and
on demand via `workflow_dispatch`). It probes the VS Code Marketplace query
API for `GitHub.copilot` and `GitHub.copilot-chat`, and Cursor's update
endpoint for `darwin-arm64` and `darwin-x64`, then opens one issue per new
version, labelled `upstream` + `action-needed` (a new version is a real todo:
run the installer and verify). Dedup is by exact title, so rerunning is
idempotent. When a newer version is detected the monitor auto-closes any
still-open `upstream:` tracker for the same component that is strictly older,
so the list never piles up versions nobody is going to verify. At steady state
there is at most one open tracker per component: the newest.

All scripts use `set -euo pipefail`, pinned VSIX sources, and no interactive
prompts.

## How the sideload works

Microsoft publishes VSIX builds at a stable URL on `gallery.vsassets.io` keyed
by publisher and extension name:

```
https://<publisher>.gallery.vsassets.io/_apis/public/gallery/publisher/<publisher>/extension/<ext>/latest/assetbyname/Microsoft.VisualStudio.Services.VSIXPackage
```

For Copilot that resolves to two files:

- `GitHub.copilot` (classic inline completions, now in extended deprecation)
- `GitHub.copilot-chat` (chat, agent mode, edits, inline suggestions going forward)

The installer downloads both into a temp dir and runs
`cursor --install-extension <file>` for each. On failure it:

1. Purges any stale extension dir under `~/.cursor/extensions/<id>-*`.
2. Removes the extension's entry from `~/.cursor/extensions/extensions.json`
   (otherwise Cursor refuses reinstall with "Please restart VS Code").
3. Rewrites the VSIX in place with Python's `zipfile`, patching:
   - `extension/package.json` engines.vscode
   - `extension/package.json` enabledApiProposals (removed)
   - `extension.vsixmanifest` `Microsoft.VisualStudio.Code.Engine` Value
   - `extension.vsixmanifest` `<Installation Target>` Version (if present)
   - Dropping any `.signature.p7s` / `.signature.manifest` / `.signature.sig`
4. Retries `cursor --install-extension` with the patched VSIX.

## Troubleshooting

**"Unable to install extension ... is not compatible"**
The engine-version patch should handle this automatically. If it still fails,
Cursor's bundled VS Code is too old and you need to update Cursor first.

**Copilot chat panel does not appear**
Open the Command Palette (`Cmd+Shift+P`) and run `View: Show Copilot Chat`.
Cursor hides the panel by default when its own chat is active.

**Sign-in loop**
Sign out of GitHub in Cursor (`GitHub: Sign Out`), restart, then run
`GitHub Copilot: Sign In` again. Cursor occasionally caches a stale token.

## License

MIT. See `LICENSE`. The VSIX files themselves are Microsoft's and are not
redistributed here.
