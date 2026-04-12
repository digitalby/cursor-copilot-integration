#!/usr/bin/env python3
"""Read monitor-versions.py output on stdin and open tracking issues.

Deduplication is done by exact issue title: if an open issue with the same
title exists, this script does nothing. Closing the issue in a future run
signals "I looked at this version and decided nothing needs to change."
Reopening or filing a new one lets the automation fire again.

Requires `gh` to be authenticated (GH_TOKEN env in GitHub Actions).
"""
from __future__ import annotations

import json
import subprocess
import sys
from textwrap import dedent


def run(args: list[str], input_: str | None = None) -> str:
    proc = subprocess.run(
        args, input=input_, capture_output=True, text=True, check=True
    )
    return proc.stdout


def open_issue_titles() -> set[str]:
    raw = run(
        [
            "gh",
            "issue",
            "list",
            "--state",
            "all",
            "--limit",
            "500",
            "--json",
            "title",
        ]
    )
    return {e["title"] for e in json.loads(raw)}


def ensure_issue(title: str, body: str, labels: list[str]) -> None:
    existing = open_issue_titles()
    if title in existing:
        print(f"skip (exists): {title}")
        return
    args = [
        "gh",
        "issue",
        "create",
        "--title",
        title,
        "--body",
        body,
    ]
    for label in labels:
        args += ["--label", label]
    run(args)
    print(f"opened: {title}")


def main() -> int:
    data = json.loads(sys.stdin.read())
    copilot = data["copilot"]
    copilot_chat = data["copilot_chat"]
    cursor = data["cursor"]

    ensure_issue(
        title=f"upstream: GitHub.copilot {copilot}",
        body=dedent(
            f"""\
            Detected new upstream version for `GitHub.copilot`: **{copilot}**.

            Next actions:
            - Run `scripts/update-copilot.sh` locally to verify it still installs.
            - If the install path changed, update `scripts/install-copilot.sh`.
            - Close this issue once verified.
            """
        ),
        labels=["upstream"],
    )

    ensure_issue(
        title=f"upstream: GitHub.copilot-chat {copilot_chat}",
        body=dedent(
            f"""\
            Detected new upstream version for `GitHub.copilot-chat`: **{copilot_chat}**.

            Next actions:
            - Run `scripts/update-copilot.sh` locally to verify it still installs.
            - Confirm the engine patch + `enabledApiProposals` strip still apply.
            - If Microsoft added new contribution points that Cursor's base rejects, update the patcher.
            - Close this issue once verified.
            """
        ),
        labels=["upstream"],
    )

    for platform, version in cursor.items():
        ensure_issue(
            title=f"upstream: Cursor {version} ({platform})",
            body=dedent(
                f"""\
                Detected new Cursor release on `{platform}`: **{version}**.

                Next actions:
                - Check the VS Code base version in `Cursor.app/Contents/Resources/app/product.json`.
                - If it crosses 1.115.0, the `enabledApiProposals` strip in `scripts/install-copilot.sh` can likely be removed (see #2).
                - Re-run `scripts/update-copilot.sh` and verify Copilot + Copilot Chat still install cleanly.
                - Close this issue once verified.
                """
            ),
            labels=["upstream"],
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
