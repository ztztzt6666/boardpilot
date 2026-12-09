"""Constraint lock and incremental ECO analysis.

The lock file captures design intent that must survive changes:
board size, required parts, required nets and external interfaces.
An ECO report compares two specs and flags any locked intent that changed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .pipeline import DesignSpec, _repo_display_path


@dataclass
class Lock:
    version: int
    project: str
    board: dict[str, float]
    parts: dict[str, dict[str, Any]]
    nets: dict[str, list[str]]
    interfaces: list[str]
    mutable_parts: list[str]
    mutable_nets: list[str]

    @classmethod
    def load(cls, path: Path) -> "Lock":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            version=int(data.get("version", 1)),
            project=data.get("project", ""),
            board=data.get("board", {}),
            parts=data.get("parts", {}),
            nets=data.get("nets", {}),
            interfaces=data.get("interfaces", []),
            mutable_parts=data.get("mutable_parts", []),
            mutable_nets=data.get("mutable_nets", []),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "project": self.project,
            "board": self.board,
            "parts": self.parts,
            "nets": self.nets,
            "interfaces": self.interfaces,
            "mutable_parts": self.mutable_parts,
            "mutable_nets": self.mutable_nets,
        }


def create_lock(
    spec: DesignSpec,
    mutable_parts: list[str] | None = None,
    mutable_nets: list[str] | None = None,
    interfaces: list[str] | None = None,
) -> Lock:
    if interfaces is None:
        interfaces = [part.ref for part in spec.parts if part.ref.startswith("J")]
    return Lock(
        version=1,
        project=spec.name,
        board={"width": spec.board_width, "height": spec.board_height},
        parts={part.ref: {"lcsc": part.lcsc} for part in spec.parts},
        nets={net.name: list(net.pins) for net in spec.nets},
        interfaces=interfaces,
        mutable_parts=mutable_parts or [],
        mutable_nets=mutable_nets or [],
    )


def _pinset(pins: list[str]) -> set[str]:
    return {pin.strip() for pin in pins}


def check_lock(lock: Lock, spec: DesignSpec) -> list[str]:
    """Return human-readable violations of the locked design intent."""
    violations: list[str] = []
    parts = {part.ref: part for part in spec.parts}
    nets = {net.name: net for net in spec.nets}

    for ref, info in lock.parts.items():
        if ref in lock.mutable_parts:
            continue
        if ref not in parts:
            violations.append(f"锁定器件被删除: {ref}")
            continue
        if info.get("lcsc") and parts[ref].lcsc != info["lcsc"]:
            violations.append(
                f"锁定器件被替换: {ref} ({info['lcsc']} -> {parts[ref].lcsc})"
            )

    for name, pins in lock.nets.items():
        if name in lock.mutable_nets:
            continue
        if name not in nets:
            violations.append(f"锁定网络被删除: {name}")
            continue
        if _pinset(nets[name].pins) != _pinset(pins):
            added = sorted(_pinset(nets[name].pins) - _pinset(pins))
            removed = sorted(_pinset(pins) - _pinset(nets[name].pins))
            detail = []
            if added:
                detail.append("新增 " + ", ".join(added))
            if removed:
                detail.append("移除 " + ", ".join(removed))
            violations.append(f"锁定网络连接变化: {name} ({'; '.join(detail)})")

    board = lock.board or {}
    if "width" in board and float(board["width"]) != float(spec.board_width):
        violations.append(f"锁定板宽变化: {board['width']} -> {spec.board_width}")
    if "height" in board and float(board["height"]) != float(spec.board_height):
        violations.append(f"锁定板高变化: {board['height']} -> {spec.board_height}")

    for ref in lock.interfaces:
        if ref not in parts:
            violations.append(f"锁定接口被删除: {ref}")

    return violations


def diff_specs(base: DesignSpec, new: DesignSpec) -> dict[str, Any]:
    base_parts = {part.ref: part for part in base.parts}
    new_parts = {part.ref: part for part in new.parts}
    base_nets = {net.name: net for net in base.nets}
    new_nets = {net.name: net for net in new.nets}

    added_parts = sorted(set(new_parts) - set(base_parts))
    removed_parts = sorted(set(base_parts) - set(new_parts))
    changed_parts = sorted(
        ref
        for ref in set(base_parts) & set(new_parts)
        if base_parts[ref].lcsc != new_parts[ref].lcsc
        or (base_parts[ref].x, base_parts[ref].y) != (new_parts[ref].x, new_parts[ref].y)
    )

    added_nets = sorted(set(new_nets) - set(base_nets))
    removed_nets = sorted(set(base_nets) - set(new_nets))
    changed_nets = sorted(
        name
        for name in set(base_nets) & set(new_nets)
        if _pinset(base_nets[name].pins) != _pinset(new_nets[name].pins)
    )

    impacted_parts = set(changed_parts) | set(added_parts) | set(removed_parts)
    for name in changed_nets:
        for pin_ref in _pinset(base_nets[name].pins) | _pinset(new_nets[name].pins):
            impacted_parts.add(pin_ref.split(".", 1)[0])
    for name in removed_nets:
        for pin_ref in _pinset(base_nets[name].pins):
            impacted_parts.add(pin_ref.split(".", 1)[0])

    checks = ["ERC"]

    def _need(name: str) -> None:
        if name not in checks:
            checks.append(name)

    layout_before = {
        "placement": base.pcb_placement,
        "board_margin": base.board_margin,
        "board_gap": base.board_gap,
        "board": [base.board_width, base.board_height],
    }
    layout_after = {
        "placement": new.pcb_placement,
        "board_margin": new.board_margin,
        "board_gap": new.board_gap,
        "board": [new.board_width, new.board_height],
    }
    layout_changes = {
        key: {"before": layout_before[key], "after": layout_after[key]}
        for key in layout_before
        if layout_before[key] != layout_after[key]
    }
    if layout_changes:
        # A layout-policy change moves every footprint, so it is board-wide.
        impacted_parts.update(base_parts)
        _need("DRC")

    if changed_nets or removed_nets or added_nets or changed_parts or added_parts or removed_parts:
        _need("DRC")
    if changed_parts or added_parts or removed_parts or (
        (base.board_width, base.board_height) != (new.board_width, new.board_height)
    ) or layout_changes:
        _need("DFM")

    return {
        "parts": {
            "added": added_parts,
            "removed": removed_parts,
            "changed": changed_parts,
        },
        "nets": {
            "added": added_nets,
            "removed": removed_nets,
            "changed": changed_nets,
        },
        "layout": layout_changes,
        "impacted_parts": sorted(impacted_parts),
        "impacted_nets": sorted(set(changed_nets) | set(added_nets) | set(removed_nets)),
        "recheck": checks,
    }


def eco_report(base_path: Path, new_path: Path, lock_path: Path) -> dict[str, Any]:
    base = DesignSpec.load(base_path)
    new = DesignSpec.load(new_path)
    lock = Lock.load(lock_path)
    diff = diff_specs(base, new)
    violations = check_lock(lock, new)
    return {
        "base": _repo_display_path(base_path),
        "new": _repo_display_path(new_path),
        "lock": _repo_display_path(lock_path),
        "diff": diff,
        "violations": violations,
        "ok": not violations,
    }
