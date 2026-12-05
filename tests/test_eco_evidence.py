"""Regression checks for committed ECO evidence files."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ECO = ROOT / "evidence" / "eco"


class EcoEvidenceTests(unittest.TestCase):
    def load(self, name: str) -> dict:
        return json.loads((ECO / name).read_text(encoding="utf-8"))

    def test_committed_reports_use_repo_relative_paths(self) -> None:
        for name in ("eco-report.json", "violation-report.json"):
            report = self.load(name)
            for key in ("base", "new", "lock"):
                self.assertFalse(Path(report[key]).is_absolute(), f"{name}:{key}")
                self.assertTrue(report[key].startswith("cases/"))

    def test_allowed_eco_has_no_violations(self) -> None:
        report = self.load("eco-report.json")
        self.assertTrue(report["ok"])
        self.assertEqual(report["violations"], [])
        self.assertEqual(report["diff"]["parts"]["changed"], ["R2"])
        self.assertEqual(report["diff"]["recheck"], ["ERC", "DRC", "DFM"])

    def test_locked_part_change_is_rejected(self) -> None:
        report = self.load("violation-report.json")
        self.assertFalse(report["ok"])
        self.assertEqual(report["diff"]["parts"]["changed"], ["U1"])
        self.assertTrue(any("锁定器件被替换" in item for item in report["violations"]))


if __name__ == "__main__":
    unittest.main()
