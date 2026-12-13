"""Node-backed tests for the pure geometry helpers embedded in EDA snippets."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from boardpilot.js_geometry import SOURCE

NODE = shutil.which("node")

SCRIPT = r"""
const assert = require('node:assert');
const a = {minX: 10, minY: 10, maxX: 20, maxY: 20};
const b = {minX: 15, minY: 5, maxX: 25, maxY: 15};
const u = unionBox(a, b);
assert.deepStrictEqual(u, {minX: 10, minY: 5, maxX: 25, maxY: 20});
assert.strictEqual(bpBoxOverlap(a, b), true);
assert.strictEqual(bpBoxOverlap(a, {minX: 21, minY: 21, maxX: 30, maxY: 30}), false);

const order = [
  {designator: 'U1', w: 100, h: 80, measurable: true},
  {designator: 'R1', w: 60, h: 40, measurable: true},
  {designator: 'C1', w: 60, h: 40, measurable: false}
];
const plan = bpPlanPack(order, 300, 200, 20, 10);
assert.deepStrictEqual(plan.placed.map((p) => p.designator), ['U1', 'R1']);
assert.deepStrictEqual(plan.skipped, ['C1']);
assert.strictEqual(plan.placed[0].x, 75);
assert.strictEqual(plan.placed[0].y, 135);

const parts = [
  {designator: 'U1', minX: 10, minY: 10, maxX: 20, maxY: 20},
  {designator: 'R1', minX: 15, minY: 5, maxX: 25, maxY: 15},
  {designator: 'C1', minX: 190, minY: 10, maxX: 200, maxY: 20}
];
const audit = bpAuditParts(parts, 100, 100, 4);
assert.strictEqual(audit.overlaps, 1);
assert.strictEqual(audit.outside, 1);
assert.strictEqual(audit.missing, 1);

const placed = [
  {designator: 'U1', x: 10, y: 10},
  {designator: 'R1', x: 50, y: 10},
  {designator: 'C1', x: 50, y: 40}
];
const nets = [['U1', 'R1'], ['R1', 'C1'], ['U1']];
assert.strictEqual(bpEstimateLength(placed, nets), 70);

assert.strictEqual(bpAxisSign(100, 100), 1);
assert.strictEqual(bpAxisSign(100, -100), -1);
assert.strictEqual(bpAxisSign(100, 0), 1);
assert.strictEqual(bpModifyCoordinate(50, 100, 1), 150);
assert.strictEqual(bpModifyCoordinate(50, 100, -1), -50);
assert.strictEqual(bpRectDistance({minX: 10, minY: 10, maxX: 20, maxY: 20}, 25, 15), 5);
assert.strictEqual(bpRectDistance({minX: 10, minY: 10, maxX: 20, maxY: 20}, 15, 15), 0);

const edgeNudge = bpOutlineNudge({x: 5, y: 75}, 100, 80, 10);
assert.deepStrictEqual(edgeNudge, {dx: 80, dy: -80});

const push = bpPushVector(
  {minX: 0, minY: 0, maxX: 10, maxY: 10},
  {minX: 20, minY: 0, maxX: 30, maxY: 10},
  50
);
assert.deepStrictEqual(push, {aDx: -50, aDy: 0, bDx: 50, bDy: 0});

const small = {designator: 'R1', bbox: {minX: 0, minY: 0, maxX: 4, maxY: 4}};
const large = {designator: 'U1', bbox: {minX: 0, minY: 0, maxX: 10, maxY: 10}};
assert.strictEqual(bpPickSmaller(large, small).designator, 'R1');
assert.strictEqual(bpPickRelocateTarget(
  {designator: 'J1', connector: true, bbox: {minX: 0, minY: 0, maxX: 4, maxY: 4}},
  {designator: 'R1', connector: false, bbox: {minX: 0, minY: 0, maxX: 10, maxY: 10}}
).designator, 'R1');
assert.strictEqual(bpPickRelocateTarget(
  {designator: 'J1', connector: true, bbox: {minX: 0, minY: 0, maxX: 4, maxY: 4}},
  {designator: 'BT1', connector: true, bbox: {minX: 0, minY: 0, maxX: 10, maxY: 10}}
).designator, 'BT1');

// A cavity part needs a slot reserve; a pin header or tactile switch does not,
// even though both are connectors by designator.
assert.strictEqual(bpConnectorKind('J1', 'USB-TYPE-C-16P', 'USB'), 'slot');
assert.strictEqual(bpConnectorKind('BT1', 'BAT-SMD_18650', 'BatteryHolder'), 'slot');
assert.strictEqual(bpConnectorKind('J2', 'HDR-1X4-2.54', ''), 'lead');
assert.strictEqual(bpConnectorKind('SW1', 'SW-SMD-4P', 'Tactile'), 'lead');
assert.strictEqual(bpConnectorKind('J3', 'SOMETHING-ODD', ''), 'unknown');
assert.strictEqual(bpConnectorKind('R1', 'R0805', 'Resistor'), 'part');
assert.strictEqual(bpConnectorKind('SW2', '', ''), 'unknown');
// Real 04 footprints: pitch 2.54 / 1.27 in an LED or SOP-8 must not turn an
// ordinary part into an edge connector, or the board stops being centred.
assert.strictEqual(bpConnectorKind('D1', 'LED-TH_BD4.0-P2.54-FD_RED', 'LED'), 'part');
assert.strictEqual(bpConnectorKind('U1', 'SOP-8_L5.0-W4.0-P1.27-LS6.0-BL', 'NE555'), 'part');
assert.strictEqual(bpConnectorKind('U2', 'ESOP-8_L4.9-W3.9-P1.27-LS6.0-BL-EP', 'TP4056'), 'part');
assert.strictEqual(bpConnectorKind('BT1', 'BAT-TH_18650-C9900004923', ''), 'slot');
assert.strictEqual(bpConnectorKind('J1', 'USB-SMD_TYPEC-16PIN', ''), 'slot');

assert.deepStrictEqual(bpConnectorReserve(['part', 'lead']), {height: 100, driver: 'lead', width: 200});
assert.deepStrictEqual(bpConnectorReserve(['slot', 'lead']), {height: 700, driver: 'slot', width: 200});
// An unclassified connector keeps the old conservative reserve: only positive
// evidence of a header/switch may shrink it.
assert.deepStrictEqual(bpConnectorReserve(['unknown']), {height: 700, driver: 'unknown', width: 200});
assert.deepStrictEqual(bpConnectorReserve(['unknown', 'lead']), {height: 700, driver: 'unknown', width: 200});
assert.deepStrictEqual(bpConnectorReserve(['part']), {height: 0, driver: null, width: 200});
assert.deepStrictEqual(
  bpConnectorReserve(['slot'], {slotHeight: 900, width: 0}),
  {height: 900, driver: 'slot', width: 0}
);

assert.strictEqual(bpConnectorPad('slot'), 400);
assert.strictEqual(bpConnectorPad('lead'), 100);
assert.strictEqual(bpConnectorPad('unknown'), 400);
assert.strictEqual(bpConnectorPad('part'), 0);
assert.strictEqual(bpConnectorPad('slot', {slotPad: 500}), 500);

// Board advice: the number people spend money on. Pinned here so a refactor
// cannot quietly move it.
const bt1Box = {designator: 'BT1', minX: 0, maxX: 1000, minY: 0, maxY: 400};
const tinyBox = {designator: 'R1', minX: 0, maxX: 100, minY: 0, maxY: 50};
const fitCfg = {edge: 100, areaGrowth: 1.25, areaPad: 60};

// A board that already fits needs no advice at all.
assert.strictEqual(bpPlanAdvice([tinyBox], 4000, 3000, fitCfg), null);
assert.strictEqual(bpPlanAdvice([], 4000, 3000, fitCfg), null);

// One oversize part: grow past "widest part + 2*edge", then round up to 100.
const advA = bpPlanAdvice([bt1Box, tinyBox], 600, 300, fitCfg);
assert.strictEqual(advA.reason, 'oversize');
assert.deepStrictEqual(advA.oversize, ['BT1']);
assert.strictEqual(advA.base_width, 2700);
assert.strictEqual(advA.base_height, 1400);
assert.strictEqual(advA.reserve_width, 0);
assert.strictEqual(advA.min_width, 2700);
assert.strictEqual(advA.min_height, 1400);

// A cavity part keeps the aspect ratio and pays the height reserve.
const advB = bpPlanAdvice([bt1Box, tinyBox], 600, 300, Object.assign({}, fitCfg, {
  hasCavity: true, reserveWidth: 200, reserveHeight: 700
}));
assert.strictEqual(advB.base_width, 1200);
assert.strictEqual(advB.base_height, 600);
assert.strictEqual(advB.reserve_width, 200);
assert.strictEqual(advB.min_width, 1400);
assert.strictEqual(advB.min_height, 1300);

// Density only: no oversize part, still too crowded -> both sides grow.
const dense = [0, 1, 2, 3].map((i) => ({designator: 'R' + i, minX: i * 100, maxX: i * 100 + 100, minY: 0, maxY: 100}));
const advD = bpPlanAdvice(dense, 400, 400, {edge: 50, areaGrowth: 1.25, areaPad: 60});
assert.strictEqual(advD.reason, 'density');
assert.deepStrictEqual(advD.oversize, []);
assert.strictEqual(advD.base_width, 600);
assert.strictEqual(advD.base_height, 600);
assert.strictEqual(advD.usable_area, 90000);
assert.strictEqual(advD.needed_area, 128000);

// A header reserve applies on height even with no cavity, and the width reserve
// stays out unless a part is wider than the board.
const advLead = bpPlanAdvice([tinyBox], 200, 120, Object.assign({}, fitCfg, {edge: 40, reserveHeight: 100}));
assert.strictEqual(advLead.reason, 'oversize');
assert.strictEqual(advLead.reserve_width, 0);
assert.strictEqual(advLead.min_height, advLead.base_height + 100);

// Width reserve needs positive evidence that a part is wider than the board:
// "too tall only" must not widen the board by 200 mils.
const tallOnly = {designator: 'D1', minX: 0, maxX: 400, minY: 0, maxY: 500};
const advTall = bpPlanAdvice([tallOnly], 2000, 600, {
  edge: 150, areaGrowth: 1.25, areaPad: 60, hasCavity: true, reserveWidth: 200, reserveHeight: 700
});
assert.strictEqual(advTall.reason, 'oversize');
assert.strictEqual(advTall.reserve_width, 0);
assert.strictEqual(advTall.min_width, 2000);
assert.strictEqual(advTall.min_height, 1500);

// A board whose margin eats the whole height must not explode: usable area
// clamps to 1, so a naive sqrt would advise a 5-metre board.
const advDegenerate = bpPlanAdvice([bt1Box, tinyBox], 600, 300, {});
assert.strictEqual(advDegenerate.reason, 'oversize');
assert.ok(advDegenerate.min_width >= 1300 && advDegenerate.min_width <= 2000,
  'degenerate advice stayed sane: ' + advDegenerate.min_width);
assert.ok(advDegenerate.min_height >= 700 && advDegenerate.min_height <= 1000,
  'degenerate advice height sane: ' + advDegenerate.min_height);

// Defaults are part of the contract: omitting cfg must equal the values js.py
// passes explicitly, otherwise a "harmless" default edit moves every number.
const advDefault = bpPlanAdvice([bt1Box, tinyBox], 1200, 900, {});
const advExplicit = bpPlanAdvice([bt1Box, tinyBox], 1200, 900, {edge: 150, areaGrowth: 1.25, areaPad: 60});
assert.strictEqual(advDefault.min_width, advExplicit.min_width);
assert.strictEqual(advDefault.min_height, advExplicit.min_height);

const candidates = bpRelocateCandidates({minX: 10, minY: 10, maxX: 20, maxY: 20}, 100, 80, 10, 20, 5);
assert.deepStrictEqual(candidates[0], [0, 0, 0]);
assert.strictEqual(candidates.length, 5);

console.log('geometry-ok');
"""


class JsGeometryTests(unittest.TestCase):
    @unittest.skipUnless(NODE, "node not installed")
    def test_pure_geometry_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "geometry_check.js"
            path.write_text(SOURCE + SCRIPT, encoding="utf-8")
            completed = subprocess.run(
                [NODE, str(path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertIn("geometry-ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
