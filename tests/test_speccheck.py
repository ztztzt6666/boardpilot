"""Offline tests for deterministic spec consistency checks."""

from __future__ import annotations

import unittest

from boardpilot.speccheck import check_spec_data, has_error


def _valid_spec() -> dict:
    return {
        "name": "demo",
        "parts": [{"ref": "R1", "lcsc": "C17408", "x": 300, "y": 300}],
        "nets": [
            {"name": "VCC", "kind": "power", "pins": ["R1.1"]},
            {"name": "NET1", "pins": ["R1.2", "R1.3"]},
        ],
        "no_connect": ["R1.4"],
    }


class SpecCheckTests(unittest.TestCase):
    def test_valid_minimal_spec_has_no_error(self) -> None:
        issues = check_spec_data(_valid_spec())
        self.assertFalse(has_error(issues), issues)

    def test_reports_duplicate_ref_unknown_pin_pin_short_and_no_connect_conflict(self) -> None:
        spec = _valid_spec()
        spec["parts"].append({"ref": "R1", "lcsc": "C17407", "x": 400, "y": 300})
        spec["nets"].append({"name": "GND", "kind": "ground", "pins": ["R9.1"]})
        spec["nets"][1]["pins"].append("R1.1")
        spec["no_connect"] = ["R1.2"]

        issues = check_spec_data(spec)
        codes = {item["code"] for item in issues}
        self.assertIn("DUPLICATE_REF", codes)
        self.assertIn("UNKNOWN_PART_PIN", codes)
        self.assertIn("PIN_MULTIPLE_NETS", codes)
        self.assertIn("NO_CONNECT_WIRED", codes)
        self.assertTrue(has_error(issues))

    def test_single_pin_signal_is_warning_not_error(self) -> None:
        spec = _valid_spec()
        spec["nets"].append({"name": "TEST", "pins": ["R1.5"]})

        issues = check_spec_data(spec)
        floating = next(item for item in issues if item["code"] == "FLOATING_SIGNAL_PIN")
        self.assertEqual(floating["severity"], "warning")
        self.assertFalse(has_error(issues))

    def test_overlapping_part_coordinates_are_reported(self) -> None:
        spec = _valid_spec()
        spec["parts"].append({"ref": "R2", "lcsc": "C17407", "x": 300, "y": 300})

        issues = check_spec_data(spec)
        codes = {item["code"] for item in issues}
        self.assertIn("PART_OVERLAP", codes)
        self.assertTrue(has_error(issues))

    def test_invalid_net_kind_and_board_size_are_errors(self) -> None:
        spec = _valid_spec()
        spec["pcb"] = True
        spec["board_width"] = -1
        spec["board_height"] = 1000
        spec["nets"][0]["kind"] = "analog"

        issues = check_spec_data(spec)
        codes = {item["code"] for item in issues}
        self.assertIn("INVALID_NET_KIND", codes)
        self.assertIn("INVALID_BOARD_SIZE", codes)
        self.assertTrue(has_error(issues))

    def test_connector_kinds_accepts_known_refs_and_kinds(self) -> None:
        spec = _valid_spec()
        spec["pcb"] = True
        spec["board_width"] = 1000
        spec["board_height"] = 800
        spec["mechanical"] = {
            "enclosure_inner_width_mm": 80,
            "enclosure_inner_height_mm": 60,
            "connector_kinds": {"R1": "lead"},
        }
        self.assertFalse(has_error(check_spec_data(spec)))

    def test_connector_kinds_rejects_bad_kind_and_unknown_ref(self) -> None:
        spec = _valid_spec()
        spec["pcb"] = True
        spec["board_width"] = 1000
        spec["board_height"] = 800
        spec["mechanical"] = {
            "enclosure_inner_width_mm": 80,
            "enclosure_inner_height_mm": 60,
            "connector_kinds": {"R1": "slot", "R9": "lead", "R1x": "unknown"},
        }
        spec["mechanical"]["connector_kinds"]["R1"] = "cavity"

        issues = check_spec_data(spec)
        codes = {item["code"] for item in issues}
        self.assertIn("INVALID_CONNECTOR_KIND", codes)
        self.assertIn("UNKNOWN_CONNECTOR_KIND_REF", codes)
        self.assertTrue(has_error(issues))


if __name__ == "__main__":
    unittest.main()
