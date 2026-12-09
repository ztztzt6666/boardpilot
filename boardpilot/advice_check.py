"""Second-round verification for `placement.board_advice`.

The advice is a geometric estimate: pad-centre boxes do not reveal connector
slots or shields. This module turns the estimate into a reproducible check —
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
    width = int(advice["min_width"])
    height = int(advice["min_height"])
    out = copy.deepcopy(spec)
    name = str(out.get("name") or "case")
    out["name"] = f"{name}_advice_{width}x{height}"
    out["board_width"] = width
    out["board_height"] = height
    return out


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

    current = (advice.get("current_width"), advice.get("current_height"))
    target = (int(advice["min_width"]), int(advice["min_height"]))
    if target[0] <= current[0] and target[1] <= current[1]:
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

    candidate = candidate_spec(spec, advice)
    second_dir.mkdir(parents=True, exist_ok=True)
    candidate_path = second_dir / "spec.json"
    candidate_path.write_text(
        json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    second_result = runner(candidate_path, second_dir)
    second = summarize(second_result)
    reasons = _blocking_reasons(second)
    report.update(
        {
            "status": "verified" if not reasons else "failed",
            "verified": not reasons,
            "candidate": {
                "board_width": candidate["board_width"],
                "board_height": candidate["board_height"],
                "spec_sha256": _sha256(candidate_path),
            },
            "second": second,
            "reasons": reasons,
        }
    )
    (out_dir / "advice-check.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report
