import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.advice_check import _next_size, candidate_spec, summarize, verify


def _result(checks, advice=None, drc=0, retry=False):
    placement = {}
    if advice is not None:
        placement["board_advice"] = advice
    return {
        "checks": checks,
        "steps": {
            "pcb_auto": {
                "drcAfterRoute": False,
                "drcAfterRetry": retry,
                "placement": placement,
            },
            "pcb_export": {"drc": {"totalCount": drc}},
        },
    }


class CandidateSpecTest(unittest.TestCase):
    def test_overrides_board_and_renames(self):
        spec = {"name": "demo", "board_width": 2000, "board_height": 1500, "items": []}
        advice = {"min_width": 3400, "min_height": 2200}
        candidate = candidate_spec(spec, advice)
        self.assertEqual(candidate["board_width"], 3400)
        self.assertEqual(candidate["board_height"], 2200)
        self.assertEqual(candidate["name"], "demo_advice_3400x2200")
        self.assertEqual(spec["board_width"], 2000, "原 spec 不应被修改")


class SummarizeTest(unittest.TestCase):
    def test_counts_failed_checks(self):
        result = _result({"a": True, "b": False}, drc=3)
        summary = summarize(result)
        self.assertEqual(summary["passed"], 1)
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["failed"], ["b"])
        self.assertEqual(summary["drc_total"], 3)


class VerifyFlowTest(unittest.TestCase):
    def _run(self, second_ok):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "spec.json"
            spec.write_text(json.dumps({"name": "case", "board_width": 2000, "board_height": 1500}), encoding="utf-8")
            advice = {
                "reason": "oversize",
                "min_width": 3400,
                "min_height": 2200,
                "current_width": 2000,
                "current_height": 1500,
            }

            def runner(path, evidence):
                evidence.mkdir(parents=True, exist_ok=True)
                payload = json.loads(Path(path).read_text(encoding="utf-8"))
                if payload["name"] == "case":
                    result = _result({"pcb_ok": False}, advice=advice, drc=7)
                else:
                    result = _result({"pcb_ok": second_ok}, drc=0 if second_ok else 2)
                (evidence / "result.json").write_text(json.dumps(result), encoding="utf-8")
                return result

            return verify(spec, root / "out", runner)

    def test_verified_when_second_round_passes(self):
        report = self._run(True)
        self.assertEqual(report["status"], "verified")
        self.assertTrue(report["verified"])
        self.assertEqual(report["candidate"]["board_width"], 3400)
        self.assertEqual(report["first"]["drc_total"], 7)

    def test_failed_when_second_round_keeps_errors(self):
        report = self._run(False)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["verified"])
        self.assertIn("failed-checks:", report["reasons"][0])

    def test_board_override_reaches_first_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "spec.json"
            spec.write_text(json.dumps({"name": "case", "board_width": 3400, "board_height": 2200}), encoding="utf-8")
            seen = {}

            def runner(path, evidence):
                payload = json.loads(Path(path).read_text(encoding="utf-8"))
                seen["board"] = (payload["board_width"], payload["board_height"])
                evidence.mkdir(parents=True, exist_ok=True)
                result = _result({"pcb_ok": True})
                (evidence / "result.json").write_text(json.dumps(result), encoding="utf-8")
                return result

            report = verify(spec, root / "out", runner, board=(2000, 1500))
            self.assertEqual(seen["board"], (2000, 1500))
            self.assertEqual(report["spec"], "spec.json")

    def test_escalates_until_a_candidate_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "spec.json"
            spec.write_text(json.dumps({"name": "case", "board_width": 800, "board_height": 600}), encoding="utf-8")
            advice = {
                "min_width": 1000,
                "min_height": 800,
                "current_width": 800,
                "current_height": 600,
            }
            seen: list[int] = []

            def runner(path, evidence):
                evidence.mkdir(parents=True, exist_ok=True)
                payload = json.loads(Path(path).read_text(encoding="utf-8"))
                if payload["name"] == "case":
                    result = _result({"pcb_ok": False}, advice=advice, drc=5)
                else:
                    seen.append(payload["board_width"])
                    ok = payload["board_width"] >= 1200
                    result = _result({"pcb_ok": ok}, drc=0 if ok else 2)
                (evidence / "result.json").write_text(json.dumps(result), encoding="utf-8")
                return result

            report = verify(spec, root / "out", runner, max_attempts=3)
            self.assertEqual(report["status"], "verified")
            self.assertEqual(seen, [1000, 1100, 1300])
            self.assertEqual(len(report["attempts"]), 3)
            self.assertEqual(report["candidate"]["board_width"], 1300)

    def test_growth_rounds_up_to_hundred(self):
        self.assertEqual(_next_size(1000, 800), (1100, 900))
        self.assertEqual(_next_size(1001, 801), (1200, 900))

    def test_no_growth_when_advice_is_not_larger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "spec.json"
            spec.write_text(json.dumps({"name": "case", "board_width": 800, "board_height": 600}), encoding="utf-8")
            advice = {
                "min_width": 800,
                "min_height": 600,
                "current_width": 800,
                "current_height": 600,
            }

            def runner(path, evidence):
                evidence.mkdir(parents=True, exist_ok=True)
                result = _result({"pcb_ok": False}, advice=advice, drc=3)
                (evidence / "result.json").write_text(json.dumps(result), encoding="utf-8")
                return result

            report = verify(spec, root / "out", runner)
            self.assertEqual(report["status"], "no_growth")
            self.assertFalse(report["verified"])
            self.assertEqual(report["reasons"], ["advice-not-larger"])

    def test_missing_current_size_uses_spec_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "spec.json"
            spec.write_text(json.dumps({"name": "case", "board_width": 800, "board_height": 600}), encoding="utf-8")
            advice = {"min_width": 1000, "min_height": 800}

            def runner(path, evidence):
                evidence.mkdir(parents=True, exist_ok=True)
                result = _result({"pcb_ok": False}, advice=advice, drc=3)
                (evidence / "result.json").write_text(json.dumps(result), encoding="utf-8")
                return result

            report = verify(spec, root / "out", runner)
            self.assertNotEqual(report["status"], "no_growth")

    def test_no_advice_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "spec.json"
            spec.write_text(json.dumps({"name": "case"}), encoding="utf-8")

            def runner(path, evidence):
                evidence.mkdir(parents=True, exist_ok=True)
                result = _result({"pcb_ok": True})
                (evidence / "result.json").write_text(json.dumps(result), encoding="utf-8")
                return result

            report = verify(spec, root / "out", runner)
            self.assertEqual(report["status"], "no_advice")
            self.assertTrue((root / "out" / "advice-check.json").exists())


if __name__ == "__main__":
    unittest.main()
