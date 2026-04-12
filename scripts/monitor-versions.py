#!/usr/bin/env python3
"""Probe upstream versions for Copilot, Copilot Chat, and Cursor.

Prints a JSON object to stdout with the observed latest versions. Intended to
run from a GitHub Actions weekly cron; the workflow diffs the result against
existing open issues and creates new ones for anything unseen.

Runs locally with no auth.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

MARKETPLACE_QUERY_URL = (
    "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
)
CURSOR_UPDATE_URL = "https://api2.cursor.sh/updates/api/update/{platform}/cursor/0.0.0/stable"
CURSOR_PLATFORMS = ("darwin-arm64", "darwin-x64")


def _http_post_json(url: str, body: dict, headers: dict) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def _http_get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def query_marketplace_version(ext_id: str) -> str:
    body = {
        "filters": [{"criteria": [{"filterType": 7, "value": ext_id}]}],
        "flags": 914,
    }
    headers = {
        "Accept": "application/json;api-version=7.2-preview.1",
        "Content-Type": "application/json",
    }
    data = _http_post_json(MARKETPLACE_QUERY_URL, body, headers)
    extensions = data["results"][0]["extensions"]
    if not extensions:
        raise RuntimeError(f"marketplace returned no extensions for {ext_id}")
    return extensions[0]["versions"][0]["version"]


def query_cursor_version(platform: str) -> str:
    data = _http_get_json(CURSOR_UPDATE_URL.format(platform=platform))
    return data["name"]


def main() -> int:
    result: dict[str, object] = {}
    try:
        result["copilot"] = query_marketplace_version("GitHub.copilot")
        result["copilot_chat"] = query_marketplace_version("GitHub.copilot-chat")
    except (urllib.error.URLError, KeyError, RuntimeError) as e:
        print(f"marketplace probe failed: {e}", file=sys.stderr)
        return 2

    cursor_versions: dict[str, str] = {}
    for platform in CURSOR_PLATFORMS:
        try:
            cursor_versions[platform] = query_cursor_version(platform)
        except (urllib.error.URLError, KeyError) as e:
            print(f"cursor probe failed for {platform}: {e}", file=sys.stderr)
    if not cursor_versions:
        print("cursor probe failed for all platforms", file=sys.stderr)
        return 2
    result["cursor"] = cursor_versions

    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
