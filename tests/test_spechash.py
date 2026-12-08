"""Spec hashes must not depend on the checkout's line endings."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from boardpilot.spechash import normalized_spec_hash


class SpecHashTests(unittest.TestCase):
    def test_crlf_and_lf_produce_the_same_hash(self) -> None:
        body = '{"name": "demo", "parts": []}\n'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lf = root / "lf.json"
            crlf = root / "crlf.json"
            lf.write_bytes(body.encode("utf-8"))
            crlf.write_bytes(body.replace("\n", "\r\n").encode("utf-8"))

            self.assertEqual(normalized_spec_hash(lf), normalized_spec_hash(crlf))

    def test_content_change_changes_the_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "a.json"
            second = root / "b.json"
            first.write_text('{"name": "a"}\n', encoding="utf-8")
            second.write_text('{"name": "b"}\n', encoding="utf-8")

            self.assertNotEqual(normalized_spec_hash(first), normalized_spec_hash(second))


if __name__ == "__main__":
    unittest.main()
