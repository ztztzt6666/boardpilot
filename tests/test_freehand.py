"""Freehand harness: it may not decide anything, and it may not lose a journal."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.freehand import (
    BASELINE_FIXED_KNOBS,
    TOOLS,
    FreehandRunner,
    ToolError,
    compare,
    placement_usage,
    run_plan,
    tool_catalog,
)


class FakeTxn:
    def __init__(self) -> None:
        self.id = "txn-test"
        self.rolled_back = None

    def rollback(self, error: str | None = None) -> dict:
        self.rolled_back = error
        return {"status": "rolled-back", "error": error}


class FakeRunner(FreehandRunner):
    """Records the calls instead of opening the EDA."""

    def __init__(self, fail_on: str | None = None) -> None:
        super().__init__()
        self.seen: list[str] = []
        self.fail_on = fail_on
        self.txn = FakeTxn()

    def _op_finish(self, args):
        self.seen.append("finish")
        if self.fail_on == "finish":
            raise ToolError("模拟失败")
        return {"status": "committed"}

    def _op_rollback(self, args):
        self.seen.append("rollback")
        return {"status": "rolled-back"}


class CatalogTests(unittest.TestCase):
    def test_every_required_argument_is_declared(self):
        for name, spec in TOOLS.items():
            self.assertIn("summary", spec, name)
            self.assertIsInstance(spec["required"], list, name)
            self.assertIsInstance(spec["optional"], dict, name)
            overlap = set(spec["required"]) & set(spec["optional"])
            self.assertFalse(overlap, f"{name} 的必填/可选参数重复: {overlap}")

    def test_no_tool_has_a_default_value(self):
        # A default is a decision the harness made before seeing the task.
        for name, spec in TOOLS.items():
            for key, value in spec["optional"].items():
                self.assertIsNone(
                    value if not isinstance(value, list) else None,
                    f"{name}.{key} 不能带非空默认值",
                )

    def test_catalog_reports_zero_harness_decisions(self):
        catalog = tool_catalog()
        self.assertEqual(catalog["harness_decided_knobs"], 0)
        self.assertEqual(catalog["baseline_fixed_knobs"], len(BASELINE_FIXED_KNOBS))
        self.assertEqual(len(catalog["tools"]), len(TOOLS))
        self.assertGreater(len(BASELINE_FIXED_KNOBS), 8)


class ValidationTests(unittest.TestCase):
    def test_missing_required_argument_is_named(self):
        runner = FreehandRunner()
        with self.assertRaises(ToolError) as ctx:
            runner.call("layout_and_route", {"pcb_uuid": "p", "placement": "shelf"})
        self.assertIn("board_width", str(ctx.exception))
        self.assertEqual(runner.journal[-1]["status"], "error")

    def test_unknown_argument_is_rejected(self):
        runner = FreehandRunner()
        with self.assertRaises(ToolError):
            runner.call("finish", {"surprise": 1})

    def test_engine_plan_must_be_a_non_empty_list(self):
        runner = FreehandRunner()
        base = {
            "pcb_uuid": "p",
            "placement": "shelf",
            "board_width": 1000,
            "board_height": 800,
            "layout_budget_ms": 180_000,
            "route_budget_ms": 600_000,
            "stop_on_pass": True,
        }
        with self.assertRaises(ToolError) as ctx:
            runner.call("layout_and_route", {**base, "engine_plan": []})
        self.assertIn("engine_plan", str(ctx.exception))
        with self.assertRaises(ToolError) as ctx:
            runner.call("layout_and_route", {**base, "engine_plan": [{"engine": "x"}]})
        self.assertIn("optimization", str(ctx.exception))

    def test_unknown_tool_is_rejected(self):
        runner = FreehandRunner()
        with self.assertRaises(ToolError) as ctx:
            runner.call("do_everything", {})
        self.assertIn("do_everything", str(ctx.exception))

    def test_successful_call_is_journaled_with_digest(self):
        runner = FakeRunner()
        runner.call("finish", {})
        entry = runner.journal[-1]
        self.assertEqual(entry["status"], "ok")
        self.assertEqual(len(entry["args"]), 12)
        self.assertIn("ms", entry)


class PlanTests(unittest.TestCase):
    def _plan(self, tmp: Path, ops: list[dict]) -> Path:
        path = tmp / "cases" / "case" / "plan.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"case": "test", "ops": ops}), encoding="utf-8")
        return path

    def test_ops_run_in_the_given_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan(Path(tmp), [{"op": "finish"}, {"op": "finish"}])
            runner = FakeRunner()
            summary = run_plan(plan, Path(tmp) / "ev", runner=runner)
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(runner.seen, ["finish", "finish"])
            self.assertEqual(summary["meter"]["calls"], 2)
            written = json.loads((Path(tmp) / "ev" / "freehand.json").read_text("utf-8"))
            self.assertEqual(written["plan"], "case/plan.json")
            self.assertEqual(len(written["plan_sha256"]), 64)

    def test_abort_rolls_back_and_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan(Path(tmp), [{"op": "finish"}, {"op": "finish"}])
            runner = FakeRunner(fail_on="finish")
            txn = runner.txn
            summary = run_plan(plan, Path(tmp) / "ev", on_error="abort", runner=runner)
            self.assertEqual(summary["status"], "aborted")
            self.assertIn("模拟失败", summary["error"])
            self.assertEqual(runner.seen, ["finish"])
            self.assertIsNotNone(txn.rolled_back)
            self.assertEqual(summary["meter"]["journal"][-1]["op"], "rollback")


    def test_continue_collects_every_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan(Path(tmp), [{"op": "finish"}, {"op": "finish"}])
            runner = FakeRunner(fail_on="finish")
            summary = run_plan(plan, Path(tmp) / "ev", on_error="continue", runner=runner)
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["meter"]["failed"], 2)
            self.assertEqual(len(runner.seen), 2)

    def test_unknown_op_in_plan_is_rejected_before_any_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan(Path(tmp), [{"op": "finish"}, {"op": "nope"}])
            runner = FakeRunner()
            with self.assertRaises(ToolError):
                run_plan(plan, Path(tmp) / "ev", runner=runner)
            self.assertEqual(runner.seen, [])


class RefTests(unittest.TestCase):
    def test_ref_resolves_from_an_earlier_result(self):
        runner = FakeRunner()
        runner.outputs["create_pcb"] = {"pcbUuid": "uuid-1"}
        resolved = runner._resolve_refs(
            {"pcb_uuid": {"$ref": "create_pcb.pcbUuid"}, "files": {"a": {"$ref": "create_pcb.pcbUuid"}}}
        )
        self.assertEqual(resolved["pcb_uuid"], "uuid-1")
        self.assertEqual(resolved["files"]["a"], "uuid-1")

    def test_unresolvable_ref_names_the_target(self):
        runner = FakeRunner()
        with self.assertRaises(ToolError) as ctx:
            runner._resolve_refs({"pcb_uuid": {"$ref": "create_pcb.pcbUuid"}})
        self.assertIn("create_pcb.pcbUuid", str(ctx.exception))

    def test_plain_values_survive_untouched(self):
        runner = FakeRunner()
        self.assertEqual(runner._resolve_refs({"a": 1, "b": ["x"]}), {"a": 1, "b": ["x"]})


class DrcGateTests(unittest.TestCase):
    def test_pcb_scope_without_a_board_names_the_prerequisite(self):
        runner = FakeRunner()
        with self.assertRaises(ToolError) as ctx:
            runner._op_check_drc({"scope": "pcb"})
        self.assertIn("create_pcb", str(ctx.exception))

    def test_unknown_scope_is_rejected(self):
        runner = FakeRunner()
        with self.assertRaises(ToolError) as ctx:
            runner._op_check_drc({"scope": "gerber"})
        self.assertIn("schematic", str(ctx.exception))


class ManualPlacementTests(unittest.TestCase):
    def test_without_a_board_names_the_prerequisite(self):
        runner = FakeRunner()
        with self.assertRaises(ToolError) as ctx:
            runner._op_place_on_pcb({"placements": [{"ref": "R1", "x": 1, "y": 2, "rotation": 0}]})
        self.assertIn("create_pcb", str(ctx.exception))

    def test_rotation_has_no_default(self):
        runner = FakeRunner()
        runner.project["pcbUuid"] = "pcb-test"
        with self.assertRaises(ToolError) as ctx:
            runner._op_place_on_pcb({"placements": [{"ref": "R1", "x": 1, "y": 2}]})
        self.assertIn("rotation", str(ctx.exception))

    def test_empty_placement_list_is_rejected(self):
        runner = FakeRunner()
        runner.project["pcbUuid"] = "pcb-test"
        with self.assertRaises(ToolError) as ctx:
            runner._op_place_on_pcb({"placements": []})
        self.assertIn("不能为空", str(ctx.exception))


class PlacementExportTests(unittest.TestCase):
    def test_exporting_without_a_layout_names_the_prerequisite(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = FakeRunner()
            runner.evidence_dir = Path(tmp)
            with self.assertRaises(ToolError) as ctx:
                runner._op_export_placement(
                    {"file": "p.json", "board_width": 10, "board_height": 10, "edge": 1}
                )
            self.assertIn("layout_and_route", str(ctx.exception))

    def test_export_writes_the_pipeline_schema_and_hashes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = FakeRunner()
            runner.evidence_dir = Path(tmp)
            runner.placement = {
                "strategy": "shelf",
                "body": {
                    "parts": [
                        {"designator": "U1", "minX": 1, "maxX": 2, "minY": 3, "maxY": 4},
                        {"designator": "", "minX": 0, "maxX": 0, "minY": 0, "maxY": 0},
                    ]
                },
            }
            out = runner._op_export_placement(
                {"file": "p.json", "board_width": 10, "board_height": 10, "edge": 1}
            )
            self.assertEqual(out["parts"], 1)
            data = json.loads((Path(tmp) / "p.json").read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], "boardpilot-placement-v1")
            self.assertEqual(data["board"], {"width": 10, "height": 10, "edge": 1})
            self.assertEqual(data["parts"][0]["designator"], "U1")
            self.assertEqual(runner.evidence_map["placement"], "p.json")
            digest = runner.artifacts["p.json"]
            self.assertEqual(
                digest, __import__("hashlib").sha256((Path(tmp) / "p.json").read_bytes()).hexdigest()
            )


def test_manual_placement_can_be_exported_without_a_layout_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = FakeRunner()
            runner.evidence_dir = Path(tmp)
            runner.pcb_body = [
                {"designator": "R1", "minX": 1, "maxX": 2, "minY": 3, "maxY": 4},
            ]
            out = runner._op_export_placement(
                {"file": "p.json", "board_width": 10, "board_height": 10, "edge": 1}
            )
            self.assertEqual(out["parts"], 1)
            data = json.loads((Path(tmp) / "p.json").read_text(encoding="utf-8"))
            self.assertEqual(data["strategy"], "manual")


class PlacementUsageTests(unittest.TestCase):
    def test_usage_splits_span_from_body_area(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "x_placement.json").write_text(
                json.dumps(
                    {
                        "schema": "boardpilot-placement-v1",
                        "strategy": "shelf",
                        "board": {"width": 1000, "height": 800, "edge": 0},
                        "parts": [
                            {"designator": "R1", "minX": 0, "maxX": 100, "minY": 0, "maxY": 100},
                            {"designator": "R2", "minX": 900, "maxX": 1000, "minY": 700, "maxY": 800},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            usage = placement_usage(root)
            self.assertEqual(usage["parts"], 2)
            self.assertAlmostEqual(usage["span_cover"], 100.0, places=3)
            self.assertAlmostEqual(usage["body_cover"], 2.5, places=3)
            self.assertEqual((usage["y_min"], usage["y_max"]), (0, 800))

    def test_compare_adds_the_row_only_when_both_sides_have_a_report(self):
        rows = {row["metric"]: row for row in compare({"checks": {}}, {"meter": {}}, None)}
        self.assertNotIn("板面利用率", rows)
        usage = {
            "baseline": {"span_cover": 59.4, "body_cover": 10.2, "y_min": 808, "y_max": 2502, "strategy": "shelf"},
            "freehand": {"span_cover": 78.5, "body_cover": 10.2, "y_min": 150, "y_max": 2450, "strategy": "manual"},
        }
        rows = {row["metric"]: row for row in compare({"checks": {}}, {"meter": {}}, usage)}
        self.assertIn("板面利用率", rows)
        self.assertIn("78.5%", rows["板面利用率"]["freehand"])


class CompareTests(unittest.TestCase):
    def test_rows_cover_the_claimed_differences(self):
        baseline = {
            "checks": {"a": True, "b": False},
            "duration_s": 120,
            "steps": {"pcb_export": {"drc": {"state": "passed"}}},
        }
        freehand = {
            "declared": {"parts": 3, "nets": 2, "no_connect": 0},
            "drc": {"pcb": {"state": "passed"}},
            "meter": {"ok": 7, "calls": 8, "wall_s": 90, "harness_decided_knobs": 0},
        }
        rows = {row["metric"]: row for row in compare(baseline, freehand)}
        self.assertIn("PCB DRC", rows)
        self.assertEqual(rows["PCB DRC"]["freehand"], "passed")
        self.assertEqual(rows["harness 替调用方决定的参数"]["freehand"], "0")
        self.assertIn("120", rows["耗时"]["baseline"])


if __name__ == "__main__":
    unittest.main()