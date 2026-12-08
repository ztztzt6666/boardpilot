"""Audit the committed repair cycle: real failing round 1 -> plan -> real round 2.

The EDA runs happen once on a machine with the JLCEDA Pro CLI; this script
re-checks the committed evidence offline so CI and reviewers can see that the
"DRC/DFM feedback -> repaired spec -> second-round revalidation" loop actually
ran instead of being a plan-only artefact.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from boardpilot.spechash import normalized_spec_hash  # noqa: E402

ROUND1 = ROOT / "evidence/repair/round1"
ROUND2 = ROOT / "evidence/repair/round2"
PLAN = ROOT / "evidence/repair/repair-plan.json"
CYCLE = ROOT / "evidence/repair/cycle.json"
CANDIDATE = ROOT / "demo/repair/candidate_spec.json"
ROUND1_SPEC = ROOT / "demo/repair/round1_spec.json"

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        failures.append(message)


def load(path: Path) -> dict:
    check(path.exists(), f"缺少 {path.relative_to(ROOT)}")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> int:
    round1 = load(ROUND1 / "result.json")
    round1_feedback = load(ROUND1 / "feedback.json")
    repair_plan = load(PLAN)
    round2 = load(ROUND2 / "result.json")
    round2_review = load(ROUND2 / "review.json")
    round2_feedback = load(ROUND2 / "feedback.json")
    cycle = load(CYCLE)

    # Round 1 must be a real failure, not a claimed one.
    check(round1.get("ok") is False, "第一轮 result.ok 不是 false")
    drc = (round1.get("steps") or {}).get("pcb_export", {}).get("drc") or {}
    check(
        drc.get("state") == "failed" or int(drc.get("totalCount") or 0) > 0,
        "第一轮没有记录 PCB DRC 失败",
    )
    check(bool(round1.get("diagnostics")), "第一轮没有结构化诊断")
    errors = [item for item in round1.get("diagnostics") or [] if item.get("severity") == "error"]
    check(len(errors) >= 1, "第一轮没有 error 级诊断")
    check(
        round1_feedback.get("status") == "blocked",
        "第一轮反馈状态不是 blocked",
    )
    check(
        normalized_spec_hash(ROUND1_SPEC) == round1.get("spec_sha256"),
        "第一轮 spec 哈希与证据不一致",
    )

    # The plan must compare the candidate and refuse to call it fixed.
    revision = repair_plan.get("revision") or {}
    check(revision.get("status") == "needs-revalidation", "修复计划状态不是 needs-revalidation")
    check(bool(repair_plan.get("candidate", {}).get("valid")), "候选 spec 预检未通过")
    check(
        repair_plan.get("candidate", {}).get("spec_sha256") == normalized_spec_hash(CANDIDATE),
        "计划中的候选 spec 哈希与文件不一致",
    )
    check("DRC" in (revision.get("recheck") or []), "修复计划没有要求重跑 DRC")
    layout = revision.get("layout") or {}
    check("placement" in layout, "修复计划没有记录布局策略变化")
    second = (repair_plan.get("second_round") or {}).get("evidence_dir", "")
    check("evidence/repair/round2" in second, f"计划未指向第二轮证据目录: {second}")

    # Round 2 must be a real rerun of the candidate spec that passes.
    check(round2.get("ok") is True, "第二轮 result.ok 不是 true")
    check(
        round2.get("spec_sha256") == normalized_spec_hash(CANDIDATE),
        "第二轮运行的 spec 哈希与候选 spec 不一致",
    )
    pcb_auto = (round2.get("steps") or {}).get("pcb_auto") or {}
    check(
        pcb_auto.get("drcAfterRoute") is True or pcb_auto.get("drcAfterRetry") is True,
        "第二轮布线后 DRC 闸门未通过",
    )
    placement = pcb_auto.get("placement") or {}
    check(not placement.get("skipped"), "第二轮仍有器件被布局跳过")
    expected_parts = len(json.loads(CANDIDATE.read_text(encoding="utf-8"))["parts"])
    check(
        int(placement.get("placed") or 0) >= expected_parts,
        f"第二轮布局器件数不足: {placement.get('placed')} < {expected_parts}",
    )
    failures_in_checks = [
        name for name, value in (round2.get("checks") or {}).items() if value is not True
    ]
    check(not failures_in_checks, f"第二轮校核未全通过: {failures_in_checks}")
    drc2 = (round2.get("steps") or {}).get("pcb_export", {}).get("drc") or {}
    check(drc2.get("state") == "passed" or int(drc2.get("totalCount") or 0) == 0, "第二轮 PCB DRC 未通过")
    check(
        (round2_review.get("summary") or {}).get("readiness") == "pass",
        "第二轮验收记分卡未通过",
    )
    check(round2_feedback.get("status") != "blocked", "第二轮反馈仍为 blocked")

    # The cycle summary ties both rounds and the plan together.
    check(cycle.get("round1", {}).get("spec_sha256") == round1.get("spec_sha256"), "cycle.json 第一轮哈希不一致")
    check(cycle.get("round2", {}).get("spec_sha256") == round2.get("spec_sha256"), "cycle.json 第二轮哈希不一致")
    check(
        cycle.get("round2", {}).get("review_score") == (round2_review.get("summary") or {}).get("score"),
        "cycle.json 第二轮得分与 review.json 不一致",
    )
    check(cycle.get("round1", {}).get("ok") is False, "cycle.json 未记录第一轮失败")
    check(cycle.get("round2", {}).get("ok") is True, "cycle.json 未记录第二轮通过")

    if failures:
        print("[repair-cycle] FAIL")
        for item in failures:
            print(f"  - {item}")
        return 1
    checks_total = len(round2.get("checks") or {})
    print(
        "[repair-cycle] PASS: 第一轮 "
        f"{len(errors)} 个 error 诊断 -> 计划 {revision.get('status')} -> "
        f"第二轮 {checks_total} 项校核通过，"
        f"记分卡 {(round2_review.get('summary') or {}).get('score')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
