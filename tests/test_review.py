"""Offline tests for the BoardPilot evidence scorecard."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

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
            (evidence_dir / name).write_bytes(b"demo")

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
                            "glm": {"case": {"status": "passed"}},
                            "doubao": {"case": {"status": "skipped"}},
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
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
