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
        "advice": {"min_width": 3400, "min_height": 2200, "current_width": 2000, "current_height": 1500},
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

    def test_same_spec_hash_fails(self):
        payload = report()
        payload["candidate"]["spec_sha256"] = payload["spec_sha256"]
        self.assertTrue(any("哈希相同" in item for item in self._audit(payload)))

    def test_empty_directory_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(MODULE.audit(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
