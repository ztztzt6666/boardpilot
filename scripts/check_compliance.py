"""Check repository compliance with the contest submission requirements."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from boardpilot.speccheck import check_spec_data, has_error
from boardpilot.spechash import normalized_spec_hash

HASHTAG = "#嘉立创EDA AI生态热身赛"


def resolve_artifact(result_path: Path, stored: str | None) -> Path | None:
    if not stored:
        return None
    stored_path = Path(stored)
    candidates = []
    if stored_path.is_absolute():
        candidates.append(stored_path)
    else:
        candidates.append(ROOT / stored_path)
    candidates.extend(
        [
            result_path.parent / stored_path.name,
            ROOT / "evidence" / result_path.parent.name / stored_path.name,
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    readme = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else ""
    if HASHTAG not in readme:
        errors.append(f"README.md 缺少参赛话题 {HASHTAG}")
    if "验收表" not in readme:
        errors.append("README.md 缺少验收表")

    required_docs = [
        "docs/reproduction.md",
        "docs/architecture.md",
        "docs/demo-script.md",
        "docs/submission-checklist.md",
        "evidence/README.md",
        "LICENSE",
    ]
    for rel in required_docs:
        if not (ROOT / rel).exists():
            errors.append(f"缺少文件: {rel}")

    specs = sorted((ROOT / "cases").glob("*/spec.json"))
    if len(specs) < 3:
        errors.append(f"可运行案例不足 3 个（当前 {len(specs)}）")

    passing: list[str] = []
    for spec in specs:
        spec_data = json.loads(spec.read_text(encoding="utf-8"))
        spec_issues = check_spec_data(spec_data)
        if has_error(spec_issues):
            for issue in spec_issues:
                if issue["severity"] == "error":
                    errors.append(f"{spec.parent.name}: [{issue['code']}] {issue['message']}")

        evidence = ROOT / "evidence" / spec.parent.name / "result.json"
        if not evidence.exists():
            warnings.append(f"{spec.parent.name}: 无 result.json")
            continue
        result = json.loads(evidence.read_text(encoding="utf-8"))
        checks = result.get("checks", {})
        if not checks:
            warnings.append(f"{spec.parent.name}: result.json 无 checks")
            continue
        if all(checks.values()):
            passing.append(spec.parent.name)
            for key in ("netlist", "bom", "png"):
                path = result.get("evidence", {}).get(key)
                if not path or resolve_artifact(evidence, path) is None:
                    errors.append(f"{spec.parent.name}: 缺少 {key} 产物")
            review_path = evidence.parent / "review.json"
            if not review_path.exists():
                errors.append(f"{spec.parent.name}: 缺少 review.json 验收记分卡")
            else:
                review = json.loads(review_path.read_text(encoding="utf-8"))
                if review.get("summary", {}).get("readiness") != "pass":
                    errors.append(f"{spec.parent.name}: review.json 验收未通过")
        else:
            failed = [name for name, value in checks.items() if not value]
            warnings.append(f"{spec.parent.name}: 未通过 {failed}")

    if len(passing) < 3:
        errors.append(f"全链路通过案例不足 3 个（当前 {len(passing)}: {passing}）")

    repair_plan = ROOT / "evidence" / "eco" / "repair-plan.json"
    if repair_plan.exists():
        plan = json.loads(repair_plan.read_text(encoding="utf-8"))
        candidate = plan.get("candidate", {})
        candidate_spec = candidate.get("spec")
        candidate_path = ROOT / candidate_spec if candidate_spec else None
        if not candidate_path or not candidate_path.exists():
            errors.append(f"repair-plan 引用了不存在的候选 spec: {candidate_spec}")
        else:
            actual_hash = normalized_spec_hash(candidate_path)
            if candidate.get("spec_sha256") != actual_hash:
                errors.append("repair-plan 候选 spec 哈希与当前文件不一致")
        if candidate.get("valid") is False:
            errors.append("repair-plan 候选 spec 预检未通过")
    else:
        warnings.append("缺少 evidence/eco/repair-plan.json 修复复验计划")

    try:
        count = subprocess.run(
            ["git", "rev-list", "--count", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        print(f"[compliance] git commits: {count}")
    except Exception:
        warnings.append("无法读取 git 提交数（可能尚未初始化）")

    print(f"[compliance] cases: {len(specs)}，全链路通过: {len(passing)} {passing}")
    for item in warnings:
        print(f"[compliance] WARN: {item}")
    for item in errors:
        print(f"[compliance] ERROR: {item}")
    if errors:
        return 1
    print("[compliance] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
