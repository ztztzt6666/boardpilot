"""Manifest tests: seals bytes, not just JSON shape."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardpilot.manifest import build_manifest, verify_manifest, write_manifest


class ManifestTests(unittest.TestCase):
    def _fixture(self, root: Path) -> tuple[Path, dict]:
        evidence = root / "evidence"
        evidence.mkdir()
        (evidence / "demo.net").write_text("demo", encoding="utf-8")
        result = {"evidence": {"netlist": "demo.net"}}
        (evidence / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return evidence, result

    def test_build_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, result = self._fixture(Path(tmp))
            path = write_manifest(evidence)
            self.assertTrue(path.exists())
            ok, detail = verify_manifest(evidence, result)
            self.assertTrue(ok, detail)

    def test_tampered_bytes_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, result = self._fixture(Path(tmp))
            write_manifest(evidence)
            (evidence / "demo.net").write_text("changed", encoding="utf-8")
            ok, detail = verify_manifest(evidence, result)
            self.assertFalse(ok)
            self.assertIn("清单不一致", detail)

    def test_missing_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, result = self._fixture(Path(tmp))
            write_manifest(evidence)
            (evidence / "demo.net").unlink()
            ok, detail = verify_manifest(evidence, result)
            self.assertFalse(ok)
            self.assertIn("不存在", detail)

    def test_artifact_not_in_manifest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, result = self._fixture(Path(tmp))
            write_manifest(evidence)
            (evidence / "extra.net").write_text("extra", encoding="utf-8")
            result["evidence"]["extra"] = "extra.net"
            ok, detail = verify_manifest(evidence, result)
            self.assertFalse(ok)
            self.assertIn("未纳入清单", detail)

    def test_crlf_and_lf_produce_same_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hashes = []
            for name, newline in (("lf", "\n"), ("crlf", "\r\n")):
                evidence = root / name
                evidence.mkdir()
                (evidence / "demo.net").write_bytes(("A" + newline + "B" + newline).encode("utf-8"))
                result = {"evidence": {"netlist": "demo.net"}}
                manifest = build_manifest(evidence, result)
                hashes.append(manifest["files"][0]["sha256"])
            self.assertEqual(hashes[0], hashes[1])

    def test_tampered_result_json_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, result = self._fixture(Path(tmp))
            write_manifest(evidence)
            changed = dict(result)
            changed["ok"] = True
            (evidence / "result.json").write_text(json.dumps(changed), encoding="utf-8")
            ok, detail = verify_manifest(evidence, changed)
            self.assertFalse(ok)
            self.assertIn("result.json", detail)

    def test_non_sha256_manifest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, result = self._fixture(Path(tmp))
            manifest = build_manifest(evidence, result)
            manifest["algorithm"] = "md5"
            (evidence / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            ok, detail = verify_manifest(evidence, result)
            self.assertFalse(ok)
            self.assertIn("sha256", detail)


if __name__ == "__main__":
    unittest.main()
