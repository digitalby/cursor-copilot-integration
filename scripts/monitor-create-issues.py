#!/usr/bin/env python3
"""Read monitor-versions.py output on stdin and open tracking issues.

Deduplication is done by exact issue title: if an issue with the same title
already exists (open or closed), this script does not recreate it.

A new tracker is labelled `action-needed`: it is a real todo (run
`scripts/update-copilot.sh` and verify). When a newer upstream version is
detected, every still-open `upstream:` tracker for the same component that is
strictly older is auto-closed as superseded, so the issue list never piles up
older versions nobody is going to verify. At steady state there is at most one
open tracker per component (Copilot, Copilot Chat, and Cursor per platform):
the newest.

Requires `gh` to be authenticated (GH_TOKEN env in GitHub Actions).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from textwrap import dedent

# Parse the version (and platform, for Cursor) back out of a tracker title.
COPILOT_TITLE_RE = re.compile(r"^upstream: GitHub\.copilot (\S+)$")
COPILOT_CHAT_TITLE_RE = re.compile(r"^upstream: GitHub\.copilot-chat (\S+)$")
CURSOR_TITLE_RE = re.compile(r"^upstream: Cursor (\S+) \((\S+)\)$")


def run(args: list[str], input_: str | None = None) -> str:
    proc = subprocess.run(
        args, input=input_, capture_output=True, text=True, check=True
    )
    return proc.stdout


def version_key(version: str) -> tuple[int, ...]:
    """Numeric tuple for ordering. Tuple comparison handles uneven lengths,
    so 0.48.1 > 0.43.2026040705 (48 > 43 decides it before the long tail)."""
    parts: list[int] = []
    for chunk in version.split("."):
        m = re.match(r"\d+", chunk)
        parts.append(int(m.group()) if m else 0)
    return tuple(parts)


def list_issues(state: str, fields: str) -> list[dict]:
    raw = run(
        [
            "gh",
            "issue",
            "list",
            "--state",
            state,
            "--limit",
            "500",
            "--json",
            fields,
        ]
    )
    return json.loads(raw)


def open_issue_titles() -> set[str]:
    return {e["title"] for e in list_issues("all", "title")}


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


def close_superseded(
    latest_copilot: str, latest_chat: str, latest_cursor: dict
) -> None:
    """Close every open `upstream:` tracker a newer version has obsoleted.
    Cursor is keyed per platform; Copilot and Copilot Chat are global."""
    for issue in list_issues("open", "number,title"):
        title = issue["title"]
        number = issue["number"]

        m = COPILOT_TITLE_RE.match(title)
        if m:
            _close_if_older(number, title, m.group(1), latest_copilot)
            continue

        m = COPILOT_CHAT_TITLE_RE.match(title)
        if m:
            _close_if_older(number, title, m.group(1), latest_chat)
            continue

        m = CURSOR_TITLE_RE.match(title)
        if m:
            version, platform = m.group(1), m.group(2)
            newest = latest_cursor.get(platform)
            if newest is not None:
                _close_if_older(number, title, version, newest)


def _close_if_older(number: int, title: str, version: str, latest: str) -> None:
    if version_key(version) >= version_key(latest):
        return
    run(
        [
            "gh",
            "issue",
            "close",
            str(number),
            "--reason",
            "completed",
            "--comment",
            f"Superseded by `{latest}`. Auto-closing this stale tracker; the "
            f"current version is tracked in its own issue.",
        ]
    )
    print(f"closed superseded: #{number} {title}")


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
        labels=["upstream", "action-needed"],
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
        labels=["upstream", "action-needed"],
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
            labels=["upstream", "action-needed"],
        )

    # Now that the newest trackers exist, retire any older open ones so the
    # issue list never accumulates versions nobody is going to verify.
    close_superseded(copilot, copilot_chat, cursor)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
