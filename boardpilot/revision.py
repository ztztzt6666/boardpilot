"""Revision planning: turn an ECO comparison into an auditable change plan.

BoardPilot does not pretend that a free-text request can be compiled directly
to a PCB.  The Agent/model planner produces or updates a structured spec;
this module records the original revision request, compares the old and new
spec under the constraint lock, lists impacted parts/nets and required
rechecks, and writes a machine-readable plan for later verification.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .constraints import eco_report
from .pipeline import _repo_display_path


def build_revision_plan(
    base: Path,
    new: Path,
    lock: Path,
    request: str | None = None,
    out: Path | None = None,
) -> dict[str, Any]:
    report = eco_report(base, new, lock)
    diff = report["diff"]
    manifest: dict[str, Any] = {
        "version": 1,
        "request": request or "",
        "agent_boundary": (
            "BoardPilot 负责结构化 spec 的约束检查、差异影响面、复验项和证据记录；"
            "自然语言到结构化 spec 的拆解由模型规划器或 Agent 完成。"
        ),
        "eco": report,
        "revision": {
            "status": "approved" if report["ok"] else "blocked",
            "impacted_parts": diff["impacted_parts"],
            "impacted_nets": diff["impacted_nets"],
            "recheck": diff["recheck"],
            "violations": report["violations"],
        },
        "verification": {
            "eco_command": (
                f"python -m boardpilot eco --base {report['base']} "
                f"--new {report['new']} --lock {report['lock']}"
            ),
            "review_command": "python -m boardpilot review evidence/<case>",
            "note": "改版工程重新生成证据后，应依次运行 verify 与 review，确认 DRC/DFM、网表、BOM、.eprj3 归档和制造文件。",
        },
        "artifacts": {
            "base": report["base"],
            "new": report["new"],
            "lock": report["lock"],
        },
    }

    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        plan_path = out / "revision-plan.json"
        plan_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        manifest["plan"] = _repo_display_path(plan_path)
    return manifest
