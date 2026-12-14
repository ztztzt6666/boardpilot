"""Tests for the project write transaction and its journal."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.txn import Transaction, tree_hashes


class TransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.project = self.root / "demo.eprj3"
        self.project.mkdir()
        (self.project / "project.json").write_text('{"v": 1}', encoding="utf-8")
        (self.project / "sheets").mkdir()
        (self.project / "sheets" / "sch.json").write_text('{"pins": []}', encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_commit_journals_diff_and_drops_snapshot(self) -> None:
        txn = Transaction(self.project).begin()
        (self.project / "project.json").write_text('{"v": 2}', encoding="utf-8")
        (self.project / "pcb.json").write_text("{}", encoding="utf-8")
        txn.note("add_parts")
        summary = txn.commit()

        self.assertEqual(summary["state"], "committed")
        self.assertIn("project.json", summary["diff"]["changed"])
        self.assertIn("pcb.json", summary["diff"]["added"])
        self.assertFalse(txn.snapshot.exists())
        journal = json.loads((txn.root / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual(journal["steps"][0]["step"], "add_parts")
        self.assertEqual(journal["files_before"], 2)

    def test_rollback_restores_bytes_and_verifies(self) -> None:
        before = tree_hashes(self.project)
        txn = Transaction(self.project).begin()
        (self.project / "project.json").write_text('{"v": 2}', encoding="utf-8")
        (self.project / "pcb.json").write_text("{}", encoding="utf-8")
        (self.project / "sheets" / "sch.json").unlink()

        summary = txn.rollback(error="route failed")

        self.assertEqual(summary["state"], "rolled-back")
        self.assertTrue(summary["verified"])
        self.assertEqual(tree_hashes(self.project), before)
        self.assertFalse((self.project / "pcb.json").exists())
        journal = json.loads((txn.root / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual(journal["error"], "route failed")
        self.assertEqual(journal["diff"]["removed"][0], "sheets/sch.json")

    def test_notes_from_steps_marks_failures(self) -> None:
        txn = Transaction(self.project).begin()
        txn.notes_from_steps(
            {
                "bootstrap": {"projectId": "p"},
                "pcb_create": {"error": "boom"},
                "pcb_export": {"skipped": "no pcb"},
            }
        )
        statuses = [(entry["step"], entry["status"]) for entry in txn.steps]
        self.assertEqual(
            statuses,
            [("bootstrap", "ok"), ("pcb_create", "error"), ("pcb_export", "skipped")],
        )
        txn.rollback()


if __name__ == "__main__":
    unittest.main()
