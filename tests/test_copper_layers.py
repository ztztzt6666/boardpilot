"""铜层数：声明的层叠要能在导出的 Gerber 里数出来。"""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from boardpilot.acceptance import _check_copper_layers
from boardpilot.fab import gerber_copper_layers


def _zip(tmp: Path, names: list[str]) -> Path:
    path = tmp / "board_gerber.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "G04 placeholder*\nM02*\n")
    return path


class GerberCopperLayerTests(unittest.TestCase):
    def test_two_layer_archive_counts_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _zip(Path(tmp), ["Gerber_TopLayer.GTL", "Gerber_BottomLayer.GBL", "Board.GKO"])
            info = gerber_copper_layers(path)
            self.assertEqual(info["count"], 2)
            self.assertEqual(len(info["inner"]), 0)

    def test_inner_layers_are_counted_once_each(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _zip(
                Path(tmp),
                [
                    "Gerber_TopLayer.GTL",
                    "Gerber_BottomLayer.GBL",
                    "Gerber_InnerLayer1.G1",
                    "Gerber_InnerLayer2.G2",
                    "Gerber_BoardOutlineLayer.GKO",
                ],
            )
            info = gerber_copper_layers(path)
            self.assertEqual(info["count"], 4)
            self.assertEqual(len(info["inner"]), 2)

    def test_declared_stackup_must_match_the_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _zip(Path(tmp), ["Gerber_TopLayer.GTL", "Gerber_BottomLayer.GBL"])
            self.assertEqual(_check_copper_layers(path, {"layers": 2})[0]["status"], "pass")
            mismatch = _check_copper_layers(path, {"layers": 4})[0]
            self.assertEqual(mismatch["status"], "fail")
            self.assertIn("声明 4 层", mismatch["detail"])

    def test_missing_layers_field_means_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _zip(Path(tmp), ["Gerber_TopLayer.GTL", "Gerber_BottomLayer.GBL"])
            self.assertEqual(_check_copper_layers(path, {})[0]["status"], "pass")


if __name__ == "__main__":
    unittest.main()