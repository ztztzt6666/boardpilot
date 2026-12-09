"""Second-round verification for `placement.board_advice`.

The advice is a geometric estimate: component body + pad boxes still do not
reveal connector slots or shields. This module turns the estimate into a
reproducible check —
run the case once, read the advice, rerun the same spec at the advised board
size in a separate evidence directory, and record whether that candidate
actually passes every check and the archived DRC.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

Runner = Callable[[Path, Path], dict[str, Any]]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def summarize(result: dict[str, Any]) -> dict[str, Any]:
    checks = result.get("checks") or {}
    failed = sorted(name for name, value in checks.items() if not value)
    auto = ((result.get("steps") or {}).get("pcb_auto") or {})
    export = ((result.get("steps") or {}).get("pcb_export") or {})
    drc = export.get("drc") or {}
    return {
        "passed": len(checks) - len(failed),
        "total": len(checks),
        "failed": failed,
        "drc_total": drc.get("totalCount"),
        "drc_after_route": auto.get("drcAfterRoute"),
        "drc_after_retry": auto.get("drcAfterRetry"),
        "spacing_after": (auto.get("placement") or {}).get("drc_spacing_after"),
    }


def candidate_spec(spec: dict[str, Any], advice: dict[str, Any]) -> dict[str, Any]:
    return candidate_spec_at(spec, int(advice["min_width"]), int(advice["min_height"]))


def candidate_spec_at(spec: dict[str, Any], width: int, height: int) -> dict[str, Any]:
    out = copy.deepcopy(spec)
    name = str(out.get("name") or "case")
    out["name"] = f"{name}_advice_{width}x{height}"
    out["board_width"] = width
    out["board_height"] = height
    return out


def _next_size(width: int, height: int, step: float = 0.1) -> tuple[int, int]:
    """Grow both sides by `step` and round up to the nearest 100 units."""
    scale = 1 + step
    return (
        int(-(-width * scale // 100) * 100),
        int(-(-height * scale // 100) * 100),
    )


def _blocking_reasons(summary: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if summary["total"] == 0:
        reasons.append("no-checks")
    if summary["failed"]:
        reasons.append("failed-checks:" + ",".join(summary["failed"]))
    if summary["drc_total"] not in (0, None):
        reasons.append(f"drc-total:{summary['drc_total']}")
    return reasons


def verify(
    spec_path: Path,
    out_dir: Path,
    runner: Runner,
    reuse_first: Path | None = None,
    board: tuple[int, int] | None = None,
    max_attempts: int = 1,
) -> dict[str, Any]:
    spec_path = Path(spec_path).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    first_dir = out_dir / "first"
    second_dir = out_dir / "second"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if board:
        spec["board_width"], spec["board_height"] = int(board[0]), int(board[1])

    if reuse_first:
        first_result = json.loads((Path(reuse_first) / "result.json").read_text(encoding="utf-8"))
    else:
        first_dir.mkdir(parents=True, exist_ok=True)
        first_spec = first_dir / "spec.json"
        first_spec.write_text(
            json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        first_result = runner(first_spec, first_dir)

    advice = (
        (((first_result.get("steps") or {}).get("pcb_auto") or {}).get("placement") or {})
        .get("board_advice")
    )
    first = summarize(first_result)
    effective_spec = first_dir / "spec.json"
    if reuse_first and not effective_spec.exists():
        effective_spec = spec_path
    report: dict[str, Any] = {
        "spec": spec_path.name,
        "spec_sha256": _sha256(effective_spec),
        "first": first,
        "advice": advice,
        "verified": None,
        "status": "no_advice",
    }
    if not advice:
        (out_dir / "advice-check.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report

    current = (
        advice.get("current_width", spec.get("board_width")),
        advice.get("current_height", spec.get("board_height")),
    )
    if current[0] is None or current[1] is None:
        report["status"] = "invalid_advice"
        report["verified"] = False
        report["reasons"] = ["advice-missing-current-size"]
        (out_dir / "advice-check.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report
    if "min_width" not in advice or "min_height" not in advice:
        report["status"] = "invalid_advice"
        report["verified"] = False
        report["reasons"] = ["advice-missing-target-size"]
        (out_dir / "advice-check.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report
    target = (int(advice["min_width"]), int(advice["min_height"]))
    if target[0] <= int(current[0]) and target[1] <= int(current[1]):
        # The geometric estimate can be a no-op: for a non-connector board the
        # area term is clamped by the current dimensions, so it cannot propose a
        # larger board. Do not claim this as a verified fix.
        report["status"] = "no_growth"
        report["verified"] = False
        report["reasons"] = ["advice-not-larger"]
        (out_dir / "advice-check.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report

    attempts: list[dict[str, Any]] = []
    width, height = target
    chosen: dict[str, Any] | None = None
    chosen_summary: dict[str, Any] | None = None
    chosen_path: Path | None = None
    last_summary: dict[str, Any] | None = None
    last_reasons: list[str] = []
    for index in range(max(1, max_attempts)):
        attempt_dir = second_dir if index == 0 else out_dir / f"second-{index + 1}"
        attempt_dir.mkdir(parents=True, exist_ok=True)
        candidate = candidate_spec_at(spec, width, height)
        candidate_path = attempt_dir / "spec.json"
        candidate_path.write_text(
            json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        result = runner(candidate_path, attempt_dir)
        summary = summarize(result)
        reasons = _blocking_reasons(summary)
        attempts.append(
            {
                "attempt": index + 1,
                "board_width": width,
                "board_height": height,
                "summary": summary,
                "blocking": reasons,
            }
        )
        last_summary = summary
        last_reasons = reasons
        if not reasons:
            chosen = candidate
            chosen_summary = summary
            chosen_path = candidate_path
            break
        if index + 1 < max_attempts:
            width, height = _next_size(width, height)

    report["attempts"] = attempts
    if chosen is None:
        report.update(
            {
                "status": "failed",
                "verified": False,
                "candidate": {
                    "board_width": attempts[-1]["board_width"],
                    "board_height": attempts[-1]["board_height"],
                    "spec_sha256": _sha256(attempt_dir / "spec.json"),
                },
                "second": last_summary,
                "reasons": last_reasons,
            }
        )
    else:
        report.update(
            {
                "status": "verified",
                "verified": True,
                "candidate": {
                    "board_width": chosen["board_width"],
                    "board_height": chosen["board_height"],
                    "spec_sha256": _sha256(chosen_path),
                },
                "second": chosen_summary,
                "reasons": [],
            }
        )
    (out_dir / "advice-check.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report
