"""Tests for independent placement-geometry checks."""

from __future__ import annotations

import unittest

from boardpilot.geometry import SCHEMA, check_placement_data


def _part(ref: str, min_x: float, max_x: float, min_y: float, max_y: float) -> dict:
    return {
        "designator": ref,
        "minX": min_x,
        "maxX": max_x,
        "minY": min_y,
        "maxY": max_y,
    }


def _data(*parts: dict) -> dict:
    return {"schema": SCHEMA, "parts": list(parts)}


class PlacementGeometryTests(unittest.TestCase):
    def test_valid_boxes_pass(self) -> None:
        report = check_placement_data(_data(_part("U1", 10, 40, 10, 40)), {"U1"}, 100, 100)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["overlaps"], 0)
        self.assertEqual(report["outside"], 0)

    def test_overlap_fails(self) -> None:
        report = check_placement_data(
            _data(_part("U1", 10, 40, 10, 40), _part("R1", 30, 60, 30, 60)),
            {"U1", "R1"},
            100,
            100,
        )
        self.assertFalse(report["ok"])
        self.assertTrue(any("重叠" in error for error in report["errors"]))
        self.assertGreaterEqual(report["overlaps"], 1)

    def test_zero_height_box_fails(self) -> None:
        report = check_placement_data(_data(_part("U1", 10, 40, 20, 20)), {"U1"}, 100, 100)
        self.assertFalse(report["ok"])
        self.assertTrue(any("零尺寸" in error or "盒宽/高" in error for error in report["errors"]))

    def test_outside_board_fails(self) -> None:
        report = check_placement_data(_data(_part("U1", -5, 20, 10, 30)), {"U1"}, 100, 100)
        self.assertFalse(report["ok"])
        self.assertTrue(any("超出板框" in error for error in report["errors"]))
        self.assertEqual(report["outside"], 1)

    def test_missing_and_duplicate_designators_fail(self) -> None:
        report = check_placement_data(
            _data(_part("U1", 10, 20, 10, 20), _part("U1", 30, 40, 30, 40)),
            {"U1", "R1"},
            100,
            100,
        )
        self.assertFalse(report["ok"])
        self.assertTrue(any("重复" in error for error in report["errors"]))
        self.assertTrue(any("缺少" in error for error in report["errors"]))

    def test_bad_schema_fails(self) -> None:
        report = check_placement_data({"parts": []}, {"U1"}, 100, 100)
        self.assertFalse(report["ok"])
        self.assertTrue(any("schema" in error for error in report["errors"]))


if __name__ == "__main__":
    unittest.main()
