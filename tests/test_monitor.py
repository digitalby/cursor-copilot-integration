"""Tests for the upstream-tracker issue logic in scripts/monitor-create-issues.py.

Stdlib only (no pytest, no network, no `gh`): `run` is patched so
`close_superseded` operates on a fixed issue list and records what it would
close. Run with `make test` or `python3 -m unittest discover -s tests`.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import unittest
from unittest import mock

_SCRIPT = (
    pathlib.Path(__file__).resolve().parents[1] / "scripts" / "monitor-create-issues.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("monitor_create_issues", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = _load()


class VersionKeyTests(unittest.TestCase):
    def test_orders_irregular_copilot_chat_scheme(self):
        # 48 > 43 must decide before the long calendar-style tail.
        self.assertGreater(m.version_key("0.48.1"), m.version_key("0.43.2026040705"))

    def test_orders_cursor_patches(self):
        self.assertGreater(m.version_key("3.6.31"), m.version_key("3.5.33"))
        self.assertGreater(m.version_key("3.6.31"), m.version_key("3.6.21"))
        self.assertEqual(m.version_key("1.388.0"), m.version_key("1.388.0"))


class TitleRegexTests(unittest.TestCase):
    def test_copilot_regex_does_not_swallow_copilot_chat(self):
        self.assertEqual(
            m.COPILOT_TITLE_RE.match("upstream: GitHub.copilot 1.388.0").group(1),
            "1.388.0",
        )
        self.assertIsNone(
            m.COPILOT_TITLE_RE.match("upstream: GitHub.copilot-chat 0.48.1")
        )
        self.assertEqual(
            m.COPILOT_CHAT_TITLE_RE.match("upstream: GitHub.copilot-chat 0.48.1").group(1),
            "0.48.1",
        )

    def test_cursor_regex_captures_version_and_platform(self):
        match = m.CURSOR_TITLE_RE.match("upstream: Cursor 3.6.31 (darwin-arm64)")
        self.assertEqual(match.group(1), "3.6.31")
        self.assertEqual(match.group(2), "darwin-arm64")

    def test_non_tracker_titles_are_ignored(self):
        title = "Linux and Windows support for the installer"
        self.assertIsNone(m.COPILOT_TITLE_RE.match(title))
        self.assertIsNone(m.COPILOT_CHAT_TITLE_RE.match(title))
        self.assertIsNone(m.CURSOR_TITLE_RE.match(title))


class CloseSupersededTests(unittest.TestCase):
    def _run_against(self, open_issues, latest):
        closed: list[int] = []

        def fake_run(args, input_=None):
            if args[:3] == ["gh", "issue", "list"]:
                return json.dumps(open_issues)
            if args[:3] == ["gh", "issue", "close"]:
                closed.append(int(args[3]))
                return ""
            raise AssertionError(f"unexpected gh call: {args}")

        with mock.patch.object(m, "run", fake_run):
            m.close_superseded(*latest)
        return closed

    def test_selects_only_strictly_older(self):
        open_issues = [
            {"number": 24, "title": "upstream: Cursor 3.6.31 (darwin-x64)"},
            {"number": 23, "title": "upstream: Cursor 3.6.31 (darwin-arm64)"},
            {"number": 22, "title": "upstream: Cursor 3.5.33 (darwin-x64)"},
            {"number": 21, "title": "upstream: Cursor 3.5.33 (darwin-arm64)"},
            {"number": 18, "title": "upstream: GitHub.copilot-chat 0.48.1"},
            {"number": 11, "title": "upstream: GitHub.copilot-chat 0.45.1"},
            {"number": 5, "title": "upstream: GitHub.copilot-chat 0.43.2026040705"},
            {"number": 4, "title": "upstream: GitHub.copilot 1.388.0"},
            {"number": 1, "title": "Linux and Windows support for the installer"},
        ]
        closed = self._run_against(
            open_issues,
            ("1.388.0", "0.48.1", {"darwin-arm64": "3.6.31", "darwin-x64": "3.6.31"}),
        )
        # Strictly-older trackers close; newest per component and the
        # non-tracker enhancement (#1) stay open.
        self.assertEqual(sorted(closed), [5, 11, 21, 22])

    def test_no_op_when_all_current(self):
        open_issues = [
            {"number": 23, "title": "upstream: Cursor 3.6.31 (darwin-arm64)"},
            {"number": 18, "title": "upstream: GitHub.copilot-chat 0.48.1"},
            {"number": 4, "title": "upstream: GitHub.copilot 1.388.0"},
        ]
        closed = self._run_against(
            open_issues, ("1.388.0", "0.48.1", {"darwin-arm64": "3.6.31"})
        )
        self.assertEqual(closed, [])


if __name__ == "__main__":
    unittest.main()
