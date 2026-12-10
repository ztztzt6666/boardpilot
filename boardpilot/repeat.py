"""Repeatability check for a design case.

EDA routing is not a deterministic function: the same spec can produce a
different DRC result on a later run.  A single green run is useful evidence,
but it is not a pass-rate measurement.  This module runs the same spec N times
in separate evidence directories and records the spread, so a recommendation
is not mistaken for a guarantee.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from .spechash import normalized_spec_hash

Runner = Callable[[Path, Path], dict[str, Any]]

# A repeat run exists to measure whether the checks and DRC stay the same, not
# to keep a second copy of multi-megabyte manufacturing files.  Slim mode keeps
# the machine-readable evidence plus the board picture and drops the binary
# exports, which live once in the canonical evidence directory.
SLIM_KEEP = {"result.json", "feedback.json"}


def slim_evidence(evidence: Path) -> list[str]:
    """Delete bulky artifacts from one repeat run and report what was removed."""
    removed: list[str] = []
    for path in sorted(Path(evidence).rglob("*")):
        if not path.is_file():
            continue
        name = path.name
        if name in SLIM_KEEP:
            continue
        if name.endswith("_pcb.png") or name.endswith("_schematic.png"):
            continue
        if name.endswith("_placement.json"):
            continue
        removed.append(str(path.relative_to(evidence).as_posix()))
        path.unlink()
    return removed


def summarize_result(result: dict[str, Any]) -> dict[str, Any]:
    checks = result.get("checks") or {}
    total = len(checks)
    passed = sum(1 for value in checks.values() if value)
    failed = sorted(name for name, value in checks.items() if not value)
    pcb_auto = (result.get("steps") or {}).get("pcb_auto") or {}
    placement = pcb_auto.get("placement") or {}
    advice = placement.get("board_advice") or {}
    floor = advice.get("packing_floor") if isinstance(advice, dict) else None
    export_drc = ((result.get("steps") or {}).get("pcb_export") or {}).get("drc") or {}
    return {
        "ok": bool(result.get("ok")),
        "passed": passed,
        "total": total,
        "failed": failed,
        "drc_after_route": pcb_auto.get("drcAfterRoute"),
        "drc_after_retry": pcb_auto.get("drcAfterRetry"),
        "drc_export_total": export_drc.get("totalCount"),
        "board_advice": {
            "min_width": advice.get("min_width"),
            "min_height": advice.get("min_height"),
            "reason": advice.get("reason"),
        }
        if isinstance(advice, dict) and advice
        else None,
        "packing_floor": floor,
        "duration_s": result.get("duration_s"),
    }


def repeat_case(
    spec_path: Path,
    out_dir: Path,
    runner: Runner,
    times: int = 2,
    slim: bool = False,
) -> dict[str, Any]:
    if times < 2:
        raise ValueError("times must be at least 2")
    spec_path = Path(spec_path).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    runs: list[dict[str, Any]] = []
    for index in range(1, times + 1):
        evidence = out_dir / f"run-{index}"
        removed: list[str] = []
        try:
            result = runner(spec_path, evidence)
            summary = summarize_result(result)
            if slim:
                removed = slim_evidence(evidence)
        except Exception as exc:
            # A single failed run must not destroy the whole repeatability
            # report.  Record the exception as a failed run so the caller can
            # still see which round broke and why.
            summary = {
                "ok": False,
                "passed": 0,
                "total": 0,
                "failed": ["run-error"],
                "error": f"{type(exc).__name__}: {exc}",
                "drc_after_route": None,
                "drc_after_retry": None,
                "drc_export_total": None,
                "board_advice": None,
                "packing_floor": None,
                "duration_s": None,
            }
        summary["run"] = index
        summary["evidence"] = str(evidence.relative_to(out_dir))
        if slim:
            summary["dropped_artifacts"] = removed
        runs.append(summary)

    passed_runs = sum(1 for run in runs if run["ok"])
    check_values = [run["passed"] for run in runs]
    drc_values = [run["drc_export_total"] for run in runs if isinstance(run["drc_export_total"], int)]
    report = {
        "spec": spec_path.name,
        "spec_sha256": normalized_spec_hash(spec_path),
        "times": times,
        "artifact_policy": "slim" if slim else "full",
        "passed_runs": passed_runs,
        "pass_rate": round(passed_runs / times, 4),
        "stable": passed_runs == times,
        "checks": {
            "min": min(check_values) if check_values else None,
            "max": max(check_values) if check_values else None,
        },
        "drc_export_total": {
            "min": min(drc_values) if drc_values else None,
            "max": max(drc_values) if drc_values else None,
        },
        "runs": runs,
    }
    (out_dir / "repeat.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report
