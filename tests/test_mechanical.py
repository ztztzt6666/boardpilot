"""Mechanical pre-flight tests: enclosure, holes and connector keepout."""

from __future__ import annotations

import unittest

from boardpilot.mechanical import check_mechanical, evaluate_board_advice, mechanical_report, mounting_holes_mil
from boardpilot.speccheck import check_spec_data


def _spec(**mechanical):
    return {
        "name": "mechanical-demo",
        "pcb": True,
        "board_width": 1000,  # 25.4 mm
        "board_height": 800,  # 20.32 mm
        "parts": [{"ref": "R1", "lcsc": "C1", "x": 100, "y": 100}],
        "nets": [{"name": "N1", "pins": ["R1.1", "R1.2"]}],
        "mechanical": mechanical,
    }


class MechanicalTests(unittest.TestCase):
    def test_no_block_is_ignored(self):
        data = _spec()
        data.pop("mechanical")
        self.assertEqual(check_mechanical(data), [])

    def test_fitting_enclosure_with_holes_passes(self):
        data = _spec(
            enclosure_inner_width_mm=30,
            enclosure_inner_height_mm=25,
            edge_clearance_mm=1,
            mounting_holes=[
                {"x_mm": 4, "y_mm": 4, "diameter_mm": 3},
                {"x_mm": 21.4, "y_mm": 4, "diameter_mm": 3},
                {"x_mm": 4, "y_mm": 16.32, "diameter_mm": 3},
                {"x_mm": 21.4, "y_mm": 16.32, "diameter_mm": 3},
            ],
            connector_keepout={"side": "left", "depth_mm": 8},
        )
        self.assertEqual([item for item in check_mechanical(data) if item["severity"] == "error"], [])
        self.assertTrue(mechanical_report(data)["fit"])

    def test_board_exceeds_enclosure(self):
        data = _spec(enclosure_inner_width_mm=26, enclosure_inner_height_mm=21, edge_clearance_mm=1)
        codes = [item["code"] for item in check_mechanical(data)]
        self.assertIn("BOARD_EXCEEDS_ENCLOSURE", codes)

    def test_mounting_hole_outside_board(self):
        data = _spec(
            enclosure_inner_width_mm=30,
            enclosure_inner_height_mm=25,
            mounting_holes=[{"x_mm": 1, "y_mm": 4, "diameter_mm": 3}],
        )
        codes = [item["code"] for item in check_mechanical(data)]
        self.assertIn("HOLE_OUTSIDE_BOARD", codes)

    def test_overlapping_holes(self):
        data = _spec(
            enclosure_inner_width_mm=30,
            enclosure_inner_height_mm=25,
            mounting_holes=[
                {"x_mm": 4, "y_mm": 4, "diameter_mm": 3},
                {"x_mm": 5, "y_mm": 4, "diameter_mm": 3},
            ],
        )
        codes = [item["code"] for item in check_mechanical(data)]
        self.assertIn("HOLE_OVERLAP", codes)

    def test_connector_keepout_exceeds_board(self):
        data = _spec(
            enclosure_inner_width_mm=30,
            enclosure_inner_height_mm=25,
            connector_keepout={"side": "left", "depth_mm": 30},
        )
        codes = [item["code"] for item in check_mechanical(data)]
        self.assertIn("KEEPOUT_EXCEEDS_BOARD", codes)

    def test_invalid_keepout_side(self):
        data = _spec(
            enclosure_inner_width_mm=30,
            enclosure_inner_height_mm=25,
            connector_keepout={"side": "middle", "depth_mm": 8},
        )
        codes = [item["code"] for item in check_mechanical(data)]
        self.assertIn("INVALID_KEEPOUT_SIDE", codes)

    def test_speccheck_includes_mechanical_errors(self):
        data = _spec(enclosure_inner_width_mm=20, enclosure_inner_height_mm=10)
        codes = [item["code"] for item in check_spec_data(data)]
        self.assertIn("BOARD_EXCEEDS_ENCLOSURE", codes)

    def test_report_marks_unconfigured(self):
        data = _spec()
        data.pop("mechanical")
        report = mechanical_report(data)
        self.assertFalse(report["configured"])
        self.assertIsNone(report["enclosure_mm"])
        self.assertTrue(report["fit"])

    def test_board_advice_fits_enclosure(self):
        verdict = evaluate_board_advice(
            {"min_width": 3400, "min_height": 1300},
            3400,
            1300,
            {"enclosure_inner_width_mm": 90, "enclosure_inner_height_mm": 60, "edge_clearance_mm": 1},
        )
        self.assertIsNotNone(verdict)
        self.assertTrue(verdict["fit"])
        self.assertAlmostEqual(verdict["required_inner_width_mm"], 88.36, places=2)
        self.assertAlmostEqual(verdict["required_inner_height_mm"], 35.02, places=2)

    def test_board_advice_reports_enclosure_shortfall(self):
        verdict = evaluate_board_advice(
            {"min_width": 3400, "min_height": 1300},
            3400,
            1300,
            {"enclosure_inner_width_mm": 80, "enclosure_inner_height_mm": 30, "edge_clearance_mm": 1},
        )
        self.assertFalse(verdict["fit"])
        self.assertAlmostEqual(verdict["shortfall_width_mm"], 8.36, places=2)
        self.assertAlmostEqual(verdict["shortfall_height_mm"], 5.02, places=2)

    def test_board_advice_without_mechanical_is_ignored(self):
        self.assertIsNone(evaluate_board_advice({"min_width": 3400, "min_height": 1300}, 3400, 1300, None))

    def test_mounting_holes_convert_mm_to_board_mil(self):
        holes = mounting_holes_mil(
            {"mounting_holes": [{"x_mm": 4, "y_mm": 4, "diameter_mm": 3.2}]}
        )
        self.assertEqual(len(holes), 1)
        self.assertAlmostEqual(holes[0]["x"], 157.48, places=2)
        self.assertAlmostEqual(holes[0]["y"], 157.48, places=2)
        self.assertAlmostEqual(holes[0]["diameter"], 125.984, places=3)

    def test_mounting_holes_ignore_invalid_entries(self):
        self.assertEqual(mounting_holes_mil(None), [])
        self.assertEqual(mounting_holes_mil({"mounting_holes": "bad"}), [])
        self.assertEqual(mounting_holes_mil({"mounting_holes": [{"x_mm": 1}]}), [])

    def test_no_advice_checks_current_board_against_enclosure(self):
        verdict = evaluate_board_advice(
            None,
            1000,
            800,
            {"enclosure_inner_width_mm": 30, "enclosure_inner_height_mm": 25, "edge_clearance_mm": 1},
        )
        self.assertTrue(verdict["fit"])


if __name__ == "__main__":
    unittest.main()
