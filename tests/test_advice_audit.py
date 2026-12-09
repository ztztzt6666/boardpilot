import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_advice_cycle", ROOT / "scripts" / "check_advice_cycle.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def report():
    return {
        "spec": "04_type_c.json",
        "spec_sha256": "a" * 64,
        "first": {
            "passed": 52,
            "total": 56,
            "failed": ["pcb_route_drc_gate"],
            "drc_total": 22,
            "drc_after_route": False,
            "drc_after_retry": False,
            "spacing_after": 6,
        },
        "advice": {
            "reason": "oversize",
            "min_width": 3400,
            "min_height": 2200,
            "current_width": 2000,
            "current_height": 1500,
            "oversize": ["BT1"],
            "connector_reserve": {"width": 200, "height": 700},
        },
        "verified": True,
        "status": "verified",
        "candidate": {"board_width": 3400, "board_height": 2200, "spec_sha256": "b" * 64},
        "second": {
            "passed": 56,
            "total": 56,
            "failed": [],
            "drc_total": 0,
            "drc_after_route": False,
            "drc_after_retry": True,
            "spacing_after": 0,
        },
        "reasons": [],
    }


class AdviceAuditTest(unittest.TestCase):
    def _audit(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return MODULE.audit(Path(tmp))

    def test_valid_report_passes(self):
        self.assertEqual(self._audit(report()), [])

    def test_verified_without_second_pass_fails(self):
        payload = report()
        payload["second"]["failed"] = ["pcb_drc_no_error"]
        payload["second"]["passed"] = 55
        self.assertTrue(self._audit(payload))

    def test_candidate_size_mismatch_fails(self):
        payload = report()
        payload["candidate"]["board_width"] = 3200
        self.assertTrue(any("候选板框" in item for item in self._audit(payload)))

    def test_oversize_without_width_reserve_is_allowed(self):
        payload = report()
        payload["advice"]["connector_reserve"] = {"width": 0, "height": 700}
        self.assertEqual(self._audit(payload), [])

    def test_density_with_width_reserve_fails(self):
        payload = report()
        payload["advice"].update(
            {
                "reason": "density",
                "current_width": 3400,
                "current_height": 550,
                "min_width": 3600,
                "min_height": 1300,
                "oversize": [],
            }
        )
        payload["candidate"].update({"board_width": 3600, "board_height": 1300})
        self.assertTrue(any("不应加宽" in item for item in self._audit(payload)))

    def test_density_with_oversize_part_fails(self):
        payload = report()
        payload["advice"].update(
            {
                "reason": "density",
                "current_width": 3400,
                "current_height": 550,
                "min_width": 3400,
                "min_height": 1300,
                "connector_reserve": {"width": 0, "height": 700},
                "oversize": ["J1"],
            }
        )
        payload["candidate"].update({"board_width": 3400, "board_height": 1300})
        self.assertTrue(any("不应列出超框" in item for item in self._audit(payload)))

    def test_escalated_attempts_are_consistent(self):
        payload = report()
        payload["advice"].update(
            {
                "reason": "density",
                "min_width": 1000,
                "min_height": 800,
                "current_width": 800,
                "current_height": 600,
                "oversize": [],
                "connector_reserve": {"width": 0, "height": 700},
            }
        )
        payload["candidate"].update({"board_width": 1100, "board_height": 900})
        payload["attempts"] = [
            {"attempt": 1, "board_width": 1000, "board_height": 800, "summary": {}, "blocking": ["x"]},
            {"attempt": 2, "board_width": 1100, "board_height": 900, "summary": {}, "blocking": []},
        ]
        self.assertEqual(self._audit(payload), [])

    def test_non_increasing_attempts_fail(self):
        payload = report()
        payload["advice"].update(
            {
                "reason": "density",
                "min_width": 1000,
                "min_height": 800,
                "current_width": 800,
                "current_height": 600,
                "oversize": [],
                "connector_reserve": {"width": 0, "height": 700},
            }
        )
        payload["candidate"].update({"board_width": 1000, "board_height": 800})
        payload["attempts"] = [
            {"attempt": 1, "board_width": 1000, "board_height": 800, "summary": {}, "blocking": ["x"]},
            {"attempt": 2, "board_width": 1000, "board_height": 900, "summary": {}, "blocking": []},
        ]
        self.assertTrue(any("严格递增" in item for item in self._audit(payload)))

    def test_advice_shrinks_board_fails(self):
        payload = report()
        payload["advice"]["current_width"] = 3600
        payload["advice"]["current_height"] = 2600
        self.assertTrue(any("没有相对当前板框放大" in item for item in self._audit(payload)))

    def test_same_spec_hash_fails(self):
        payload = report()
        payload["candidate"]["spec_sha256"] = payload["spec_sha256"]
        self.assertTrue(any("哈希相同" in item for item in self._audit(payload)))

    def test_empty_directory_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(MODULE.audit(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
