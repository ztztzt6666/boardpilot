# -*- coding: utf-8 -*-
"""Tests for the netlist design audit."""

import tempfile
import unittest
from pathlib import Path

from boardpilot.audit import _findings, audit_file, summarize


def spec_with(parts, nets, no_connect=None):
    return {
        "name": "unit",
        "parts": [{"ref": r, "lcsc": "C1", "x": 0, "y": 0} for r in parts],
        "nets": nets,
        "no_connect": no_connect or [],
    }


def error_rules(findings):
    return sorted({f.rule for f in findings if f.severity == "error"})


BASE_NETS = [
    {"name": "GND", "kind": "ground", "pins": ["U1.1", "R1.2", "C1.2"]},
    {"name": "VCC", "kind": "power", "pins": ["U1.8", "C1.1"]},
    {"name": "NRST", "pins": ["U1.3", "R1.1"]},
]


class TestAudit(unittest.TestCase):
    def test_minimal_design_passes(self):
        self.assertEqual(error_rules(_findings(spec_with(["U1", "R1", "C1"], BASE_NETS))), [])

    def test_duplicate_ref_is_error(self):
        spec = spec_with(["R1", "R1", "C1"], BASE_NETS)
        self.assertIn("A001", error_rules(_findings(spec)))

    def test_dangling_pin_is_error(self):
        spec = spec_with(["U1", "R1", "C1"], [
            {"name": "GND", "kind": "ground", "pins": ["U1.1", "R1.2", "C1.2"]},
            {"name": "NRST", "pins": ["U1.3", "R9.1", "R1.1"]},
        ])
        self.assertIn("A003", error_rules(_findings(spec)))

    def test_no_ground_is_error(self):
        spec = spec_with(["R1", "R2"], [{"name": "MID", "pins": ["R1.2", "R2.1"]}])
        self.assertIn("A005", error_rules(_findings(spec)))

    def test_missing_crystal_load_cap_is_error(self):
        spec = spec_with(["U1", "Y1", "R1", "C1"], [
            {"name": "GND", "kind": "ground", "pins": ["U1.1", "R1.2", "C1.2", "Y1.2"]},
            {"name": "VCC", "kind": "power", "pins": ["U1.8", "C1.1"]},
            {"name": "OSC_IN", "pins": ["U1.5", "Y1.1"]},
            {"name": "OSC_OUT", "pins": ["U1.6", "Y1.2"]},
        ])
        self.assertIn("A009", error_rules(_findings(spec)))

    def test_cc_without_resistor_is_error(self):
        spec = spec_with(["J1", "U1", "R1", "C1"], [
            {"name": "GND", "kind": "ground", "pins": ["J1.1", "U1.1", "R1.2", "C1.2"]},
            {"name": "VCC", "kind": "power", "pins": ["U1.8", "C1.1"]},
            {"name": "CC1", "pins": ["J1.CC1", "U1.2"]},
            {"name": "NRST", "pins": ["U1.3", "R1.1"]},
        ])
        self.assertIn("A012", error_rules(_findings(spec)))

    def test_power_rail_without_decoupling_is_warning_only(self):
        spec = spec_with(["U1", "R1"], [
            {"name": "GND", "kind": "ground", "pins": ["U1.1", "R1.2"]},
            {"name": "VCC", "kind": "power", "pins": ["U1.8", "U1.4", "R1.1"]},
            {"name": "NRST", "pins": ["U1.3", "R1.1"]},
        ])
        findings = _findings(spec)
        self.assertTrue(any(f.rule == "A007" and f.severity == "warning" for f in findings))
        self.assertFalse(any(f.rule == "A007" and f.severity == "error" for f in findings))

    def test_shipped_cases_have_no_structural_error(self):
        root = Path(__file__).resolve().parents[1] / "cases"
        checked = 0
        for case in sorted(root.glob("*/spec.json")):
            _, findings = audit_file(case)
            checked += 1
            self.assertEqual(
                error_rules(findings), [],
                msg=f"{case.parent.name}: {[f.as_dict() for f in findings if f.severity == 'error']}",
            )
        self.assertGreaterEqual(checked, 5)

    def test_summary_counts(self):
        findings = _findings(spec_with(["R1"], [{"name": "GND", "kind": "ground", "pins": ["R1.1"]}]))
        summary = summarize(findings)
        self.assertEqual(summary["errors"], 0)
        self.assertTrue(summary["passed"])
        self.assertGreaterEqual(summary["warnings"], 1)


if __name__ == "__main__":
    unittest.main()
