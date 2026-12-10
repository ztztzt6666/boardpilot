"""Tests that a failed pipeline run still leaves an auditable result.json."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.eda import EdaError
from boardpilot.pipeline import Pipeline


class FakeFailingCLI:
    def __init__(self) -> None:
        self.executable = "test-cli"
        self.closed: str | None = None

    def version(self) -> str:
        return "test-cli"

    def open(self, project: str | None = None, headless: bool = True) -> str:
        return "session-1"

    def invoke(self, session: str, code: str, args=None, timeout_ms: int = 180_000):
        raise EdaError("simulated EDA failure")

    def close(self, session: str) -> None:
        self.closed = session


class FakeRecordingCLI:
    def __init__(self) -> None:
        self.executable = "test-cli"
        self.open_calls = 0
        self.closed: str | None = None

    def version(self) -> str:
        return "test-cli"

    def open(self, project: str | None = None, headless: bool = True) -> str:
        self.open_calls += 1
        return "session-1"

    def invoke(self, session: str, code: str, args=None, timeout_ms: int = 180_000):
        raise AssertionError("预检失败时不应打开 EDA 会话")

    def close(self, session: str) -> None:
        self.closed = session


class PipelineFailureTests(unittest.TestCase):
    def test_failed_run_writes_result_evidence(self) -> None:
        spec_data = {
            "name": "failure_demo",
            "friendly_name": "Failure Demo",
            "description": "test",
            "parts": [{"ref": "R1", "lcsc": "C17408", "x": 300, "y": 300}],
            "nets": [
                {"name": "VCC", "kind": "power", "pins": ["R1.1"]},
                {"name": "NET1", "pins": ["R1.2"]},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec_path = root / "spec.json"
            evidence_dir = root / "evidence"
            spec_path.write_text(json.dumps(spec_data), encoding="utf-8")

            fake = FakeFailingCLI()
            with self.assertRaises(EdaError):
                Pipeline(cli=fake).run(spec_path, evidence_dir)

            result = json.loads((evidence_dir / "result.json").read_text(encoding="utf-8"))
            self.assertFalse(result["ok"])
            self.assertEqual(result["error_type"], "EdaError")
            self.assertIn("simulated EDA failure", result["error"])
            # str(exc) alone does not say where it broke; the last frame is the
            # raising site (here the fake CLI's invoke, not the caller).
            self.assertRegex(result["error_frame"], r"^test_pipeline_failure\.py:\d+ in invoke$")
            self.assertEqual(result["session"], "session-1")
            self.assertIsNotNone(result["duration_s"])
            self.assertEqual(fake.closed, "session-1")

    def test_invalid_spec_writes_result_without_opening_session(self) -> None:
        spec_data = {
            "name": "invalid_demo",
            "friendly_name": "Invalid Demo",
            "description": "test",
            "parts": [
                {"ref": "R1", "lcsc": "C17408", "x": 300, "y": 300},
                {"ref": "R1", "lcsc": "C17408", "x": 500, "y": 300},
            ],
            "nets": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec_path = root / "spec.json"
            evidence_dir = root / "evidence"
            spec_path.write_text(json.dumps(spec_data), encoding="utf-8")

            fake = FakeRecordingCLI()
            with self.assertRaises(Exception):
                Pipeline(cli=fake).run(spec_path, evidence_dir)

            result = json.loads((evidence_dir / "result.json").read_text(encoding="utf-8"))
            self.assertFalse(result["ok"])
            self.assertEqual(result["session"], None)
            self.assertEqual(fake.open_calls, 0)
            self.assertTrue(any(item["code"] == "DUPLICATE_REF" for item in result["spec_check"]))
            self.assertIsNotNone(result["spec_sha256"])


if __name__ == "__main__":
    unittest.main()
