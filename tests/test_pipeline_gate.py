"""The gate that turns a run red.

Every green claim in the evidence directory comes from ``Pipeline._checks``.
If that function silently stops failing on bad geometry, the whole evidence
chain is worthless no matter how many EDA runs were made.  These tests feed it
synthetic step payloads and assert each gate actually flips to False.
"""

from __future__ import annotations

import unittest

from boardpilot.netlist import parse_designator_list, parse_protel
from boardpilot.pipeline import DesignSpec, Net, Part, Pipeline

NETLIST = """\
PROTEL NETLIST 2.0
[
DESIGNATOR
R1
FOOTPRINT
R0805
]
[
DESIGNATOR
U10
FOOTPRINT
SOP8
]
(
A 
R1-1 R0805-1 Passive 
U10-3 SOP8-3 Passive 
)
"""


def make_spec(**overrides) -> DesignSpec:
    spec = DesignSpec(
        name="gate",
        friendly_name="gate",
        description="",
        parts=[Part(ref="R1", lcsc="C1", x=10, y=10), Part(ref="U1", lcsc="C2", x=50, y=50)],
        nets=[Net(name="A", pins=["R1.1", "U1.3"])],
        pcb=True,
        pcb_auto=True,
        pcb_placement="autocorrect",
    )
    for key, value in overrides.items():
        setattr(spec, key, value)
    return spec


def good_parts():
    return [
        {"designator": "R1", "minX": 0, "maxX": 10, "minY": 0, "maxY": 10},
        {"designator": "U1", "minX": 20, "maxX": 40, "minY": 0, "maxY": 20},
    ]


def run_checks(spec: DesignSpec, steps: dict, copied: dict | None = None) -> dict:
    copied = copied or {
        "netlist": "a.net",
        "bom": "a_bom.csv",
        "png": "a.png",
        "eprj3": "a_eprj3.zip",
        "gerber": "a_gerber.zip",
        "pnp": "a_pnp.csv",
        "pcb_pdf": "a.pdf",
    }
    return Pipeline._checks(spec, NETLIST, copied, steps, {})


def base_steps(placement: dict, **pcb_auto) -> dict:
    pcb_auto = {"placement": placement, **pcb_auto}
    return {
        "drc": {"errorCount": 0},
        "pcb_create": {"pcbUuid": "x", "imported": True, "outline": "y"},
        "pcb_auto": pcb_auto,
        "pcb_export": {"drc": {"state": "passed", "totalCount": 0}},
    }


class AutocorrectGateTests(unittest.TestCase):
    def test_clean_autocorrect_is_green(self):
        checks = run_checks(make_spec(), base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}))
        self.assertTrue(checks["pcb_placement_complete"])
        self.assertTrue(checks["pcb_placement_inside_board"])
        self.assertTrue(checks["pcb_placement_body_box"])

    def test_residual_overlap_fails(self):
        checks = run_checks(make_spec(), base_steps({"strategy": "autocorrect", "remaining_overlaps": 1, "outside_board": 0, "parts": good_parts()}))
        self.assertFalse(checks["pcb_placement_complete"])

    def test_part_outside_board_fails(self):
        checks = run_checks(make_spec(), base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 2, "parts": good_parts()}))
        self.assertFalse(checks["pcb_placement_inside_board"])

    def test_oversize_part_fails(self):
        checks = run_checks(make_spec(), base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "oversize": ["BT1"], "parts": good_parts()}))
        self.assertFalse(checks["pcb_placement_no_oversize"])

    def test_zero_height_box_fails(self):
        parts = good_parts()
        parts[0]["maxY"] = parts[0]["minY"]
        checks = run_checks(make_spec(), base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": parts}))
        self.assertFalse(checks["pcb_placement_body_box"])

    def test_empty_parts_fails_body_box(self):
        checks = run_checks(make_spec(), base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": []}))
        self.assertFalse(checks["pcb_placement_body_box"])


class BodyAuditGateTests(unittest.TestCase):
    def body(self, **overrides):
        body = {"parts": good_parts(), "overlaps": 0, "outside": 0, "missing": 0}
        body.update(overrides)
        return body

    def test_auto_with_body_overlap_fails(self):
        checks = run_checks(make_spec(pcb_placement="auto"), base_steps({"strategy": "auto", "body": self.body(overlaps=1)}))
        self.assertFalse(checks["pcb_placement_no_body_overlap"])

    def test_auto_with_missing_part_fails_count(self):
        body = self.body(missing=1)
        body["parts"] = good_parts()[:1]
        checks = run_checks(make_spec(pcb_placement="auto"), base_steps({"strategy": "auto", "body": body}))
        self.assertFalse(checks["pcb_placement_body_count"])

    def test_auto_with_part_outside_fails(self):
        checks = run_checks(make_spec(pcb_placement="auto"), base_steps({"strategy": "auto", "body": self.body(outside=1)}))
        self.assertFalse(checks["pcb_placement_body_inside_board"])

    def test_auto_without_body_audit_fails_count(self):
        checks = run_checks(make_spec(pcb_placement="auto"), base_steps({"strategy": "auto"}))
        self.assertFalse(checks["pcb_placement_body_count"])

    def test_shelf_fallback_needs_real_body_count(self):
        body = self.body(missing=1)
        body["parts"] = good_parts()[:1]
        checks = run_checks(
            make_spec(pcb_placement="shelf"),
            base_steps({"strategy": "shelf->auto", "body": body}),
        )
        self.assertFalse(checks["pcb_placement_complete"])

    def test_shelf_reports_incomplete_when_skipped(self):
        checks = run_checks(
            make_spec(pcb_placement="shelf"),
            base_steps({"strategy": "shelf", "placed": 1, "skipped": ["U1"]}),
        )
        self.assertFalse(checks["pcb_placement_complete"])


class RouteAndDrcGateTests(unittest.TestCase):
    def test_route_gate_needs_a_passing_attempt(self):
        placement = {"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}
        steps = base_steps(placement, route={"status": {"state": "completed"}}, drcAfterRoute=False, drcAfterRetry=False)
        self.assertFalse(run_checks(make_spec(), steps)["pcb_route_drc_gate"])

        steps = base_steps(placement, route={"status": {"state": "completed"}}, drcAfterRoute=False, drcAfterRetry=True)
        self.assertTrue(run_checks(make_spec(), steps)["pcb_route_drc_gate"])

    def test_export_drc_failure_fails(self):
        placement = {"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}
        steps = base_steps(placement, drcAfterRoute=True)
        steps["pcb_export"] = {"drc": {"state": "failed", "totalCount": 2}}
        self.assertFalse(run_checks(make_spec(), steps)["pcb_drc_no_error"])

    def test_missing_drc_block_is_not_a_pass(self):
        placement = {"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}
        steps = base_steps(placement, drcAfterRoute=True)
        steps["pcb_export"] = {}
        self.assertFalse(run_checks(make_spec(), steps)["pcb_drc_no_error"])


class NetlistGateTests(unittest.TestCase):
    def test_fixture_is_a_real_netlist(self):
        # Guard the guard: if this fixture stopped parsing, the designator and
        # membership tests below would pass for the wrong reason.
        self.assertEqual(parse_designator_list(NETLIST), ["R1", "U10"])
        self.assertEqual(parse_protel(NETLIST), {"A": {"R1.1", "U10.3"}})

    def test_similar_designator_is_not_a_match(self):
        # The netlist contains U10, not U1: a substring test would pass here.
        spec = make_spec(parts=[Part(ref="U1", lcsc="C1", x=0, y=0)])
        checks = run_checks(spec, base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}))
        self.assertFalse(checks["designator:U1"])

    def test_present_designator_still_matches(self):
        spec = make_spec(parts=[Part(ref="U10", lcsc="C1", x=0, y=0), Part(ref="R1", lcsc="C2", x=0, y=0)])
        checks = run_checks(spec, base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}))
        self.assertTrue(checks["designator:U10"])
        self.assertTrue(checks["designator:R1"])

    def test_matching_net_is_green(self):
        spec = make_spec(nets=[Net(name="A", pins=["R1.1", "U10.3"])])
        checks = run_checks(spec, base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}))
        self.assertTrue(checks["net_membership:A"])

    def test_net_membership_mismatch_fails(self):
        spec = make_spec(nets=[Net(name="A", pins=["R1.1", "U10.4"])])
        checks = run_checks(spec, base_steps({"strategy": "autocorrect", "remaining_overlaps": 0, "outside_board": 0, "parts": good_parts()}))
        self.assertFalse(checks["net_membership:A"])


if __name__ == "__main__":
    unittest.main()
