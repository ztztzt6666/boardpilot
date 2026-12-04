"""Check repository compliance with the contest submission requirements."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
        else:
            failed = [name for name, value in checks.items() if not value]
            warnings.append(f"{spec.parent.name}: 未通过 {failed}")

    if len(passing) < 3:
        errors.append(f"全链路通过案例不足 3 个（当前 {len(passing)}: {passing}）")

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
