"""Tests for the no-API-key Agent-host recorded matrix adapter."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.matrix import ROOT, ModelConfig, recorded_input_dir, run_matrix


class MatrixHostTests(unittest.TestCase):
    def test_recorded_input_dir_uses_configured_root(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        model = ModelConfig(name="custom", kind="host", response_root=str(tmp / "host"))
        self.assertEqual(recorded_input_dir(model), tmp / "host")

    def test_recorded_input_dir_defaults_to_evidence_matrix_host(self) -> None:
        model = ModelConfig(name="demo-host", kind="host")
        self.assertEqual(
            recorded_input_dir(model), ROOT / "evidence" / "matrix-host" / "demo-host"
        )

    def test_host_invalid_spec_is_classified_before_pipeline(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        input_dir = tmp / "inputs" / "03_voltage_divider"
        input_dir.mkdir(parents=True)
        invalid_spec = {
            "name": "bad",
            "friendly_name": "Bad",
            "description": "bad",
            "connectivity": "labels",
            "pcb": False,
            "parts": [
                {"ref": "R1", "lcsc": "C17408", "x": 300, "y": 300},
                {"ref": "R1", "lcsc": "C17408", "x": 500, "y": 300},
            ],
            "nets": [],
        }
        (input_dir / "response.txt").write_text(
            json.dumps(invalid_spec, ensure_ascii=False), encoding="utf-8"
        )
        models_path = tmp / "models.json"
        models_path.write_text(
            json.dumps(
                [
                    {
                        "name": "host-bad",
                        "kind": "host",
                        "model": "Demo Host Model",
                        "source": "Local Agent host",
                        "response_root": str(tmp / "inputs"),
                    }
                ]
            ),
            encoding="utf-8",
        )
        case = ROOT / "cases" / "03_voltage_divider" / "spec.json"

        report = run_matrix(models_path, [case], tmp / "out")

        info = report["models"]["host-bad"]["03_voltage_divider"]
        self.assertEqual(info["status"], "invalid-spec")
        self.assertTrue(any(issue["code"] == "DUPLICATE_REF" for issue in info["issues"]))
        self.assertFalse((tmp / "out" / "host-bad" / "03_voltage_divider" / "evidence").exists())

    def test_host_missing_recorded_response_is_skipped(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        models_path = tmp / "models.json"
        models_path.write_text(
            json.dumps(
                [
                    {
                        "name": "host-demo",
                        "kind": "host",
                        "model": "Demo Host Model",
                        "source": "Local Agent host",
                        "response_root": str(tmp / "inputs"),
                    }
                ]
            ),
            encoding="utf-8",
        )
        case = ROOT / "cases" / "03_voltage_divider" / "spec.json"

        report = run_matrix(models_path, [case], tmp / "out")

        info = report["models"]["host-demo"]["03_voltage_divider"]
        self.assertEqual(info["status"], "skipped")
        self.assertEqual(info["model"]["kind"], "host")
        self.assertTrue(info["model"]["recorded"])
        self.assertIsNone(info["usage"])


if __name__ == "__main__":
    unittest.main()
