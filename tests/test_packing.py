"""Packing-floor tests: never recommend a board smaller than its parts."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from boardpilot.packing import apply_packing_floor, bbox_floor
from boardpilot.pipeline import placement_part_boxes

ROOT = Path(__file__).resolve().parents[1]


class PackingTests(unittest.TestCase):
    def test_area_envelope_and_max_part(self):
        parts = [
            {"minX": 0, "maxX": 1000, "minY": 0, "maxY": 200},
        ]
        floor = bbox_floor(parts, 10, 500, 400)
        self.assertEqual(floor["min_width"], 1100)
        self.assertEqual(floor["min_height"], 500)
        self.assertEqual(floor["method"], "bbox_area_envelope")

    def test_apply_raises_undersized_advice(self):
        advice = {"min_width": 800, "min_height": 300, "note": "heuristic"}
        result = apply_packing_floor(
            advice,
            [{"minX": 0, "maxX": 1000, "minY": 0, "maxY": 200}],
            10,
            500,
            400,
        )
        self.assertEqual(result["min_width"], 1100)
        self.assertEqual(result["min_height"], 500)
        self.assertTrue(result["floor_applied"])
        self.assertIn("物理下界", result["note"])

    def test_apply_keeps_sufficient_advice(self):
        advice = {"min_width": 1200, "min_height": 500, "note": "heuristic"}
        result = apply_packing_floor(
            advice,
            [{"minX": 0, "maxX": 1000, "minY": 0, "maxY": 200}],
            10,
            500,
            400,
        )
        self.assertEqual(result["min_width"], 1200)
        self.assertEqual(result["min_height"], 500)
        self.assertFalse(result["floor_applied"])
        self.assertIn("packing_floor", result)

    def test_part_boxes_reads_both_placement_shapes(self):
        """`body.parts` (current) and `parts` (older evidence) must agree."""
        flat = [{"designator": "U1", "minX": 0}]
        self.assertEqual(placement_part_boxes({"parts": flat}), flat)
        self.assertEqual(placement_part_boxes({"body": {"parts": flat}}), flat)
        self.assertEqual(placement_part_boxes(None), [])
        self.assertEqual(placement_part_boxes({"body": {"parts": []}, "parts": flat}), flat)

    def test_no_parts_returns_none(self):
        self.assertIsNone(bbox_floor([], 10, 500, 400))
        advice = {"min_width": 100, "min_height": 100}
        result = apply_packing_floor(advice, [], 10, 500, 400)
        self.assertEqual(result, advice)
        self.assertNotIn("packing_floor", result)

    def test_case_04_floor_is_below_verified_advice(self):
        result = json.loads((ROOT / "evidence" / "autocorrect-04" / "result.json").read_text(encoding="utf-8"))
        parts = placement_part_boxes(result["steps"]["pcb_auto"]["placement"])
        floor = bbox_floor(parts, 150, 3400, 2600)
        self.assertIsNotNone(floor)
        self.assertLessEqual(floor["min_width"], 3400)
        self.assertLessEqual(floor["min_height"], 2600)

    def test_case_04_floor_rejects_pad_only_1300_height(self):
        # The old pad-only metric called 3400x1300 "verified"; the body-area
        # envelope now puts the conservative floor above 1300, so that old
        # claim has to be revalidated instead of quoted as a guarantee.
        result = json.loads((ROOT / "evidence" / "autocorrect-04" / "result.json").read_text(encoding="utf-8"))
        parts = placement_part_boxes(result["steps"]["pcb_auto"]["placement"])
        floor = bbox_floor(parts, 150, 3400, 1300)
        self.assertIsNotNone(floor)
        self.assertGreater(floor["min_height"], 1300)


if __name__ == "__main__":
    unittest.main()
