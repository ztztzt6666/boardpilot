"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .constraints import Lock, create_lock, eco_report
from .eda import EdaError, LcedaCLI
from .pipeline import DesignSpec, Pipeline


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

    args = parser.parse_args(argv)
    if args.command == "doctor":
        return _doctor()
    if args.command == "run":
        return _run(args)
    if args.command == "lock":
        return _lock(args)
    if args.command == "eco":
        return _eco(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
