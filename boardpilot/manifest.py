"""SHA-256 manifest for committed evidence artifacts.

A manifest seals the bytes that were produced by a run, so an independent
acceptance pass can detect a swapped PNG/PDF/STEP even when the file still
opens and the higher-level JSON looks plausible.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

MANIFEST_NAME = "manifest.json"


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _artifact_path(evidence_dir: Path, stored: str) -> Path:
    path = Path(stored)
    return path if path.is_absolute() else evidence_dir / path.name


def build_manifest(evidence_dir: Path, result: dict[str, Any] | None = None) -> dict[str, Any]:
    evidence_dir = evidence_dir.resolve()
    if result is None:
        result = json.loads((evidence_dir / "result.json").read_text(encoding="utf-8"))

    files: list[dict[str, Any]] = []
    stored_paths: dict[str, str] = {}
    for key, stored in (result.get("evidence") or {}).items():
        if not stored:
            continue
        path = _artifact_path(evidence_dir, str(stored))
        if not path.exists():
            raise FileNotFoundError(f"产物不存在: {stored}")
        files.append({"name": path.name, "sha256": _sha256(path), "bytes": path.stat().st_size})
        stored_paths[key] = path.name

    feedback = evidence_dir / "feedback.json"
    if feedback.exists():
        files.append({"name": feedback.name, "sha256": _sha256(feedback), "bytes": feedback.stat().st_size})

    files.sort(key=lambda item: item["name"])
    return {
        "algorithm": "sha256",
        "files": files,
        "artifacts": dict(sorted(stored_paths.items())),
    }


def write_manifest(evidence_dir: Path, out: Path | None = None) -> Path:
    evidence_dir = evidence_dir.resolve()
    manifest = build_manifest(evidence_dir)
    target = out.resolve() if out else evidence_dir / MANIFEST_NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def verify_manifest(evidence_dir: Path, result: dict[str, Any]) -> tuple[bool, str]:
    evidence_dir = evidence_dir.resolve()
    path = evidence_dir / MANIFEST_NAME
    if not path.exists():
        return False, "缺少 manifest.json；无法证明产物字节未被替换"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, f"manifest.json 无法解析: {exc}"
    if manifest.get("algorithm") != "sha256":
        return False, "manifest.json 的哈希算法不是 sha256"

    entries = manifest.get("files") or []
    names = {entry.get("name") for entry in entries}
    for entry in entries:
        name = entry.get("name")
        if not name:
            return False, "manifest.json 存在空文件名"
        target = evidence_dir / name
        if not target.exists():
            return False, f"清单中的产物不存在: {name}"
        if target.stat().st_size != int(entry.get("bytes", -1)):
            return False, f"产物大小与清单不一致: {name}"
        if _sha256(target) != entry.get("sha256"):
            return False, f"产物哈希与清单不一致: {name}"

    for key, stored in (result.get("evidence") or {}).items():
        if not stored:
            continue
        expected = Path(str(stored)).name
        if expected not in names:
            return False, f"产物未纳入清单: {key} -> {expected}"
    return True, f"{len(entries)} 个产物字节与 manifest.json 一致"
