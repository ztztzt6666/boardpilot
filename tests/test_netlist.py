"""Unit tests for the Protel netlist parser."""

from __future__ import annotations

import unittest

from boardpilot.netlist import parse_protel, pin_alias


class NetlistTests(unittest.TestCase):
    def test_parse_basic(self) -> None:
        text = (
            "PROTEL NETLIST 2.0\n"
            "[\nDESIGNATOR\nR1\n]\n"
            "(\nVCC \nR1-1 PART-1 Passive \nU1-8 PART-8 Passive \n)\n"
        )
        nets = parse_protel(text)
        self.assertEqual(nets["VCC"], {"R1.1", "U1.8"})

    def test_parse_ignores_component_metadata(self) -> None:
        text = (
            "[ DESIGNATOR R1 (SMT) ]\n"
            "(\nLED_A \nR1-2 PART-2 Input \nD1-1 PART-+ Passive \n)\n"
        )
        nets = parse_protel(text)
        self.assertEqual(nets["LED_A"], {"R1.2", "D1.1"})

    def test_pin_alias_maps_names_to_numbers(self) -> None:
        pins = {"U1": [{"pinNumber": "8", "pinName": "VCC"}]}
        alias = pin_alias(pins)
        self.assertEqual(alias["U1.VCC"], "U1.8")
        self.assertEqual(alias["U1.8"], "U1.8")


if __name__ == "__main__":
    unittest.main()
