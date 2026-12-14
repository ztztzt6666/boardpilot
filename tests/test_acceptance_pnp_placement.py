"""PnP 坐标与本体盒必须互相咬合：两份文件由不同导出器写，谁也不是从谁推出来的。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.acceptance import _check_pnp_matches_placement

HEADER = (
    "Designator\tDevice\tFootprint\tMid X\tMid Y\tRef X\tRef Y\tPad X\tPad Y\t"
    "Pins\tLayer\tRotation\tSMD\tComment\tValue\tType\tSupplier\tDatasheet"
)


def _write_case(root: Path, mid_mm: float) -> dict:
    (root / "placement.json").write_text(
        json.dumps(
            {
                "schema": "boardpilot-placement-v1",
                "strategy": "shelf",
                "board": {"width": 1000, "height": 800, "edge": 150},
                "parts": [{"designator": "R1", "minX": 300, "maxX": 400, "minY": 300, "maxY": 400}],
            }
        ),
        encoding="utf-8",
    )
    row = (
        f'"R1"\t"0603WAF1002T5E"\t"R0603"\t"{mid_mm}mm"\t"8.89mm"\t"{mid_mm}mm"\t"8.89mm"\t'
        '"7.62mm"\t"8.89mm"\t"2"\t"T"\t"0"\t"Yes"\t"10k"\t"10k"\t""\t"LCSC"\t""'
    )
    (root / "pnp.csv").write_text(HEADER + "\n" + row + "\n", encoding="utf-8")
    return {"evidence": {"pnp": "pnp.csv", "placement": "placement.json"}}


class PnpPlacementCrossCheckTests(unittest.TestCase):
    def test_point_inside_its_body_box_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = _write_case(root, 8.89)  # 350 mil * 0.0254 = 8.89 mm
            items = _check_pnp_matches_placement(root, result)
            self.assertEqual([item["status"] for item in items], ["pass"], items)
            self.assertIn("1 个贴装点", items[0]["detail"])

    def test_point_outside_its_body_box_fails_and_names_the_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = _write_case(root, 20.0)
            items = _check_pnp_matches_placement(root, result)
            self.assertEqual(items[0]["status"], "fail")
            self.assertIn("R1", items[0]["detail"])

    def test_missing_placement_report_is_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = _write_case(root, 8.89)
            result["evidence"].pop("placement")
            items = _check_pnp_matches_placement(root, result)
            self.assertEqual(items[0]["status"], "not_checked")


if __name__ == "__main__":
    unittest.main()