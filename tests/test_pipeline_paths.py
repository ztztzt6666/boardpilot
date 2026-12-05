"""Tests for pipeline evidence path portability helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from boardpilot.pipeline import ROOT, _repo_display_path


class PipelinePathTests(unittest.TestCase):
    def test_repo_path_is_displayed_relative(self) -> None:
        self.assertEqual(_repo_display_path(ROOT / "README.md"), "README.md")

    def test_outside_repo_keeps_absolute_display_path(self) -> None:
        outside = Path(tempfile.gettempdir()) / "boardpilot-outside" / "result.json"
        self.assertEqual(_repo_display_path(outside), outside.resolve().as_posix())


if __name__ == "__main__":
    unittest.main()
