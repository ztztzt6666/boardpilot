"""Audit repeat evidence: summary must match the independent run results."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.check_repeat import audit_repeat_dir


def write_run(root: Path, name: str, ok: bool, passed: int, total: int, drc: int) -> None:
    run = root / name
    run.mkdir(parents=True)
    checks = {f"check_{i}": i < passed for i in range(total)}
    result = {
        "ok": ok,
        "checks": checks,
        "steps": {"pcb_export": {"drc": {"totalCount": drc}}},
    }
    (run / "result.json").write_text(json.dumps(result), encoding="utf-8")


class RepeatAuditTests(unittest.TestCase):
    def test_consistent_report_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_run(root, "run-1", True, 3, 4, 0)
            write_run(root, "run-2", True, 3, 4, 0)
            report = {
                "times": 2,
                "passed_runs": 2,
                "pass_rate": 1.0,
                "stable": True,
                "runs": [
                    {"evidence": "run-1", "ok": True, "passed": 3, "total": 4, "drc_export_total": 0},
                    {"evidence": "run-2", "ok": True, "passed": 3, "total": 4, "drc_export_total": 0},
                ],
            }
            (root / "repeat.json").write_text(json.dumps(report), encoding="utf-8")
            self.assertEqual(audit_repeat_dir(root), [])

    def test_summary_drift_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_run(root, "run-1", True, 3, 4, 0)
            report = {
                "times": 1,
                "passed_runs": 1,
                "pass_rate": 1.0,
                "stable": True,
                "runs": [
                    {"evidence": "run-1", "ok": True, "passed": 4, "total": 4, "drc_export_total": 0}
                ],
            }
            (root / "repeat.json").write_text(json.dumps(report), encoding="utf-8")
            issues = audit_repeat_dir(root)
            self.assertTrue(any("passed=4" in issue for issue in issues))

    def test_missing_run_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = {
                "times": 1,
                "passed_runs": 1,
                "pass_rate": 1.0,
                "stable": True,
                "runs": [
                    {"evidence": "run-1", "ok": True, "passed": 1, "total": 1, "drc_export_total": 0}
                ],
            }
            (root / "repeat.json").write_text(json.dumps(report), encoding="utf-8")
            issues = audit_repeat_dir(root)
            self.assertTrue(any("missing result.json" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()
