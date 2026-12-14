"""Freehand evidence must be verifiable by the same independent acceptance."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.acceptance import accept_evidence
from boardpilot.spechash import normalized_spec_hash


def _write_evidence(root: Path, *, tamper: bool = False, spec_path: str | None = None) -> Path:
    evidence = root / "evidence" / "case" / "freehand"
    evidence.mkdir(parents=True)
    payload = b"PROTEL NETLIST 2.0\n[\nDESIGNATOR\nR1\n*\n]\n"
    (evidence / "case.net").write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    if tamper:
        digest = "0" * 64
    summary = {
        "plan": "cases/case/plan.json",
        "case": "case",
        "status": "ok",
        "evidence": {"netlist": "case.net"},
        "artifacts": {"case.net": digest},
        "steps": {"pins": {}},
        "drc": {},
        "meter": {"calls": 3},
    }
    if spec_path:
        summary["spec"] = spec_path
        summary["spec_sha256"] = normalized_spec_hash(Path(spec_path))
    (evidence / "freehand.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    return evidence


class FreehandAcceptanceTests(unittest.TestCase):
    def test_missing_spec_is_reported_instead_of_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = _write_evidence(Path(tmp))
            report = accept_evidence(evidence)
            spec_items = [c for c in report["checks"] if c["id"] == "spec"]
            self.assertTrue(spec_items)
            self.assertEqual(spec_items[0]["status"], "fail")
            self.assertIn("--spec", spec_items[0]["detail"])

    def test_declared_spec_is_hashed_and_artifacts_are_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "spec.json"
            spec.write_text(
                json.dumps(
                    {
                        "name": "case",
                        "friendly_name": "case",
                        "description": "",
                        "parts": [{"ref": "R1", "lcsc": "C25804", "x": 100, "y": 100}],
                        "nets": [{"name": "MID", "pins": ["R1.1", "R1.2"]}],
                    }
                ),
                encoding="utf-8",
            )
            evidence = _write_evidence(Path(tmp), spec_path=str(spec))
            report = accept_evidence(evidence)
            ids = {c["id"]: c for c in report["checks"]}
            self.assertEqual(ids["spec_hash"]["status"], "pass")
            self.assertEqual(ids["manifest"]["status"], "pass")
            self.assertEqual(ids["netlist_designators"]["status"], "pass")
            # The stub netlist declares no nets, so membership must fail loudly
            # rather than pass on an empty read.
            self.assertEqual(ids["netlist_membership"]["status"], "fail")

    def test_tampered_artifact_fails_the_hash_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "spec.json"
            spec.write_text(
                json.dumps(
                    {
                        "name": "case",
                        "friendly_name": "case",
                        "description": "",
                        "parts": [{"ref": "R1", "lcsc": "C25804", "x": 100, "y": 100}],
                        "nets": [],
                    }
                ),
                encoding="utf-8",
            )
            evidence = _write_evidence(Path(tmp), tamper=True, spec_path=str(spec))
            report = accept_evidence(evidence)
            manifest = next(c for c in report["checks"] if c["id"] == "manifest")
            self.assertEqual(manifest["status"], "fail")
            self.assertIn("哈希不一致", manifest["detail"])

    def test_pipeline_evidence_still_uses_result_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp)
            (evidence / "result.json").write_text("{}", encoding="utf-8")
            report = accept_evidence(evidence)
            ids = {c["id"] for c in report["checks"]}
            self.assertIn("spec", ids)
            self.assertNotIn("result", ids)


if __name__ == "__main__":
    unittest.main()