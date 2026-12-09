"""Regression tests for the .eprj3 project archive helper."""

from __future__ import annotations

import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from boardpilot.pipeline import Pipeline


class ProjectPackageTests(unittest.TestCase):
    def test_archive_uses_project_root_and_exports_duplicates(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "Demo Project"
            (project / "sch" / "S1").mkdir(parents=True)
            (project / "pcb").mkdir()
            (project / "Demo Project.eprj3").write_text("project", encoding="utf-8")
            (project / "sch" / "S1" / "p1.esch2").write_text("sch", encoding="utf-8")
            (project / "pcb" / "pcb1.epcb2").write_text("pcb", encoding="utf-8")
            (project / "demo.net").write_text("net", encoding="utf-8")
            (project / "demo_bom.csv").write_text("bom", encoding="utf-8")
            (project / "demo.step").write_text("step", encoding="utf-8")
            (project / "sch" / "S1" / "demo.net").write_text("nested-net", encoding="utf-8")

            archive = root / "demo_eprj3.zip"
            name = Pipeline._package_project(
                project,
                archive,
                {"demo.net", "demo_bom.csv", "demo.step"},
            )

            self.assertEqual(name, "demo_eprj3.zip")
            with zipfile.ZipFile(archive) as zf:
                names = set(zf.namelist())
            self.assertIn("Demo Project/Demo Project.eprj3", names)
            self.assertIn("Demo Project/sch/S1/p1.esch2", names)
            self.assertIn("Demo Project/pcb/pcb1.epcb2", names)
            self.assertNotIn("Demo Project/demo.net", names)
            self.assertNotIn("Demo Project/demo_bom.csv", names)
            self.assertNotIn("Demo Project/demo.step", names)
            self.assertIn("Demo Project/sch/S1/demo.net", names)
            self.assertFalse(any(n.startswith("Demo Project/sch/../") for n in names))

    def test_missing_project_returns_none(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertIsNone(
                Pipeline._package_project(root / "missing", root / "missing.zip", set())
            )


if __name__ == "__main__":
    unittest.main()
