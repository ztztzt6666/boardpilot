"""Run the repair cycle end to end on a machine with the JLCEDA Pro CLI.

Round 1 builds a deliberately unplaced board and records a real DRC/PNP failure.
The candidate spec only switches to deterministic shelf placement; the repair
planner refuses to treat that as a fix, and round 2 re-runs the whole pipeline
under the same constraint lock before verify/feedback/review accept it.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
sys.path.insert(0, str(ROOT))

from boardpilot.spechash import normalized_spec_hash  # noqa: E402

ROUND1 = ROOT / "evidence/repair/round1"
ROUND2 = ROOT / "evidence/repair/round2"
PLAN_OUT = ROOT / "evidence/repair"
ROUND1_SPEC = ROOT / "demo/repair/round1_spec.json"
CANDIDATE = ROOT / "demo/repair/candidate_spec.json"
LOCK = ROOT / "demo/repair/constraints.lock.json"
REQUEST = (
    "器件按原理图坐标导入后未布局直接布线，PNP 超出板框且 20 个焊盘未连通；"
    "候选修复仅加入确定性货架布局，板框与器件/网络保持不变"
)

commands: list[str] = []


def run(label: str, args: list[str], expect: int = 0) -> dict:
    command = [PYTHON, "-m", "boardpilot", *args]
    commands.append(" ".join(command))
    print(f"\n[repair-cycle] {label}\n  $ {' '.join(command)}", flush=True)
    started = time.time()
    started_at = now()
    proc = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    elapsed = round(time.time() - started, 2)
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.stderr.strip():
        print(proc.stderr.strip(), file=sys.stderr)
    if proc.returncode != expect:
        raise SystemExit(
            f"[repair-cycle] {label} 返回 {proc.returncode}，期望 {expect}"
        )
    return {"exit": proc.returncode, "duration_s": elapsed, "started_at": started_at, "finished_at": now()}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def mtime_iso(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def main() -> int:
    cycle_started = time.time()
    timings: dict[str, float] = {}

    timings["round1"] = run(
        "round 1: unplaced board (expected failure)",
        ["run", str(ROUND1_SPEC), "--evidence", "evidence/repair/round1"],
        expect=1,
    )["duration_s"]
    timings["feedback1"] = run(
        "round 1: planner feedback",
        ["feedback", "evidence/repair/round1", "--lock", str(LOCK)],
        expect=1,
    )["duration_s"]
    timings["plan"] = run(
        "repair plan",
        [
            "repair",
            "--evidence",
            "evidence/repair/round1",
            "--base",
            str(ROUND1_SPEC),
            "--new",
            str(CANDIDATE),
            "--lock",
            str(LOCK),
            "--request",
            REQUEST,
            "--out",
            "evidence/repair",
            "--second-round",
            "evidence/repair/round2",
        ],
    )["duration_s"]
    timings["round2"] = run(
        "round 2: repaired spec",
        ["run", str(CANDIDATE), "--evidence", "evidence/repair/round2"],
    )["duration_s"]
    timings["verify"] = run(
        "round 2: verify", ["verify", "evidence/repair/round2"]
    )["duration_s"]
    timings["feedback2"] = run(
        "round 2: feedback",
        ["feedback", "evidence/repair/round2", "--lock", str(LOCK)],
    )["duration_s"]
    timings["review"] = run(
        "round 2: review",
        [
            "review",
            "evidence/repair/round2",
            "--matrix",
            "evidence/matrix",
            "--out",
            "evidence/repair/round2/review.json",
        ],
    )["duration_s"]

    round1 = load(ROUND1 / "result.json")
    round2 = load(ROUND2 / "result.json")
    review2 = load(ROUND2 / "review.json")
    feedback1 = load(ROUND1 / "feedback.json")
    feedback2 = load(ROUND2 / "feedback.json")
    plan = load(PLAN_OUT / "repair-plan.json")

    drc1 = (round1.get("steps") or {}).get("pcb_export", {}).get("drc") or {}
    drc2 = (round2.get("steps") or {}).get("pcb_export", {}).get("drc") or {}
    placement2 = ((round2.get("steps") or {}).get("pcb_auto") or {}).get("placement") or {}

    cycle = {
        "version": 1,
        "scenario": "repair-demo",
        "request": REQUEST,
        "generated_at": now(),
        "duration_s": round(time.time() - cycle_started, 2),
        "commands": commands,
        "round1": {
            "evidence": "evidence/repair/round1",
            "spec": "demo/repair/round1_spec.json",
            "spec_sha256": round1.get("spec_sha256"),
            "ok": round1.get("ok"),
            "drc_state": drc1.get("state"),
            "drc_violations": drc1.get("totalCount"),
            "diagnostics_errors": len(
                [item for item in round1.get("diagnostics") or [] if item.get("severity") == "error"]
            ),
            "feedback_status": feedback1.get("status"),
            "cli": round1.get("cli"),
            "cli_version": round1.get("cli_version"),
            "finished_at": mtime_iso(ROUND1 / "result.json"),
        },
        "plan": {
            "path": "evidence/repair/repair-plan.json",
            "status": (plan.get("revision") or {}).get("status"),
            "recheck": (plan.get("revision") or {}).get("recheck"),
            "layout": (plan.get("revision") or {}).get("layout"),
            "candidate_spec_sha256": (plan.get("candidate") or {}).get("spec_sha256"),
            "second_round_evidence": (plan.get("second_round") or {}).get("evidence_dir"),
        },
        "round2": {
            "evidence": "evidence/repair/round2",
            "spec": "demo/repair/candidate_spec.json",
            "spec_sha256": round2.get("spec_sha256"),
            "candidate_spec_sha256": normalized_spec_hash(CANDIDATE),
            "ok": round2.get("ok"),
            "checks_total": len(round2.get("checks") or {}),
            "checks_failed": [
                name for name, value in (round2.get("checks") or {}).items() if value is not True
            ],
            "drc_state": drc2.get("state"),
            "drc_after_route": ((round2.get("steps") or {}).get("pcb_auto") or {}).get("drcAfterRoute"),
            "placement_strategy": placement2.get("strategy"),
            "placement_parts": placement2.get("placed"),
            "placement_skipped": placement2.get("skipped"),
            "feedback_status": feedback2.get("status"),
            "review_status": (review2.get("summary") or {}).get("readiness"),
            "review_score": (review2.get("summary") or {}).get("score"),
            "cli": round2.get("cli"),
            "cli_version": round2.get("cli_version"),
            "finished_at": mtime_iso(ROUND2 / "result.json"),
        },
        "timings_s": timings,
    }
    out = PLAN_OUT / "cycle.json"
    out.write_text(json.dumps(cycle, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[repair-cycle] 闭环摘要: {out.relative_to(ROOT)}")

    audit = subprocess.run(
        [PYTHON, "scripts/check_repair_cycle.py"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    return audit.returncode


if __name__ == "__main__":
    raise SystemExit(main())
