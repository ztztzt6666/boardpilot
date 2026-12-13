"""Offline tests for the schematic label-collision check."""

from __future__ import annotations

import json
import unittest
from dataclasses import dataclass
from pathlib import Path

from boardpilot.schcheck import CLEARANCE, describe, label_collisions, resolve_pin


@dataclass
class FakeNet:
    name: str
    pins: list[str]


def _pins(pairs):
    """pairs: {ref: [(pinNumber, x, y), ...]}"""
    return {
        ref: [{"pinNumber": num, "pinName": num, "x": x, "y": y, "side": "right"} for num, x, y in items]
        for ref, items in pairs.items()
    }


class LabelCollisionTests(unittest.TestCase):
    def test_two_parts_on_different_nets_at_40_units_collide(self):
        pins = _pins({"C1": [("1", 0, 0), ("2", 40, 0)], "Y1": [("1", 80, 0)]})
        nets = [FakeNet("SIG", ["C1.1"]), FakeNet("GND", ["C1.2"]), FakeNet("OSC", ["Y1.1"])]
        found = label_collisions(nets, pins)
        self.assertTrue(found)
        pair = {(row["a"], row["b"]) for row in found}
        self.assertIn(("C1.2", "Y1.1"), pair)

    def test_sixty_units_apart_is_clean(self):
        pins = _pins({"C1": [("1", 0, 0), ("2", 40, 0)], "Y1": [("1", 100, 0)]})
        nets = [FakeNet("SIG", ["C1.1"]), FakeNet("GND", ["C1.2"]), FakeNet("OSC", ["Y1.1"])]
        self.assertEqual(label_collisions(nets, pins), [])

    def test_same_net_pins_may_coincide(self):
        pins = _pins({"J1": [("1", 0, 0)], "J2": [("1", 0, 0)]})
        nets = [FakeNet("VBUS", ["J1.1", "J2.1"])]
        self.assertEqual(label_collisions(nets, pins), [])

    def test_no_connect_cross_has_smaller_clearance(self):
        pins = _pins({"R1": [("2", 0, 0)], "SW1": [("2", 30, 0)]})
        nets = [FakeNet("V3V3", ["R1.2"])]
        self.assertEqual(label_collisions(nets, pins, ["SW1.2"]), [])

        pins = _pins({"R1": [("2", 0, 0)], "SW1": [("2", 18, 0)]})
        found = label_collisions(nets, pins, ["SW1.2"])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["b_net"], "NC")

    def test_missing_pin_is_reported_not_ignored(self):
        pins = _pins({"R1": [("1", 0, 0), ("2", 40, 0)]})
        found = label_collisions([FakeNet("SIG", ["R1.9"])], pins)
        self.assertEqual(len(found), 1)
        self.assertIn("error", found[0])

    def test_resolve_pin_matches_name_or_number(self):
        pins = _pins({"U2": [("2", 0, 0)]})
        pins["U2"][0]["pinName"] = "VOUT"
        self.assertIsNotNone(resolve_pin(pins, "U2", "2"))
        self.assertIsNotNone(resolve_pin(pins, "U2", "VOUT"))
        self.assertIsNone(resolve_pin(pins, "U2", "3"))

    def test_exclude_skips_library_pins(self):
        pins = _pins({"J1": [("B8", 0, 0)], "R5": [("1", 30, 0)]})
        nets = [FakeNet("CC1", ["R5.1"])]
        self.assertEqual(len(label_collisions(nets, pins, ["J1.B8"])), 0)
        self.assertEqual(len(label_collisions(nets, pins, ["J1.B8"], exclude=["J1"])), 0)

    def test_describe_is_short_and_specific(self):
        text = describe(
            [
                {"a": "U2.2", "a_net": "V3V3", "b": "C3.2", "b_net": "GND", "distance": 25.0, "limit": 45.0},
            ]
        )
        self.assertIn("U2.2", text)
        self.assertIn("C3.2", text)
        self.assertLessEqual(len(text), 120)

    def test_thresholds_are_documented_numbers(self):
        self.assertEqual(CLEARANCE["label"], 45.0)
        self.assertEqual(CLEARANCE["no_connect"], 25.0)


class RealCaseLayoutsTests(unittest.TestCase):
    """Every shipped case must pass the same gate the pipeline now runs."""

    ROOT = Path(__file__).resolve().parents[1]

    def test_shipped_cases_have_no_label_collisions(self):
        checked = 0
        for case_dir in sorted((self.ROOT / "cases").iterdir()):
            spec_path = case_dir / "spec.json"
            evidence = self.ROOT / "evidence" / case_dir.name / "result.json"
            if not spec_path.exists() or not evidence.exists():
                continue
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            result = json.loads(evidence.read_text(encoding="utf-8"))
            pins = (result.get("steps") or {}).get("pins")
            if not pins:
                continue
            nets = [FakeNet(n["name"], n["pins"]) for n in spec["nets"]]
            found = label_collisions(
                nets,
                pins,
                spec.get("no_connect", []),
                stub=float(spec.get("label_stub", 0)),
            )
            self.assertEqual(found, [], f"{case_dir.name}: {describe(found)}")
            checked += 1
        self.assertGreaterEqual(checked, 5, "expected the shipped cases to be present")


if __name__ == "__main__":
    unittest.main()
