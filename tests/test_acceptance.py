"""Independent acceptance tests: tamper the artifacts, not the scorecard."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from boardpilot.acceptance import accept_evidence
from boardpilot.cli import main
from boardpilot.manifest import write_manifest

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "evidence" / "01_led_series"
SPEC = ROOT / "cases" / "01_led_series" / "spec.json"
ARTIFACTS = (
    "result.json",
    "01_led_series.net",
    "01_led_series_bom.csv",
    "01_led_series_schematic.png",
    "01_led_series_eprj3.zip",
    "01_led_series_gerber.zip",
    "01_led_series_pnp.csv",
    "01_led_series_pcb.pdf",
    "01_led_series_pcb.png",
    "01_led_series_placement.json",
    "01_led_series_3d.step",
    "feedback.json",
    "manifest.json",
)


def _fixture(root: Path) -> tuple[Path, Path]:
    evidence = root / "evidence"
    evidence.mkdir()
    for name in ARTIFACTS:
        shutil.copy2(CASE / name, evidence / name)
    spec = root / "spec.json"
    shutil.copy2(SPEC, spec)
    return evidence, spec


def _statuses(report: dict) -> set[str]:
    return {item["status"] for item in report["checks"]}


class AcceptanceTests(unittest.TestCase):
    def test_baseline_passes_without_trusting_result_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            result_path = evidence / "result.json"
            result = json.loads(result_path.read_text(encoding="utf-8"))
            result["checks"] = {"netlist_saved": False}
            result["ok"] = False
            result_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            write_manifest(evidence)

            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "pass", report)
            self.assertEqual(report["summary"]["fail"], 0)

    def test_placement_overlap_tamper_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            path = evidence / "01_led_series_placement.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["parts"][1]["minX"] = data["parts"][0]["minX"] + 10
            data["parts"][1]["maxX"] = data["parts"][0]["maxX"] - 10
            data["parts"][1]["minY"] = data["parts"][0]["minY"] + 10
            data["parts"][1]["maxY"] = data["parts"][0]["maxY"] - 10
            path.write_text(json.dumps(data), encoding="utf-8")
            write_manifest(evidence)
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            placement_items = [item for item in report["checks"] if item["title"] == "布局几何"]
            self.assertTrue(placement_items)
            self.assertEqual(placement_items[0]["status"], "fail")
            self.assertIn("重叠", placement_items[0]["detail"])

    def test_cli_writes_acceptance_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            out = evidence / "acceptance.json"
            code = main(["accept", str(evidence), "--spec", str(spec), "--out", str(out)])
            self.assertEqual(code, 0)
            report = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "pass")

    def test_netlist_designator_tamper_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            netlist = evidence / "01_led_series.net"
            text = netlist.read_text(encoding="utf-8")
            text = text.replace("DESIGNATOR\nD1", "DESIGNATOR\nDX")
            text = text.replace("Designator\nD1", "Designator\nDX")
            netlist.write_text(text, encoding="utf-8")
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("netlist_designators", {item["id"] for item in report["checks"]})

    def test_netlist_membership_tamper_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            netlist = evidence / "01_led_series.net"
            text = netlist.read_text(encoding="utf-8")
            # Remove one pin from the only signal net.
            netlist.write_text(text.replace("R1-2 ", "R1-9 ", 1), encoding="utf-8")
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("netlist_membership", {item["id"] for item in report["checks"]})

    def test_bom_tamper_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            bom = evidence / "01_led_series_bom.csv"
            text = bom.read_bytes().decode("utf-16")
            bom.write_bytes(text.replace("R1", "R9").encode("utf-16"))
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("bom_designators", {item["id"] for item in report["checks"]})

    def test_bom_quantity_tamper_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            bom = evidence / "01_led_series_bom.csv"
            lines = bom.read_bytes().decode("utf-16").splitlines()
            cols = lines[1].split("\t")
            cols[1] = "2"
            lines[1] = "\t".join(cols)
            bom.write_bytes(("\n".join(lines) + "\n").encode("utf-16"))
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("bom_quantity", {item["id"] for item in report["checks"]})

    def test_pnp_duplicate_designator_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            pnp = evidence / "01_led_series_pnp.csv"
            lines = pnp.read_bytes().decode("utf-16").splitlines()
            lines.append(lines[1])
            pnp.write_bytes(("\n".join(lines) + "\n").encode("utf-16"))
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("pnp_designators", {item["id"] for item in report["checks"]})

    def test_pnp_outside_board_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            pnp = evidence / "01_led_series_pnp.csv"
            lines = pnp.read_bytes().decode("utf-16").splitlines()
            cols = lines[1].split("\t")
            cols[3] = "999mm"
            lines[1] = "\t".join(cols)
            pnp.write_bytes(("\n".join(lines) + "\n").encode("utf-16"))
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("pnp_inside_board", {item["id"] for item in report["checks"]})

    def test_gerber_missing_layer_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            gerber = evidence / "01_led_series_gerber.zip"
            with zipfile.ZipFile(gerber) as source:
                names = source.namelist()
                kept = [name for name in names if not name.lower().endswith((".gko", ".gm1"))]
                payload = {name: source.read(name) for name in kept}
            with zipfile.ZipFile(gerber, "w") as target:
                for name, data in payload.items():
                    target.writestr(name, data)
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("gerber", {item["id"] for item in report["checks"]})

    def test_spec_hash_tamper_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            spec.write_text(spec.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("spec_hash", {item["id"] for item in report["checks"]})

    def test_missing_artifact_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            (evidence / "01_led_series_pnp.csv").unlink()
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("artifact:pnp", {item["id"] for item in report["checks"]})

    def test_artifact_bytes_tamper_fails_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            png = evidence / "01_led_series_schematic.png"
            png.write_bytes(png.read_bytes() + b"\x00")
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("manifest", {item["id"] for item in report["checks"]})

    def test_missing_manifest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            (evidence / "manifest.json").unlink()
            report = accept_evidence(evidence, spec)
            self.assertEqual(report["status"], "fail")
            self.assertIn("manifest", {item["id"] for item in report["checks"]})

    def test_not_checked_is_not_a_pass_for_pcb(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, spec = _fixture(Path(tmp))
            data = json.loads(spec.read_text(encoding="utf-8"))
            data["pcb"] = False
            # Keep the old hash so the hash check fails; this test only asserts
            # that PCB checks degrade to not_checked instead of silently passing.
            spec.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            report = accept_evidence(evidence, spec)
            statuses = {(item["id"], item["status"]) for item in report["checks"]}
            self.assertIn(("pnp", "not_checked"), statuses)
            self.assertIn(("gerber", "not_checked"), statuses)
            self.assertIn(("pcb_drc", "not_checked"), statuses)


if __name__ == "__main__":
    unittest.main()
