"""Gerber 板框：层齐全不等于比例对，必须量出画出来的外形。"""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from boardpilot.acceptance import _check_gerber_outline
from boardpilot.fab import gerber_extents, gerber_outline_size

OUTLINE_MM = """G04 Layer: BoardOutlineLayer*
%FSLAX45Y45*%
%MOMM*%
X0Y0D02*
X2540000Y0D01*
X2540000Y2032000D01*
X0Y2032000D01*
X0Y0D01*
M02*
"""


def _zip(tmp: Path, text: str) -> Path:
    path = tmp / "board_gerber.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Gerber_TopLayer.GTL", "%FSLAX45Y45*%\n%MOMM*%\n")
        archive.writestr("Gerber_BoardOutlineLayer.GKO", text)
    return path


class GerberExtentsTests(unittest.TestCase):
    def test_metric_outline_is_measured_in_millimetres(self):
        info = gerber_extents(OUTLINE_MM)
        self.assertTrue(info["ok"], info)
        self.assertAlmostEqual(info["width_mm"], 25.4, places=3)
        self.assertAlmostEqual(info["height_mm"], 20.32, places=3)

    def test_inch_outline_is_converted(self):
        text = (
            "%FSLAX24Y24*%\n%MOIN*%\nX0Y0D02*\nX10000Y0D01*\nX10000Y8000D01*\n"
            "X0Y8000D01*\nX0Y0D01*\nM02*\n"
        )
        info = gerber_extents(text)
        self.assertAlmostEqual(info["width_mm"], 25.4, places=3)
        self.assertAlmostEqual(info["height_mm"], 20.32, places=3)

    def test_text_without_coordinates_reports_why(self):
        info = gerber_extents("G04 nothing here*\nM02*\n")
        self.assertFalse(info["ok"])
        self.assertIn("坐标", info["error"])


class GerberOutlineCheckTests(unittest.TestCase):
    def test_matching_frame_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _zip(root, OUTLINE_MM)
            self.assertEqual(gerber_outline_size(path)["points"], 5)
            items = _check_gerber_outline(path, {"board_width": 1000, "board_height": 800})
            self.assertEqual([item["status"] for item in items], ["pass"], items)

    def test_wrong_scale_fails_with_both_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _zip(root, OUTLINE_MM)
            items = _check_gerber_outline(path, {"board_width": 4000, "board_height": 2600})
            self.assertEqual(items[0]["status"], "fail")
            self.assertIn("25.40×20.32", items[0]["detail"])
            self.assertIn("101.60×66.04", items[0]["detail"])

    def test_spec_without_a_frame_is_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _zip(Path(tmp), OUTLINE_MM)
            items = _check_gerber_outline(path, {})
            self.assertEqual(items[0]["status"], "not_checked")


if __name__ == "__main__":
    unittest.main()