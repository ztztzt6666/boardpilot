"""Adversarial audit: look at the repo the way a picky external reviewer would.

Each rule is deterministic and names the file it is unhappy about, so the
polish loop can fix one thing at a time instead of hand-waving "make it better".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from boardpilot.spechash import normalized_spec_hash  # noqa: E402

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
CODE_PATH_RE = re.compile(r"`([^`\n]+)`")
CLI_CMD_RE = re.compile(r"python -m boardpilot ([a-z-]+)")
ABS_PATH_RE = re.compile(r"[A-Za-z]:\\\\?[^\s\"']+|/(?:Users|home|tmp)/[^\s\"']+")

findings: list[dict[str, object]] = []


def add(severity: str, rule: str, where: str, message: str, fix: str) -> None:
    findings.append(
        {"severity": severity, "rule": rule, "where": where, "message": message, "fix": fix}
    )


def markdown_files() -> list[Path]:
    files = [ROOT / "README.md", ROOT / "evidence" / "README.md"]
    files.extend(sorted((ROOT / "docs").glob("*.md")))
    files.extend(sorted((ROOT / "demo").glob("*/README.md")))
    return [path for path in files if path.exists()]


def check_links() -> None:
    for path in markdown_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for target in LINK_RE.findall(text):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            clean = target.split("#", 1)[0]
            if not clean:
                continue
            resolved = (path.parent / clean).resolve()
            if not resolved.exists():
                add(
                    "error",
                    "dead-link",
                    str(path.relative_to(ROOT)),
                    f"链接目标不存在: {target}",
                    "修正链接或补上目标文件",
                )


def check_absolute_paths() -> None:
    for path in ROOT.glob("evidence/**/*.json"):
        text = path.read_text(encoding="utf-8", errors="replace")
        if ABS_PATH_RE.search(text):
            add(
                "error",
                "absolute-path",
                str(path.relative_to(ROOT)),
                "证据里出现本机绝对路径，换机器无法复现",
                "改为仓库相对路径",
            )


def check_cli_commands() -> None:
    import boardpilot.cli as cli

    # Read the real parser instead of keeping a hand-written list here: the list
    # is exactly the kind of thing that silently drifts when a command is added.
    parser = cli.build_parser()
    known = set()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            known.update(action.choices)
    for path in markdown_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for command in CLI_CMD_RE.findall(text):
            if command not in known:
                add(
                    "error",
                    "unknown-cli",
                    str(path.relative_to(ROOT)),
                    f"文档里的 boardpilot 子命令不存在: {command}",
                    "改成真实子命令或删除该示例",
                )


def check_freehand_evidence() -> None:
    """A freehand run is only evidence if its plan and artifacts still match."""

    for path in sorted(ROOT.glob("evidence/**/freehand.json")):
        try:
            summary = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            add("error", "freehand-json", str(path.relative_to(ROOT)), f"无法解析: {exc}", "重跑")
            continue
        where = str(path.relative_to(ROOT))
        plan = summary.get("plan")
        if plan:
            plan_path = ROOT / plan
            if not plan_path.is_file():
                add("error", "freehand-plan", where, f"计划文件不存在: {plan}", "修正路径")
            else:
                # Normalized like freehand.py: git checks text out as CRLF on
                # Windows, and the plan's content is what must match.
                digest = hashlib.sha256(plan_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                if digest != summary.get("plan_sha256"):
                    add(
                        "error",
                        "freehand-plan",
                        where,
                        "计划已改动，证据过期",
                        "按当前计划重跑 freehand 并重跑 accept",
                    )
        for name, digest in (summary.get("artifacts") or {}).items():
            artifact = path.parent / name
            if not artifact.is_file():
                add("error", "freehand-artifact", where, f"产物缺失: {name}", "重跑")
            elif hashlib.sha256(artifact.read_bytes()).hexdigest() != digest:
                add("error", "freehand-artifact", where, f"产物哈希不一致: {name}", "重跑或重新收集")


def check_version() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version = "([^"]+)"', pyproject, re.M)
    init = (ROOT / "boardpilot" / "__init__.py").read_text(encoding="utf-8")
    init_version = re.search(r'__version__ = "([^"]+)"', init)
    if not version or not init_version or version.group(1) != init_version.group(1):
        add(
            "error",
            "version-mismatch",
            "pyproject.toml / boardpilot/__init__.py",
            "两处版本号不一致",
            "同步版本号",
        )


def check_case_evidence() -> None:
    for spec_path in sorted((ROOT / "cases").glob("*/spec.json")):
        case = spec_path.parent.name
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        result_path = ROOT / "evidence" / case / "result.json"
        if not result_path.exists():
            add("error", "missing-result", f"evidence/{case}", "没有 result.json", "重跑该案例")
            continue
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if result.get("spec_sha256") != normalized_spec_hash(spec_path):
            add(
                "error",
                "stale-spec-hash",
                f"evidence/{case}/result.json",
                "result.json 的 spec 哈希与当前 spec 不一致，证据已过期",
                "重新运行该案例并提交新证据",
            )
        failed = [name for name, value in (result.get("checks") or {}).items() if value is not True]
        declared = set()
        declared_path = spec_path.parent / "known_issues.json"
        if declared_path.exists():
            declared = set(json.loads(declared_path.read_text(encoding="utf-8")).get("checks") or [])
        undeclared = [name for name in failed if name not in declared]
        if undeclared:
            add("error", "failed-checks", f"evidence/{case}", f"未通过校核: {undeclared}", "修复后重跑")
        elif failed:
            add("warn", "declared-failure", f"evidence/{case}", f"已声明失败项: {failed}", "按 known_issues.json 说明跟进")
        review_path = ROOT / "evidence" / case / "review.json"
        if not review_path.exists():
            add("error", "missing-review", f"evidence/{case}", "缺少 review.json", "重跑 review")
            continue
        review = json.loads(review_path.read_text(encoding="utf-8"))
        if (review.get("summary") or {}).get("readiness") != "pass":
            if declared:
                add("warn", "declared-review-not-pass", f"evidence/{case}/review.json", "记分卡有已声明失败项", "按 known_issues.json 说明跟进")
            else:
                add("error", "review-not-pass", f"evidence/{case}/review.json", "记分卡未通过", "修复失败项")


def check_repair_cycle() -> None:
    cycle_path = ROOT / "evidence" / "repair" / "cycle.json"
    if not cycle_path.exists():
        add("error", "missing-cycle", "evidence/repair", "修复闭环摘要缺失", "跑 run_repair_cycle.py")
        return
    cycle = json.loads(cycle_path.read_text(encoding="utf-8"))
    result2 = json.loads((ROOT / "evidence" / "repair" / "round2" / "result.json").read_text(encoding="utf-8"))
    if cycle.get("round2", {}).get("spec_sha256") != normalized_spec_hash(ROOT / "demo/repair/candidate_spec.json"):
        add("error", "cycle-hash", "evidence/repair/cycle.json", "闭环记录的候选哈希过期", "重跑闭环")
    checks_total = len(result2.get("checks") or {})
    if cycle.get("round2", {}).get("checks_total") != checks_total:
        add("error", "cycle-checks", "evidence/repair/cycle.json", "闭环校核数与 result 不一致", "重跑闭环")
    for name in ("round1", "round2"):
        block = cycle.get(name) or {}
        if not block.get("finished_at") or not block.get("cli_version"):
            add("error", "cycle-metadata", "evidence/repair/cycle.json", f"{name} 缺少时间或 CLI 版本", "重跑闭环")


def check_tests_presence() -> None:
    modules = {
        path.stem
        for path in (ROOT / "boardpilot").glob("*.py")
        if path.stem not in {"__init__", "__main__"}
    }
    test_names = {path.stem[len("test_"):] for path in (ROOT / "tests").glob("test_*.py")}
    untested = sorted(
        module for module in modules if not any(name.startswith(module) for name in test_names)
    )
    if untested:
        add(
            "warn",
            "untested-modules",
            "tests/",
            f"没有直接测试的模块: {', '.join(untested)}",
            "为其中风险最高的模块补测试",
        )


def check_doc_claims() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    numbers = {
        "BoardBench": "1.00",
    }
    for label, expected in numbers.items():
        if expected not in readme:
            add("warn", "claim-drift", "README.md", f"{label} 的数字不再出现（{expected}）", "同步文档数字")
    for rel in re.findall(r"`((?:evidence|scripts|docs|demo)/[^`]+)`", readme):
        if any(char in rel for char in "*<>{}"):
            continue
        if not (ROOT / rel).exists():
            add("warn", "doc-path", "README.md", f"文档引用的路径不存在: {rel}", "修正路径")


def check_demo_specs() -> None:
    from boardpilot.speccheck import check_spec_data, has_error

    for spec_path in sorted((ROOT / "demo").glob("**/*.json")):
        data = json.loads(spec_path.read_text(encoding="utf-8"))
        # Constraint locks also carry parts/nets, but as dicts keyed by ref.
        if not isinstance(data.get("parts"), list) or not isinstance(data.get("nets"), list):
            continue
        if "name" not in data:
            continue
        issues = check_spec_data(data)
        if has_error(issues):
            codes = sorted({issue["code"] for issue in issues if issue["severity"] == "error"})
            add(
                "error",
                "invalid-demo-spec",
                str(spec_path.relative_to(ROOT)),
                f"演示 spec 自身有错误: {codes}",
                "修正 spec，别让演示靠坏输入跑通",
            )


def check_scripts_compile() -> None:
    """Every helper script must at least be syntactically valid."""
    for path in sorted((ROOT / "scripts").glob("*.py")):
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except SyntaxError as exc:
            add(
                "error",
                "script-syntax",
                str(path.relative_to(ROOT)),
                f"脚本语法错误: {exc}",
                "修复语法",
            )


def check_large_files() -> None:
    # 3D STEP exports are legitimate evidence; only flag files that would bloat
    # the repository beyond a normal single-artifact size.
    for path in ROOT.glob("evidence/**/*"):
        if path.is_file() and path.stat().st_size > 12 * 1024 * 1024:
            add(
                "info",
                "large-evidence",
                str(path.relative_to(ROOT)),
                "单个证据文件超过 12MB，仓库会持续膨胀",
                "考虑压缩或改为 Release 附件",
            )


def main() -> int:
    check_links()
    check_absolute_paths()
    check_cli_commands()
    check_freehand_evidence()
    check_version()
    check_case_evidence()
    check_repair_cycle()
    check_tests_presence()
    check_demo_specs()
    check_scripts_compile()
    check_doc_claims()
    check_large_files()

    rank = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda item: (rank[item["severity"]], item["rule"], item["where"]))
    out = ROOT / "report" / "polish-findings.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"findings": findings}, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = [item for item in findings if item["severity"] == "error"]
    for item in findings:
        print(f"[polish] {item['severity'].upper():5} {item['rule']:18} {item['where']}: {item['message']}")
    print(f"[polish] {len(errors)} error / {len(findings) - len(errors)} warn -> {out.relative_to(ROOT)}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

