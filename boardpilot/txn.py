"""Project-scoped write transaction with a journal and rollback.

The EDA project is a folder-backed ``.eprj3`` directory, so a run can snapshot
the whole tree before it starts writing and restore it byte-for-byte if a later
stage fails.  That matters because a failed run used to leave a half-wired
project behind: the next attempt reused the skeleton and inherited whatever the
broken run had already written.

Design:
- ``begin`` copies the tree into a sibling journal directory and hashes every
  file, so rollback can prove it restored the exact bytes.
- ``commit`` re-hashes the tree, records which files changed, and drops the
  snapshot.
- ``rollback`` deletes files the run created, restores the originals, and
  verifies the hashes before reporting success.

The journal itself is plain JSON so a reviewer can diff a failed run without
reopening the editor.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path
from typing import Any

JOURNAL_DIRNAME = ".boardpilot-txn"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_hashes(root: Path) -> dict[str, str]:
    """Hash every regular file under ``root``, keyed by POSIX relative path."""
    result: dict[str, str] = {}
    if not root.exists():
        return result
    for path in sorted(root.rglob("*")):
        if path.is_file():
            result[path.relative_to(root).as_posix()] = _sha256(path)
    return result


class Transaction:
    """Snapshot a project directory, journal the run, and commit or roll back."""

    def __init__(self, project_dir: Path) -> None:
        self.project_dir = Path(project_dir)
        self.id = f"txn-{int(time.time() * 1000)}"
        self.root = self.project_dir.parent / JOURNAL_DIRNAME / self.id
        self.snapshot = self.root / "snapshot"
        self.started_at = time.time()
        self.pre_hashes: dict[str, str] = {}
        self.pre_file_count = 0
        self.steps: list[dict[str, Any]] = []
        self.state = "open"
        self._begun = False

    def begin(self) -> "Transaction":
        self.root.mkdir(parents=True, exist_ok=True)
        if self.snapshot.exists():
            shutil.rmtree(self.snapshot)
        shutil.copytree(self.project_dir, self.snapshot, symlinks=True)
        self.pre_hashes = tree_hashes(self.project_dir)
        self.pre_file_count = len(self.pre_hashes)
        self._begun = True
        self._flush()
        return self

    def note(self, step: str, status: str = "ok", detail: str | None = None) -> None:
        entry: dict[str, Any] = {
            "step": step,
            "status": status,
            "at": round(time.time() - self.started_at, 3),
        }
        if detail:
            entry["detail"] = detail
        self.steps.append(entry)
        self._flush()

    def notes_from_steps(self, steps: dict[str, Any]) -> None:
        """Journal one entry per pipeline stage, preserving execution order."""
        for name, payload in steps.items():
            status = "ok"
            detail = None
            if isinstance(payload, dict):
                if payload.get("error"):
                    status, detail = "error", str(payload["error"])[:200]
                elif payload.get("skipped"):
                    status, detail = "skipped", str(payload["skipped"])[:200]
            entry = {"step": name, "status": status, "at": None}
            if detail:
                entry["detail"] = detail
            self.steps.append(entry)

    def _diff(self) -> dict[str, list[str]]:
        post = tree_hashes(self.project_dir)
        added = sorted(set(post) - set(self.pre_hashes))
        removed = sorted(set(self.pre_hashes) - set(post))
        changed = sorted(
            name
            for name in set(post) & set(self.pre_hashes)
            if post[name] != self.pre_hashes[name]
        )
        return {"added": added, "changed": changed, "removed": removed}

    def commit(self) -> dict[str, Any]:
        diff = self._diff()
        self.state = "committed"
        journal = {
            "id": self.id,
            "state": self.state,
            "project_dir": self.project_dir.name,
            "duration_s": round(time.time() - self.started_at, 2),
            "files_before": self.pre_file_count,
            "files_after": len(tree_hashes(self.project_dir)),
            "diff": diff,
            "steps": self.steps,
        }
        self._flush(journal)
        if self.snapshot.exists():
            shutil.rmtree(self.snapshot, ignore_errors=True)
        return {k: journal[k] for k in ("id", "state", "files_before", "files_after", "diff")}

    def rollback(self, error: str | None = None) -> dict[str, Any]:
        if not self._begun:
            return {"id": self.id, "state": "not-started", "error": error}
        diff = self._diff()
        # Delete everything the run created, then restore the snapshot, so
        # files that existed before are never merged with new ones.
        for name in diff["added"]:
            target = self.project_dir / name
            if target.exists():
                target.unlink()
        if self.snapshot.exists():
            shutil.copytree(self.snapshot, self.project_dir, dirs_exist_ok=True, symlinks=True)
        restored = tree_hashes(self.project_dir)
        verified = restored == self.pre_hashes
        self.state = "rolled-back" if verified else "rollback-mismatch"
        journal = {
            "id": self.id,
            "state": self.state,
            "error": error,
            "duration_s": round(time.time() - self.started_at, 2),
            "verified": verified,
            "diff": diff,
            "steps": self.steps,
        }
        self._flush(journal)
        if verified and self.snapshot.exists():
            shutil.rmtree(self.snapshot, ignore_errors=True)
        return {k: journal[k] for k in ("id", "state", "verified", "diff")}

    def _flush(self, journal: dict[str, Any] | None = None) -> None:
        if not self.root.exists():
            return
        payload = journal or {
            "id": self.id,
            "state": self.state,
            "project_dir": self.project_dir.name,
            "steps": self.steps,
        }
        (self.root / "journal.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
