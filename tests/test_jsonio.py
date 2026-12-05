"""Unit tests for mixed-log JSON extraction."""

from __future__ import annotations

import unittest

from boardpilot.jsonio import extract_json_object


class JsonIoTests(unittest.TestCase):
    def test_ignores_brace_in_preceding_log_line(self) -> None:
        text = (
            '[INFO] Config loaded: {env: "prod"}\n'
            '{"ok": true, "value": {"x": 1, "y": 2}}'
        )
        payload = extract_json_object(text)
        self.assertEqual(payload, {"ok": True, "value": {"x": 1, "y": 2}})

    def test_prefers_outer_object_over_nested_fragment(self) -> None:
        text = '{"ok": true, "value": {"net": "VCC"}}'
        payload = extract_json_object(text)
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["value"], {"net": "VCC"})

    def test_returns_none_without_valid_object(self) -> None:
        self.assertIsNone(extract_json_object("no json here"))

    def test_strips_markdown_fence(self) -> None:
        text = '```json\n{"name": "case", "nets": []}\n```'
        payload = extract_json_object(text)
        self.assertEqual(payload, {"name": "case", "nets": []})


if __name__ == "__main__":
    unittest.main()
