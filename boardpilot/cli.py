"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .constraints import Lock, create_lock, eco_report
from .eda import EdaError, LcedaCLI
from .matrix import run_matrix
from .pipeline import DesignSpec, Pipeline

ROOT = Path(__file__).resolve().parents[1]


def _resolve_artifact(result_path: Path, stored: str | None) -> Path | None:
    """Resolve an evidence artifact, tolerating machine-specific absolute paths.

    Older evidence records stored absolute local paths.  On a fresh clone those
    paths do not exist, so fall back to the sibling evidence directory and the
    repository evidence tree by file name.
    """
    if not stored:
        return None
    stored_path = Path(stored)
    candidates: list[Path] = []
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


def _run(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    evidence = Path(args.evidence).resolve() if args.evidence else (
        Path.cwd() / "evidence" / spec_path.parent.name
    )
    try:
        result = Pipeline().run(spec_path, evidence)
    except EdaError as exc:
        print(f"[BoardPilot] 失败: {exc}", file=sys.stderr)
        return 1

    checks = result.get("checks", {})
    passed = sum(1 for value in checks.values() if value)
    print(f"[BoardPilot] 案例: {result['case']}")
    print(f"[BoardPilot] 工程: {result['steps']['bootstrap']['projectDir']}")
    print(f"[BoardPilot] 校核: {passed}/{len(checks)} 通过")
    print(f"[BoardPilot] 证据: {evidence / 'result.json'}")
    failed = [name for name, value in checks.items() if not value]
    if failed:
        print(f"[BoardPilot] 未通过: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(json.dumps(result.get("evidence", {}), ensure_ascii=False, indent=2))
    return 0


def _doctor() -> int:
    try:
        cli = LcedaCLI()
    except EdaError as exc:
        print(f"[BoardPilot] {exc}", file=sys.stderr)
        return 1
    print(f"[BoardPilot] CLI: {cli.executable}")
    print(f"[BoardPilot] 版本: {cli.version()}")
    print(json.dumps(cli.doctor(), ensure_ascii=False, indent=2))
    return 0


def _lock(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    spec = DesignSpec.load(spec_path)
    lock = create_lock(
        spec,
        mutable_parts=args.mutable_part or [],
        mutable_nets=args.mutable_net or [],
    )
    out = Path(args.out).resolve() if args.out else spec_path.parent / "constraints.lock.json"
    out.write_text(json.dumps(lock.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[BoardPilot] 约束锁: {out}")
    print(f"[BoardPilot] 锁定器件: {len(lock.parts)}，锁定网络: {len(lock.nets)}")
    return 0


def _eco(args: argparse.Namespace) -> int:
    report = eco_report(Path(args.base).resolve(), Path(args.new).resolve(), Path(args.lock).resolve())
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        diff = report["diff"]
        print(f"[BoardPilot] ECO: {report['base']} -> {report['new']}")
        print(f"  器件: +{diff['parts']['added']} -{diff['parts']['removed']} ~{diff['parts']['changed']}")
        print(f"  网络: +{diff['nets']['added']} -{diff['nets']['removed']} ~{diff['nets']['changed']}")
        print(f"  影响器件: {diff['impacted_parts']}")
        print(f"  需要复验: {', '.join(diff['recheck'])}")
        if report["violations"]:
            print("[BoardPilot] 约束冲突:")
            for item in report["violations"]:
                print(f"  - {item}")
        else:
            print("[BoardPilot] 约束全部保留")
    return 0 if report["ok"] else 1


def _verify(args: argparse.Namespace) -> int:
    evidence = Path(args.evidence).resolve()
    result_path = evidence / "result.json"
    if not result_path.exists():
        print(f"[BoardPilot] 缺少 {result_path}", file=sys.stderr)
        return 1
    result = json.loads(result_path.read_text(encoding="utf-8"))
    checks = result.get("checks", {})
    failed = [name for name, value in checks.items() if not value]
    missing = [
        name
        for name, path in result.get("evidence", {}).items()
        if path and _resolve_artifact(result_path, path) is None
    ]
    print(f"[BoardPilot] 案例: {result.get('case')}")
    print(f"[BoardPilot] 校核: {len(checks) - len(failed)}/{len(checks)}")
    print(f"[BoardPilot] 产物缺失: {missing or '无'}")
    if failed:
        print(f"[BoardPilot] 未通过: {', '.join(failed)}", file=sys.stderr)
    if missing:
        return 1
    return 0 if not failed else 1


def _matrix(args: argparse.Namespace) -> int:
    report = run_matrix(
        Path(args.models).resolve(),
        [Path(item).resolve() for item in args.cases],
        Path(args.out).resolve(),
        dry_run=args.dry_run,
    )
    for model, cases in report["models"].items():
        summary = ", ".join(f"{name}={info.get('status')}" for name, info in cases.items())
        print(f"[BoardPilot] {model}: {summary}")
    print(f"[BoardPilot] 矩阵报告: {Path(args.out).resolve() / 'matrix.json'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="boardpilot")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="编译一个设计案例")
    run_parser.add_argument("spec", help="案例 spec.json 路径")
    run_parser.add_argument("--evidence", help="证据输出目录")

    sub.add_parser("doctor", help="检查嘉立创EDA CLI 与桥接状态")

    lock_parser = sub.add_parser("lock", help="从 spec 生成约束锁")
    lock_parser.add_argument("spec", help="案例 spec.json 路径")
    lock_parser.add_argument("--out", help="输出路径，默认 spec 同目录 constraints.lock.json")
    lock_parser.add_argument("--mutable-part", action="append", default=[], help="允许变更的器件位号")
    lock_parser.add_argument("--mutable-net", action="append", default=[], help="允许变更的网络名")

    eco_parser = sub.add_parser("eco", help="比较两个 spec 并检查约束锁")
    eco_parser.add_argument("--base", required=True, help="变更前 spec")
    eco_parser.add_argument("--new", required=True, help="变更后 spec")
    eco_parser.add_argument("--lock", required=True, help="constraints.lock.json")
    eco_parser.add_argument("--json", action="store_true", help="输出 JSON")

    verify_parser = sub.add_parser("verify", help="离线复核证据目录")
    verify_parser.add_argument("evidence", help="evidence/<case> 目录")

    matrix_parser = sub.add_parser("matrix", help="运行多模型兼容矩阵")
    matrix_parser.add_argument("--models", default="configs/models.example.json", help="模型配置 JSON")
    matrix_parser.add_argument(
        "--cases",
        nargs="+",
        default=["cases/02_555_astable/spec.json"],
        help="测试案例 spec 列表",
    )
    matrix_parser.add_argument("--out", default="evidence/matrix", help="输出目录")
    matrix_parser.add_argument("--dry-run", action="store_true", help="只生成 prompt")

    args = parser.parse_args(argv)
    if args.command == "doctor":
        return _doctor()
    if args.command == "run":
        return _run(args)
    if args.command == "lock":
        return _lock(args)
    if args.command == "eco":
        return _eco(args)
    if args.command == "verify":
        return _verify(args)
    if args.command == "matrix":
        return _matrix(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
