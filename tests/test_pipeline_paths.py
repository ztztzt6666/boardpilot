"""Tests for pipeline evidence path portability helpers."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.pipeline import ROOT, DesignSpec, _repo_display_path


class PipelinePathTests(unittest.TestCase):
    def test_repo_path_is_displayed_relative(self) -> None:
        self.assertEqual(_repo_display_path(ROOT / "README.md"), "README.md")

    def test_outside_repo_keeps_absolute_display_path(self) -> None:
        outside = Path(tempfile.gettempdir()) / "boardpilot-outside" / "result.json"
        self.assertEqual(_repo_display_path(outside), outside.resolve().as_posix())

    def test_design_spec_defaults_contain_margin_to_dataclass_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / "spec.json"
            spec_path.write_text(
                json.dumps(
                    {
                        "name": "demo",
                        "parts": [{"ref": "R1", "lcsc": "C17408", "x": 100, "y": 100}],
                        "nets": [{"name": "N1", "pins": ["R1.1", "R1.2"]}],
                    }
                ),
                encoding="utf-8",
            )
            spec = DesignSpec.load(spec_path)
            self.assertEqual(spec.contain_margin, DesignSpec.__dataclass_fields__["contain_margin"].default)


if __name__ == "__main__":
    unittest.main()
