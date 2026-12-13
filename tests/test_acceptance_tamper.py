"""Adversarial tests for independent acceptance.

The pipeline writes `result.json` with its own verdict, so acceptance would be
worthless if it only re-read that file. These tests take a *real* committed
evidence directory, tamper with it the way a careless (or dishonest) author
would, and require acceptance to notice.

The point is not that the code is complicated - it is that "you can edit the
JSON and it still passes" must stay false as the code evolves.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from boardpilot.acceptance import accept_evidence, STATUS_FAIL
from boardpilot.geometry import check_placement_data

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "evidence" / "02_555_astable"


def failed_ids(report: dict) -> set[str]:
    return {item["id"] for item in report.get("checks", []) if item.get("status") == STATUS_FAIL}


class AcceptanceTamperTests(unittest.TestCase):
    def copy_evidence(self, tmp: Path) -> Path:
        target = tmp / "02_555_astable"
        shutil.copytree(SOURCE, target)
        # A copy must stand on its own: no leftover acceptance report from the
        # original run, otherwise a stale "pass" could be mistaken for a fresh one.
        for name in ("acceptance.json",):
            leftover = target / name
            if leftover.exists():
                leftover.unlink()
        return target

    def test_untouched_copy_still_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence = self.copy_evidence(Path(tmp))
            report = accept_evidence(evidence)
            self.assertEqual(report["status"], "pass", report)
            self.assertEqual(report["summary"]["fail"], 0)

    def test_shrunk_boxes_break_the_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence = self.copy_evidence(Path(tmp))
            placement = next(evidence.glob("*_placement.json"))
            data = json.loads(placement.read_text(encoding="utf-8"))
            for item in data["parts"]:
                cx = (item["minX"] + item["maxX"]) / 2
                cy = (item["minY"] + item["maxY"]) / 2
                item["minX"], item["maxX"] = cx - 0.5, cx + 0.5
                item["minY"], item["maxY"] = cy - 0.5, cy + 0.5
            placement.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

            report = accept_evidence(evidence)
            self.assertEqual(report["status"], "fail")
            self.assertIn("manifest", failed_ids(report))

    def test_same_size_edit_still_breaks_the_hash(self) -> None:
        """Rewriting a number without changing the byte count must still fail."""
        with tempfile.TemporaryDirectory() as tmp:
            evidence = self.copy_evidence(Path(tmp))
            placement = next(evidence.glob("*_placement.json"))
            text = placement.read_text(encoding="utf-8")
            before = placement.stat().st_size
            # Pick a coordinate that is present in the current file instead of
            # hard-coding one: the layout legitimately changes between runs,
            # and a hard-coded token turns this test into a skip-or-fail.
            data = json.loads(text)
            token = next(
                f"{item[key]:.2f}"
                for item in data["parts"]
                for key in ("minX", "maxX", "minY", "maxY")
                if f"{item[key]:.2f}" in text
            )
            replacement = token[:-2] + ("81" if token[-2:] != "81" else "82")
            self.assertNotEqual(replacement, token)
            placement.write_text(text.replace(token, replacement, 1), encoding="utf-8")
            self.assertEqual(placement.stat().st_size, before, "tamper must keep the size equal")

            report = accept_evidence(evidence)
            self.assertEqual(report["status"], "fail")
            self.assertIn("manifest", failed_ids(report))

    def test_rewritten_result_json_is_caught(self) -> None:
        """result.json is sealed too; otherwise checks could be rewritten freely."""
        with tempfile.TemporaryDirectory() as tmp:
            evidence = self.copy_evidence(Path(tmp))
            result_path = evidence / "result.json"
            result = json.loads(result_path.read_text(encoding="utf-8"))
            # A real edit: flipping an existing check can be a no-op (it may
            # already be true), so inject an extra "everything is fine" flag.
            result["checks"]["injected_manual_pass"] = True
            result["ok"] = True
            result["duration_s"] = 0.01
            result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

            report = accept_evidence(evidence)
            self.assertEqual(report["status"], "fail")
            self.assertIn("manifest", failed_ids(report))

    def test_missing_artifact_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence = self.copy_evidence(Path(tmp))
            next(evidence.glob("*_pcb.png")).unlink()

            report = accept_evidence(evidence)
            self.assertEqual(report["status"], "fail")
            failed = failed_ids(report)
            self.assertTrue({"artifact:png", "manifest"} & failed, failed)

    def test_swapped_png_bytes_are_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence = self.copy_evidence(Path(tmp))
            donor = ROOT / "evidence" / "01_led_series" / "01_led_series_pcb.png"
            target = next(evidence.glob("*_pcb.png"))
            shutil.copyfile(donor, target)

            report = accept_evidence(evidence)
            self.assertEqual(report["status"], "fail")
            self.assertIn("manifest", failed_ids(report))

    def test_edited_spec_is_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence = self.copy_evidence(Path(tmp))
            spec = json.loads((ROOT / "cases" / "02_555_astable" / "spec.json").read_text(encoding="utf-8"))
            spec["board_width"] = 5000
            edited = Path(tmp) / "edited_spec.json"
            edited.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            report = accept_evidence(evidence, spec_path=edited)
            self.assertEqual(report["status"], "fail")
            self.assertIn("spec_hash", failed_ids(report))

    def test_overlap_recount_does_not_trust_counts(self) -> None:
        """The geometric recount stands on its own, without any manifest."""
        data = {
            "schema": "boardpilot-placement-v1",
            "board": {"width": 1000, "height": 1000, "edge": 100},
            "parts": [
                {"designator": "A", "minX": 100, "maxX": 300, "minY": 100, "maxY": 300},
                {"designator": "B", "minX": 250, "maxX": 450, "minY": 250, "maxY": 450},
            ],
            "remaining_overlaps": 0,
        }
        report = check_placement_data(data, {"A", "B"}, 1000, 1000)
        self.assertFalse(report["ok"], report)
        self.assertEqual(report["overlaps"], 1)


if __name__ == "__main__":
    unittest.main()
