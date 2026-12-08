"""Tests for DRC/DFM diagnostics and planner repair feedback."""

from __future__ import annotations

import unittest

from boardpilot.diagnostics import build_planner_feedback, collect_diagnostics


def _result_with_issues() -> dict:
    return {
        "steps": {
            "drc": {
                "errorCount": 1,
                "violations": [
                    {
                        "type": "error",
                        "rule": "PIN_NOT_CONNECTED",
                        "message": "R1 pin is not connected",
                        "primitives": [{"name": "R1($1I1)"}],
                    }
                ],
            },
            "pcb_export": {
                "drc": {"state": "passed", "totalCount": 0, "violations": []},
                "dfmAvailability": {"available": True},
                "dfm": {
                    "issues": [
                        {
                            "rule": "SILK_OVERLAP",
                            "message": "R2 silkscreen overlap",
                            "designators": ["R2"],
                        }
                    ]
                },
            },
        },
        "fab": {
            "gerber": {"ok": True, "missing": []},
            "pnp": {"designators": ["R1", "R2"]},
            "pnp_inside_board": True,
        },
    }


def _clean_result() -> dict:
    return {
        "steps": {
            "drc": {"errorCount": 0, "violations": []},
            "pcb_export": {
                "drc": {"state": "passed", "totalCount": 0, "violations": []},
                "dfmAvailability": {"available": True},
                "dfm": {"issues": []},
            },
        },
        "fab": {
            "gerber": {"ok": True, "missing": []},
            "pnp": {"designators": ["R1"]},
            "pnp_inside_board": True,
        },
    }


class DiagnosticsTests(unittest.TestCase):
    def test_collects_schematic_error_and_dfm_warning(self) -> None:
        diagnostics = collect_diagnostics(_result_with_issues())
        self.assertEqual(len(diagnostics), 2)
        self.assertEqual(diagnostics[0]["severity"], "error")
        self.assertEqual(diagnostics[0]["source"], "schematic-drc")
        self.assertEqual(diagnostics[0]["designators"], ["R1"])
        self.assertEqual(diagnostics[1]["source"], "dfm")
        self.assertEqual(diagnostics[1]["designators"], ["R2"])

    def test_feedback_preserves_lock_and_renders_planner_prompt(self) -> None:
        constraints = {
            "parts": {"U1": {"lcsc": "C504549"}},
            "nets": {"GND": ["U1.1"]},
            "interfaces": ["J1"],
        }
        feedback = build_planner_feedback(_result_with_issues(), constraints)

        self.assertEqual(feedback["status"], "blocked")
        self.assertEqual(feedback["summary"]["errors"], 1)
        self.assertEqual(feedback["summary"]["warnings"], 1)
        self.assertEqual(feedback["summary"]["affected_designators"], ["R1", "R2"])
        self.assertEqual(feedback["constraints_to_preserve"]["locked_parts"], ["U1"])
        self.assertEqual(feedback["constraints_to_preserve"]["locked_nets"], ["GND"])
        self.assertEqual(feedback["constraints_to_preserve"]["interfaces"], ["J1"])
        self.assertEqual(feedback["recheck"], ["ERC", "DRC", "DFM"])
        prompt = feedback["planner_prompt"]
        self.assertIn("R1", prompt)
        self.assertIn("R2", prompt)
        self.assertIn("U1", prompt)
        self.assertIn("GND", prompt)
        self.assertIn("J1", prompt)

    def test_clean_result_has_no_feedback_block(self) -> None:
        feedback = build_planner_feedback(_clean_result())
        self.assertEqual(feedback["status"], "clean")
        self.assertEqual(feedback["summary"]["errors"], 0)
        self.assertEqual(feedback["summary"]["warnings"], 0)
        self.assertEqual(feedback["diagnostics"], [])
        self.assertIn("未记录未解决诊断", feedback["planner_prompt"])

    def test_eda_drc_error_type_becomes_readable_rule_and_count(self) -> None:
        result = {
            "steps": {
                "pcb_export": {
                    "drc": {
                        "state": "failed",
                        "totalCount": 3,
                        "violations": [
                            {"errorType": "No Connection", "obj1Type": "SMD Pad"},
                            {"errorType": "No Connection", "obj1Type": "SMD Pad"},
                            {"errorType": "No Connection", "obj1Type": "TH Pad"},
                        ],
                    },
                    "dfmAvailability": {"available": False, "reason": "NOT_PRIVATE"},
                }
            }
        }
        diagnostics = collect_diagnostics(result)
        rules = {(item["rule"], item["message"], item["count"]) for item in diagnostics}
        self.assertIn(("No Connection", "No Connection SMD Pad", 2), rules)
        self.assertIn(("No Connection", "No Connection TH Pad", 1), rules)

        feedback = build_planner_feedback(result)
        self.assertEqual(feedback["status"], "blocked")
        prompt = feedback["planner_prompt"]
        self.assertIn("No Connection SMD Pad", prompt)
        self.assertIn("2 处", prompt)


if __name__ == "__main__":
    unittest.main()
