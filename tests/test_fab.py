"""Unit tests for Gerber and Pick&Place inspection."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from boardpilot.fab import inspect_gerber, inspect_pnp


class FabTests(unittest.TestCase):
    def test_gerber_layers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gerber.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for name in (
                    "Gerber_TopLayer.GTL",
                    "Gerber_BottomLayer.GBL",
                    "Gerber_TopSilkscreenLayer.GTO",
                    "Gerber_BottomSilkscreenLayer.GBO",
                    "Gerber_TopSolderMaskLayer.GTS",
                    "Gerber_BottomSolderMaskLayer.GBS",
                    "Gerber_BoardOutlineLayer.GKO",
                    "Drill_PTH_Through.DRL",
                ):
                    archive.writestr(name, "x")
            info = inspect_gerber(path)
            self.assertTrue(info["ok"])
            self.assertEqual(info["missing"], [])

    def test_gerber_missing_layer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gerber.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("Gerber_TopLayer.GTL", "x")
            info = inspect_gerber(path)
            self.assertFalse(info["ok"])
            self.assertIn("board_outline", info["missing"])

    def test_pnp_utf16(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pnp.csv"
            text = (
                "Designator\tDevice\tMid X\tMid Y\n"
                '"R1"\t"R0603"\t"1.0mm"\t"2.0mm"\n'
                '"U1"\t"NE555"\t"3.0mm"\t"4.0mm"\n'
            )
            path.write_bytes(text.encode("utf-16"))
            info = inspect_pnp(path)
            self.assertTrue(info["ok"])
            self.assertEqual(info["designators"], ["R1", "U1"])
            self.assertEqual(info["encoding"], "utf-16le")


if __name__ == "__main__":
    unittest.main()
