"""Unit tests for Gerber and Pick&Place inspection."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from boardpilot.fab import inspect_gerber, inspect_pnp, pnp_within_board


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

    def test_pnp_inside_board(self) -> None:
        info = {"positions": [{"designator": "R1", "x_mm": 5.0, "y_mm": 5.0}]}
        self.assertTrue(pnp_within_board(info, 1000, 800))
        outside = {"positions": [{"designator": "R1", "x_mm": 40.0, "y_mm": 5.0}]}
        self.assertFalse(pnp_within_board(outside, 1000, 800))

    def test_pnp_accepts_fab_header_aliases(self) -> None:
        # Altium/KiCad and some fabs do not use the JLC header names.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pnp.csv"
            text = (
                "RefDes\tVal\tPosX\tPosY\n"
                '"R1"\t"10k"\t"1.5 mm"\t"2,5"\n'
                '"U1"\t"555"\t"3.0mm"\t"4.0mm"\n'
            )
            path.write_text(text, encoding="utf-8")
            info = inspect_pnp(path)
            self.assertTrue(info["ok"])
            self.assertEqual(info["designators"], ["R1", "U1"])
            self.assertEqual(info["columns"], {"designator": "RefDes", "x": "PosX", "y": "PosY"})
            self.assertEqual(info["positions"][0]["x_mm"], 1.5)
            self.assertEqual(info["positions"][0]["y_mm"], 2.5)

    def test_pnp_without_coordinates_is_not_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pnp.csv"
            path.write_text("Designator\tDevice\n\"R1\"\t\"R0603\"\n", encoding="utf-8")
            info = inspect_pnp(path)
            self.assertFalse(info["ok"])
            self.assertEqual(info["designators"], ["R1"])

    def test_pnp_counts_unparsable_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pnp.csv"
            text = (
                "Designator\tMid X\tMid Y\n"
                '"R1"\t"1.0mm"\t"2.0mm"\n'
                '"U1"\t"N/A"\t"4.0mm"\n'
            )
            path.write_text(text, encoding="utf-8")
            info = inspect_pnp(path)
            self.assertEqual(info["unparsed_rows"], 1)
            self.assertEqual(len(info["positions"]), 1)


if __name__ == "__main__":
    unittest.main()
