"""Tests for the auditable revision plan."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from boardpilot.pipeline import ROOT
from boardpilot.revision import build_revision_plan

CASE = ROOT / "cases" / "04_type_c_555"


class RevisionPlanTests(unittest.TestCase):
    def test_allowed_revision_is_approved_and_records_impact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            manifest = build_revision_plan(
                CASE / "spec.json",
                CASE / "spec.eco.json",
                CASE / "constraints.lock.json",
                request="把 555 闪烁频率提高一档。",
                out=out,
            )

        revision = manifest["revision"]
        self.assertEqual(revision["status"], "approved")
        self.assertEqual(revision["impacted_parts"], ["R2"])
        self.assertEqual(revision["violations"], [])
        self.assertIn("ERC", revision["recheck"])
        self.assertIn("DRC", revision["recheck"])
        self.assertIn("DFM", revision["recheck"])
        self.assertEqual(manifest["request"], "把 555 闪烁频率提高一档。")
        self.assertTrue(Path(manifest["plan"]).name == "revision-plan.json")

    def test_locked_change_blocks_revision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = build_revision_plan(
                CASE / "spec.json",
                CASE / "spec.violation.json",
                CASE / "constraints.lock.json",
                request="错误地替换锁定的 U1。",
                out=Path(tmp),
            )

        revision = manifest["revision"]
        self.assertEqual(revision["status"], "blocked")
        self.assertTrue(revision["violations"])
        self.assertTrue(any("U1" in violation for violation in revision["violations"]))


if __name__ == "__main__":
    unittest.main()
