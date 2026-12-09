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
