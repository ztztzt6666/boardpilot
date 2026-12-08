"""Offline tests for the BoardPilot evidence scorecard."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from boardpilot.cli import main
from boardpilot.review import score_evidence


def _write_result(
    evidence_dir: Path,
    missing_artifact: bool = False,
    dfm_available: bool = True,
    dfm_ok: bool = True,
) -> None:
    artifacts = {
        "netlist": "demo.net",
        "bom": "demo_bom.csv",
        "png": "demo_schematic.png",
        "eprj3": "demo_eprj3.zip",
        "gerber": "demo_gerber.zip",
        "pnp": "demo_pnp.csv",
        "pcb_pdf": "demo_pcb.pdf",
    }
    if not missing_artifact:
        for name in artifacts.values():
            target = evidence_dir / name
            if name.endswith("_eprj3.zip"):
                project = {
                    "name": "Demo Project",
                    "owner_uuid": "0123456789abcdef0123456789abcdef",
                    "creator_uuid": "0123456789abcdef0123456789abcdef",
                    "boards": [],
                }
                with zipfile.ZipFile(target, "w") as archive:
                    archive.writestr(
                        "Demo Project/Demo Project.eprj3",
                        json.dumps(project, ensure_ascii=False),
                    )
            else:
                target.write_bytes(b"demo")

    checks = {
        "netlist_saved": True,
        "bom_saved": True,
        "png_saved": True,
        "eprj3_saved": True,
        "sch_drc_no_error": True,
        "pcb_created": True,
        "pcb_imported": True,
        "pcb_outline": True,
        "pcb_drc_no_error": True,
        "gerber_saved": True,
        "pnp_saved": True,
        "pcb_pdf_saved": True,
    }
    if dfm_available:
        checks["dfm_no_issue"] = dfm_ok
    result = {
        "case": "demo",
        "cli": "lceda-pro.exe",
        "spec": "cases/demo/spec.json",
        "duration_s": 1.2,
        "steps": {
            "pcb_create": {"pcbUuid": "uuid", "imported": True, "outline": True},
            "pcb_export": {
                "dfmAvailability": {"available": dfm_available},
                "drc": {"state": "passed", "totalCount": 0},
                "dfm": {"issues": [] if dfm_ok else ["DFM issue"]},
            },
        },
        "checks": checks,
        "evidence": artifacts,
    }
    (evidence_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )


class ReviewScorecardTests(unittest.TestCase):
    def test_complete_pcb_evidence_passes_without_matrix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir)
            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "pass")
        self.assertEqual(report["summary"]["fail"], 0)
        self.assertGreaterEqual(report["summary"]["warn"], 1)

    def test_review_cli_writes_scorecard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir)
            out_path = evidence_dir / "review.json"

            code = main(["review", str(evidence_dir), "--out", str(out_path)])
            saved = json.loads(out_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertEqual(saved["summary"]["readiness"], "pass")
        self.assertEqual(saved["summary"]["fail"], 0)

    def test_missing_artifact_is_a_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir, missing_artifact=True)
            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "needs-work")
        self.assertTrue(any("网表" in item for item in report["summary"]["failed"]))

    def test_unavailable_dfm_is_warning_not_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir, dfm_available=False)
            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "pass")
        self.assertEqual(report["summary"]["fail"], 0)
        dfm_item = next(
            item for category in report["categories"] if category["id"] == "checks"
            for item in category["items"] if "DFM" in item["title"]
        )
        self.assertEqual(dfm_item["status"], "warn")

    def test_dfm_failure_is_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir, dfm_ok=False)
            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "needs-work")
        self.assertTrue(any("DFM" in item for item in report["summary"]["failed"]))

    def test_malformed_project_descriptor_is_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir)
            archive = evidence_dir / "demo_eprj3.zip"
            with zipfile.ZipFile(archive, "w") as bad:
                bad.writestr("Demo Project/Demo Project.eprj3", "{}")
            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "needs-work")
        self.assertTrue(any("owner_uuid" in item for item in report["summary"]["failed"]))

    def test_unsafe_archive_member_is_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir)
            archive = evidence_dir / "demo_eprj3.zip"
            with zipfile.ZipFile(archive, "w") as bad:
                bad.writestr("../evil.eprj3", "{}")
            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "needs-work")
        self.assertTrue(any("归档" in item for item in report["summary"]["failed"]))

    def test_feedback_diagnostic_mismatch_is_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = Path(tmp)
            _write_result(evidence_dir)
            result_path = evidence_dir / "result.json"
            result = json.loads(result_path.read_text(encoding="utf-8"))
            result["diagnostics"] = [
                {
                    "source": "pcb-drc",
                    "severity": "error",
                    "rule": "PCB_SHORT",
                    "message": "short",
                    "designators": ["U1"],
                    "nets": [],
                }
            ]
            result_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            (evidence_dir / "feedback.json").write_text(
                json.dumps(
                    {
                        "status": "review",
                        "summary": {"errors": 1, "warnings": 0, "affected_designators": ["D1"], "affected_nets": []},
                        "diagnostics": [
                            {
                                "source": "dfm",
                                "severity": "warning",
                                "rule": "DFM_X",
                                "message": "dfm",
                                "designators": ["D1"],
                                "nets": [],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "needs-work")
        self.assertTrue(any("反馈" in item for item in report["summary"]["failed"]))

    def test_passed_matrix_record_without_evidence_is_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence_dir = root / "evidence"
            evidence_dir.mkdir()
            _write_result(evidence_dir)

            matrix_dir = root / "matrix"
            matrix_dir.mkdir()
            (matrix_dir / "matrix.json").write_text(
                json.dumps(
                    {
                        "models": {
                            "reference": {"case": {"status": "passed"}},
                            "glm": {"case": {"status": "passed", "evidence": "missing/result.json"}},
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            report = score_evidence(evidence_dir, matrix_dir=matrix_dir)

        self.assertEqual(report["summary"]["readiness"], "needs-work")
        self.assertTrue(any("模型实测证据" in item for item in report["summary"]["failed"]))

    def test_spec_hash_mismatch_is_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence_dir = root / "evidence"
            evidence_dir.mkdir()
            _write_result(evidence_dir)
            spec_path = root / "spec.json"
            spec_path.write_text('{"current": true}', encoding="utf-8")
            result_path = evidence_dir / "result.json"
            result = json.loads(result_path.read_text(encoding="utf-8"))
            result["spec"] = str(spec_path)
            result["spec_sha256"] = hashlib.sha256(b'{"old": true}').hexdigest()
            result_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")

            report = score_evidence(evidence_dir)

        self.assertEqual(report["summary"]["readiness"], "needs-work")
        self.assertTrue(any("spec 哈希" in item for item in report["summary"]["failed"]))

    def test_matrix_counts_non_reference_passed_provider(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence_dir = root / "evidence"
            evidence_dir.mkdir()
            _write_result(evidence_dir)

            matrix_dir = root / "matrix"
            matrix_dir.mkdir()
            (matrix_dir / "matrix.json").write_text(
                json.dumps(
                    {
                        "models": {
                            "reference": {"case": {"status": "passed"}},
                            "glm": {"case": {"status": "passed", "evidence": "evidence/result.json"}},
                            "doubao": {"case": {"status": "skipped"}},
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (matrix_dir / "evidence").mkdir()
            (matrix_dir / "evidence" / "result.json").write_text("{}", encoding="utf-8")
            report = score_evidence(evidence_dir, matrix_dir=matrix_dir, require_model=True)

        self.assertEqual(report["summary"]["readiness"], "pass")
        model_item = next(
            item for category in report["categories"] if category["id"] == "models"
            for item in category["items"]
        )
        self.assertEqual(model_item["status"], "pass")
        self.assertIn("glm", model_item["detail"])


if __name__ == "__main__":
    unittest.main()
