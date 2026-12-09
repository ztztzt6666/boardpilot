"""Tests for the CLI surface: argument wiring and exit codes."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.cli import main
from boardpilot.pipeline import ROOT

VALID_SPEC = ROOT / "cases" / "01_led_series" / "spec.json"


class CliTests(unittest.TestCase):
    def test_speccheck_accepts_valid_spec(self) -> None:
        self.assertEqual(main(["speccheck", str(VALID_SPEC)]), 0)

    def test_speccheck_rejects_invalid_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(
                json.dumps(
                    {
                        "name": "bad",
                        "parts": [
                            {"ref": "R1", "lcsc": "C17408", "x": 10, "y": 10},
                            {"ref": "R1", "lcsc": "C17408", "x": 20, "y": 20},
                        ],
                        "nets": [{"name": "N1", "pins": ["R1.1", "R1.2"]}],
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(main(["speccheck", str(bad)]), 1)

    def test_speccheck_accepts_autocorrect_placement(self) -> None:
        self.assertEqual(main(["speccheck", str(ROOT / "demo" / "autocorrect" / "02_autocorrect.json")]), 0)
        self.assertEqual(
            main(["speccheck", str(ROOT / "demo" / "autocorrect" / "04_type_c_autocorrect.json")]), 0
        )

    def test_speccheck_rejects_unknown_placement(self) -> None:
        spec = json.loads(VALID_SPEC.read_text(encoding="utf-8"))
        spec["pcb"] = True
        spec["board_width"] = 1200
        spec["board_height"] = 900
        spec["pcb_placement"] = "magic"
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps(spec), encoding="utf-8")
            self.assertEqual(main(["speccheck", str(bad)]), 1)

    def test_repair_wires_second_round_override(self) -> None:
        demo = ROOT / "demo" / "repair"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            code = main(
                [
                    "repair",
                    "--evidence",
                    str(ROOT / "evidence" / "repair" / "round1"),
                    "--base",
                    str(demo / "round1_spec.json"),
                    "--new",
                    str(demo / "candidate_spec.json"),
                    "--lock",
                    str(demo / "constraints.lock.json"),
                    "--out",
                    str(out),
                    "--second-round",
                    str(out / "round2"),
                ]
            )
            self.assertEqual(code, 0)
            plan = json.loads((out / "repair-plan.json").read_text(encoding="utf-8"))
            self.assertTrue(plan["second_round"]["evidence_dir"].endswith("round2"))
            self.assertIn("DRC", plan["revision"]["recheck"])


    def test_repair_blocks_locked_violation_without_crashing(self) -> None:
        demo = ROOT / "cases" / "04_type_c_555"
        evidence = ROOT / "evidence" / "04_type_c_555"
        with tempfile.TemporaryDirectory() as tmp:
            code = main(
                [
                    "repair",
                    "--evidence",
                    str(evidence),
                    "--base",
                    str(demo / "spec.json"),
                    "--new",
                    str(demo / "spec.violation.json"),
                    "--lock",
                    str(demo / "constraints.lock.json"),
                    "--out",
                    str(Path(tmp)),
                ]
            )
            self.assertEqual(code, 1)
            plan = json.loads((Path(tmp) / "repair-plan.json").read_text(encoding="utf-8"))
            self.assertTrue(plan["revision"]["blocked_reasons"])
            self.assertTrue(all(isinstance(item, dict) for item in plan["revision"]["blocked_reasons"]))

    def test_fit_reports_missing_board_size_without_crashing(self) -> None:
        spec = json.loads(VALID_SPEC.read_text(encoding="utf-8"))
        spec["board_width"] = 0
        spec["board_height"] = 0
        spec["mechanical"] = {
            "enclosure_inner_width_mm": 200,
            "enclosure_inner_height_mm": 150,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps(spec), encoding="utf-8")
            self.assertEqual(main(["fit", str(path)]), 1)


if __name__ == "__main__":
    unittest.main()
