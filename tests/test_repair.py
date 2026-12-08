"""Tests for the auditable DRC/DFM repair-revalidation plan."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.pipeline import ROOT
from boardpilot.repair import build_repair_plan

CASE = ROOT / "cases" / "04_type_c_555"
EVIDENCE = ROOT / "evidence" / "04_type_c_555"


class RepairPlanTests(unittest.TestCase):
    def test_repair_plan_records_source_diagnostics_and_second_round(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            manifest = build_repair_plan(
                EVIDENCE,
                CASE / "spec.json",
                CASE / "spec.eco.json",
                CASE / "constraints.lock.json",
                request="根据 feedback 调整候选 spec，修复后重新复验。",
                out=out,
            )

            self.assertEqual(manifest["revision"]["status"], "needs-revalidation")
            self.assertEqual(manifest["revision"]["impacted_parts"], ["R2"])
            self.assertTrue(manifest["source_evidence"]["source_diagnostics"])
            self.assertTrue(manifest["candidate"]["spec_sha256"])
            second_round = out / "second-round"
            self.assertEqual(manifest["second_round"]["evidence_dir"], str(second_round).replace("\\", "/"))
            self.assertTrue(any("boardpilot run" in cmd for cmd in manifest["second_round"]["commands"]))
            self.assertTrue(any("boardpilot review" in cmd for cmd in manifest["second_round"]["commands"]))
            self.assertTrue((out / "repair-plan.json").exists())

    def test_repair_plan_blocks_invalid_candidate_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invalid = Path(tmp) / "invalid.json"
            invalid.write_text(
                json.dumps(
                    {
                        "name": "invalid_candidate",
                        "friendly_name": "Invalid Candidate",
                        "description": "test",
                        "parts": [
                            {"ref": "R1", "lcsc": "C17408", "x": 300, "y": 300},
                            {"ref": "R1", "lcsc": "C17408", "x": 500, "y": 300},
                        ],
                        "nets": [
                            {"name": "VCC", "kind": "power", "pins": ["R1.1"]},
                            {"name": "NET1", "pins": ["R1.2"]},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            manifest = build_repair_plan(
                EVIDENCE,
                CASE / "spec.json",
                invalid,
                CASE / "constraints.lock.json",
                request="候选 spec 自身不合规。",
                out=Path(tmp) / "repair",
            )

            self.assertEqual(manifest["revision"]["status"], "blocked")
            self.assertFalse(manifest["candidate"]["valid"])
            self.assertTrue(any(item["code"] == "DUPLICATE_REF" for item in manifest["candidate"]["spec_check"]))

    def test_repair_plan_blocks_locked_violation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = build_repair_plan(
                EVIDENCE,
                CASE / "spec.json",
                CASE / "spec.violation.json",
                CASE / "constraints.lock.json",
                request="错误地替换锁定器件。",
                out=Path(tmp),
            )

        self.assertEqual(manifest["revision"]["status"], "blocked")
        self.assertTrue(any("U1" in violation for violation in manifest["revision"]["violations"]))

    def test_repair_plan_treats_layout_policy_as_board_wide_change(self) -> None:
        demo = ROOT / "demo" / "repair"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            manifest = build_repair_plan(
                ROOT / "evidence" / "repair" / "round1",
                demo / "round1_spec.json",
                demo / "candidate_spec.json",
                demo / "constraints.lock.json",
                request="漏布局直接布线，候选 spec 切换货架布局。",
                out=out,
                second_round=ROOT / "evidence" / "repair" / "round2",
            )

            revision = manifest["revision"]
            self.assertEqual(revision["status"], "needs-revalidation")
            self.assertEqual(revision["layout"]["placement"], {"before": "none", "after": "shelf"})
            # Moving every footprint rechecks the whole board, not one part.
            self.assertEqual(len(revision["impacted_parts"]), 7)
            self.assertIn("DRC", revision["recheck"])
            self.assertIn("DFM", revision["recheck"])
            self.assertTrue(manifest["second_round"]["evidence_dir"].endswith("evidence/repair/round2"))



if __name__ == "__main__":
    unittest.main()
