"""Unit tests for constraint lock and ECO analysis."""

from __future__ import annotations

import unittest

from boardpilot.constraints import check_lock, create_lock, diff_specs
from boardpilot.pipeline import DesignSpec, Net, Part


def make_spec(r2_lcsc: str = "C17407", u1_lcsc: str = "C504549") -> DesignSpec:
    return DesignSpec(
        name="demo",
        friendly_name="Demo",
        description="",
        parts=[
            Part(ref="U1", lcsc=u1_lcsc, x=100, y=100),
            Part(ref="R1", lcsc="C25804", x=200, y=100),
            Part(ref="R2", lcsc=r2_lcsc, x=300, y=100),
        ],
        nets=[
            Net(name="VCC", pins=["U1.8", "R1.1"], kind="power"),
            Net(name="OUT", pins=["U1.3", "R2.1"]),
        ],
        board_width=1000,
        board_height=800,
    )


class ConstraintTests(unittest.TestCase):
    def test_unchanged_spec_keeps_lock(self) -> None:
        spec = make_spec()
        lock = create_lock(spec, mutable_parts=["R2"])
        self.assertEqual(check_lock(lock, spec), [])

    def test_locked_part_change_is_rejected(self) -> None:
        lock = create_lock(make_spec(), mutable_parts=["R2"])
        changed = make_spec(u1_lcsc="C2859604")
        violations = check_lock(lock, changed)
        self.assertTrue(any("U1" in item for item in violations))

    def test_mutable_part_change_is_allowed(self) -> None:
        lock = create_lock(make_spec(), mutable_parts=["R2"])
        changed = make_spec(r2_lcsc="C17673")
        self.assertEqual(check_lock(lock, changed), [])

    def test_locked_net_change_is_rejected(self) -> None:
        lock = create_lock(make_spec())
        changed = make_spec()
        changed.nets[0].pins.append("R2.2")
        violations = check_lock(lock, changed)
        self.assertTrue(any("VCC" in item for item in violations))

    def test_mutable_net_change_is_allowed(self) -> None:
        lock = create_lock(make_spec(), mutable_nets=["VCC"])
        changed = make_spec()
        changed.nets[0].pins.append("R2.2")
        self.assertEqual(check_lock(lock, changed), [])

    def test_diff_reports_impacted_parts_and_checks(self) -> None:
        diff = diff_specs(make_spec(), make_spec(r2_lcsc="C17673"))
        self.assertEqual(diff["parts"]["changed"], ["R2"])
        self.assertIn("R2", diff["impacted_parts"])
        self.assertEqual(diff["recheck"], ["ERC", "DRC", "DFM"])

    def test_removed_part_is_in_impact_scope(self) -> None:
        base = make_spec()
        changed = make_spec()
        changed.parts = [part for part in changed.parts if part.ref != "R2"]
        changed.nets = [net for net in changed.nets if net.name != "OUT"]
        diff = diff_specs(base, changed)
        self.assertEqual(diff["parts"]["removed"], ["R2"])
        self.assertIn("R2", diff["impacted_parts"])
        self.assertIn("DRC", diff["recheck"])

    def test_board_size_change_is_rejected(self) -> None:
        lock = create_lock(make_spec())
        changed = make_spec()
        changed.board_width = 1200
        violations = check_lock(lock, changed)
        self.assertTrue(any("板宽" in item for item in violations))


if __name__ == "__main__":
    unittest.main()
