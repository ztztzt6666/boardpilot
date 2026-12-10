"""Repeatability report tests: a single green run is not a pass rate."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.repeat import repeat_case, summarize_result

ROOT = Path(__file__).resolve().parents[1]


class RepeatTests(unittest.TestCase):
    def test_repeat_records_spread_and_pass_rate(self):
        calls = []

        def runner(spec: Path, evidence: Path) -> dict:
            calls.append(evidence.name)
            index = len(calls)
            evidence.mkdir(parents=True, exist_ok=True)
            return {
                "ok": index == 1,
                "checks": {"a": True, "b": index == 1},
                "steps": {
                    "pcb_auto": {"drcAfterRoute": index == 1, "drcAfterRetry": index == 1},
                    "pcb_export": {"drc": {"totalCount": 0 if index == 1 else 3}},
                },
                "duration_s": 12.5,
            }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "case.json"
            spec.write_text('{"name":"case"}\n', encoding="utf-8")
            report = repeat_case(spec, root / "out", runner, times=2)
            self.assertEqual(report["passed_runs"], 1)
            self.assertEqual(report["pass_rate"], 0.5)
            self.assertFalse(report["stable"])
            self.assertEqual(report["checks"], {"min": 1, "max": 2})
            self.assertEqual(report["drc_export_total"], {"min": 0, "max": 3})
            saved = json.loads((root / "out" / "repeat.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["runs"][1]["drc_export_total"], 3)

    def test_repeat_records_runner_exception_as_failed_run(self):
        calls = []

        def runner(spec: Path, evidence: Path) -> dict:
            calls.append(evidence.name)
            raise RuntimeError("simulated crash")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "case.json"
            spec.write_text('{"name":"case"}\n', encoding="utf-8")
            report = repeat_case(spec, root / "out", runner, times=2)
            self.assertEqual(report["passed_runs"], 0)
            self.assertEqual(report["pass_rate"], 0.0)
            self.assertFalse(report["stable"])
            self.assertEqual(report["runs"][0]["failed"], ["run-error"])
            self.assertIn("simulated crash", report["runs"][0]["error"])
            self.assertTrue((root / "out" / "repeat.json").exists())

    def test_repeat_rejects_single_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "case.json"
            spec.write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                repeat_case(spec, Path(tmp) / "out", lambda s, e: {}, times=1)

    def test_slim_repeat_drops_binaries_but_keeps_evidence(self):
        def runner(spec: Path, evidence: Path) -> dict:
            evidence.mkdir(parents=True, exist_ok=True)
            (evidence / "result.json").write_text('{"ok": true}', encoding="utf-8")
            (evidence / "case_placement.json").write_text("{}", encoding="utf-8")
            (evidence / "case_pcb.png").write_bytes(b"png")
            (evidence / "case_gerber.zip").write_bytes(b"x" * 1024)
            (evidence / "case_3d.step").write_bytes(b"x" * 1024)
            return {"ok": True, "checks": {"a": True}, "steps": {}}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "case.json"
            spec.write_text('{"name":"case"}\n', encoding="utf-8")
            report = repeat_case(spec, root / "out", runner, times=2, slim=True)
            self.assertEqual(report["artifact_policy"], "slim")
            run = report["runs"][0]
            self.assertIn("case_gerber.zip", run["dropped_artifacts"])
            self.assertIn("case_3d.step", run["dropped_artifacts"])
            run_dir = root / "out" / "run-1"
            self.assertFalse((run_dir / "case_gerber.zip").exists())
            self.assertFalse((run_dir / "case_3d.step").exists())
            self.assertTrue((run_dir / "result.json").exists())
            self.assertTrue((run_dir / "case_placement.json").exists())
            self.assertTrue((run_dir / "case_pcb.png").exists())

    def test_summarize_real_case_exposes_floor(self):
        result = json.loads((ROOT / "evidence" / "autocorrect-04" / "result.json").read_text(encoding="utf-8"))
        summary = summarize_result(result)
        self.assertIn("board_advice", summary)
        # Older evidence predates the floor; the field must still be explicit.
        self.assertIn("packing_floor", summary)


if __name__ == "__main__":
    unittest.main()
