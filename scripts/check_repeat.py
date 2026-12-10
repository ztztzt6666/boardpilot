"""Audit committed repeatability reports against the runs they summarize."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _summary_from_result(result: dict[str, Any]) -> dict[str, Any]:
    checks = result.get("checks") or {}
    pcb_auto = (result.get("steps") or {}).get("pcb_auto") or {}
    export_drc = ((result.get("steps") or {}).get("pcb_export") or {}).get("drc") or {}
    return {
        "ok": bool(result.get("ok")),
        "passed": sum(1 for value in checks.values() if value),
        "total": len(checks),
        "drc_export_total": export_drc.get("totalCount"),
    }


def audit_repeat_dir(directory: Path) -> list[str]:
    directory = Path(directory)
    issues: list[str] = []
    report_path = directory / "repeat.json"
    if not report_path.is_file():
        return [f"{report_path}: missing repeat.json"]
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{report_path}: invalid JSON: {exc}"]

    runs = report.get("runs")
    times = report.get("times")
    if not isinstance(runs, list) or not isinstance(times, int):
        return [f"{report_path}: runs/times missing"]
    if times != len(runs):
        issues.append(f"{report_path}: times={times} but {len(runs)} runs")
    if not runs:
        return issues + [f"{report_path}: no runs"]

    recomputed_passed = 0
    policy = report.get("artifact_policy", "full")
    if policy not in {"full", "slim"}:
        issues.append(f"{report_path}: unknown artifact_policy={policy!r}")
    for index, run in enumerate(runs, 1):
        rel = run.get("evidence")
        if not rel:
            issues.append(f"{report_path}: run {index} has no evidence path")
            continue
        result_path = directory / rel / "result.json"
        if not result_path.is_file():
            issues.append(f"{result_path}: missing result.json")
            continue
        result = json.loads(result_path.read_text(encoding="utf-8"))
        actual = _summary_from_result(result)
        for key in ("ok", "passed", "total", "drc_export_total"):
            if run.get(key) != actual[key]:
                issues.append(
                    f"{report_path}: run {index} {key}={run.get(key)!r}, result says {actual[key]!r}"
                )
        dropped = run.get("dropped_artifacts")
        if policy == "slim":
            if not isinstance(dropped, list):
                issues.append(f"{report_path}: run {index} slims evidence without dropped_artifacts")
            else:
                for name in dropped:
                    if (directory / rel / name).exists():
                        issues.append(
                            f"{report_path}: run {index} lists {name} as dropped but it still exists"
                        )
        elif dropped:
            issues.append(f"{report_path}: run {index} is full but reports dropped artifacts")
        if actual["ok"]:
            recomputed_passed += 1

    if report.get("passed_runs") != recomputed_passed:
        issues.append(
            f"{report_path}: passed_runs={report.get('passed_runs')}, runs say {recomputed_passed}"
        )
    expected_rate = round(recomputed_passed / times, 4)
    if report.get("pass_rate") != expected_rate:
        issues.append(f"{report_path}: pass_rate={report.get('pass_rate')}, expected {expected_rate}")
    if report.get("stable") != (recomputed_passed == times):
        issues.append(f"{report_path}: stable flag does not match run results")
    return issues


def audit_repeat_root(root: Path) -> tuple[int, list[str]]:
    directories = sorted(path.parent for path in Path(root).glob("*/repeat.json"))
    issues: list[str] = []
    for directory in directories:
        issues.extend(audit_repeat_dir(directory))
    return len(directories), issues


def main() -> int:
    import sys

    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path("evidence/repeat").resolve()
    count, issues = audit_repeat_root(root)
    if issues:
        for issue in issues:
            print(f"[repeat-audit] FAIL: {issue}")
        return 1
    print(f"[repeat-audit] PASS: {count} 个重复运行目录与 result.json 一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
