"""Auditable repair-revalidation plan for DRC/DFM feedback.

The planner or Agent proposes a candidate repaired spec.  BoardPilot does not
pretend that proposal fixes the board: this module records the source
diagnostics, compares the candidate against the constraint lock, lists the
impacted parts/nets, and requires a second pipeline run with fresh evidence.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .constraints import eco_report
from .pipeline import _repo_display_path
from .speccheck import check_spec_data, has_error
from .spechash import normalized_spec_hash


def build_repair_plan(
    evidence_dir: Path,
    base: Path,
    new: Path,
    lock: Path,
    request: str | None = None,
    out: Path | None = None,
    second_round: Path | None = None,
) -> dict[str, Any]:
    evidence_dir = evidence_dir.resolve()
    base = base.resolve()
    new = new.resolve()
    lock = lock.resolve()

    report = eco_report(base, new, lock)
    candidate_data = json.loads(new.read_text(encoding="utf-8"))
    candidate_issues = check_spec_data(candidate_data)
    candidate_invalid = has_error(candidate_issues)
    result_path = evidence_dir / "result.json"
    feedback_path = evidence_dir / "feedback.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    feedback = json.loads(feedback_path.read_text(encoding="utf-8")) if feedback_path.exists() else {}

    source_diagnostics = feedback.get("diagnostics") or result.get("diagnostics") or []
    second_round_dir = (
        second_round.resolve()
        if second_round
        else ((out / "second-round") if out else evidence_dir / "repair")
    ).resolve()

    manifest: dict[str, Any] = {
        "version": 1,
        "request": request or "",
        "agent_boundary": (
            "BoardPilot 不自动改写 spec，也不把候选修复 spec 视为已修复；规划器/Agent 输出候选 spec 后，"
            "本计划只复核约束影响面，并要求第二轮管线生成全新证据后再验收。"
        ),
        "source_evidence": {
            "result": _repo_display_path(result_path) if result_path.exists() else None,
            "feedback": _repo_display_path(feedback_path) if feedback_path.exists() else None,
            "feedback_status": feedback.get("status"),
            "source_diagnostics": source_diagnostics,
            "source_summary": feedback.get("summary"),
        },
        "candidate": {
            "spec": _repo_display_path(new),
            "spec_sha256": normalized_spec_hash(new),
            "valid": not candidate_invalid,
            "spec_check": candidate_issues,
        },
        "revision": {
            "status": "blocked" if report["violations"] or candidate_invalid else "needs-revalidation",
            "impacted_parts": report["diff"]["impacted_parts"],
            "impacted_nets": report["diff"]["impacted_nets"],
            "layout": report["diff"].get("layout", {}),
            "recheck": report["diff"]["recheck"],
            "violations": report["violations"],
            "blocked_reasons": [
                {
                    "severity": "error",
                    "code": "LOCK_VIOLATION",
                    "message": violation,
                }
                for violation in report["violations"]
            ] + [
                {"severity": issue["severity"], "code": issue["code"], "message": issue["message"]}
                for issue in candidate_issues
                if issue["severity"] == "error"
            ],
        },
        "second_round": {
            "evidence_dir": _repo_display_path(second_round_dir),
            "required_checks": [
                "ERC",
                "DRC",
                "DFM",
                "netlist_membership",
                "BOM",
                ".eprj3_archive",
                "Gerber",
                "PickAndPlace",
            ],
            "commands": [
                f"python -m boardpilot run {_repo_display_path(new)} --evidence {_repo_display_path(second_round_dir)}",
                f"python -m boardpilot verify {_repo_display_path(second_round_dir)}",
                f"python -m boardpilot feedback {_repo_display_path(second_round_dir)} --lock {_repo_display_path(lock)}",
                f"python -m boardpilot review {_repo_display_path(second_round_dir)} --matrix evidence/matrix",
            ],
            "note": "第二轮必须写入独立证据目录；不得用原始案例证据替代修复后的复验结果。",
        },
    }

    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        plan_path = out / "repair-plan.json"
        plan_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        manifest["plan"] = _repo_display_path(plan_path)
    return manifest
