"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .eda import EdaError, LcedaCLI
from .pipeline import Pipeline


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="boardpilot")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="编译一个设计案例")
    run_parser.add_argument("spec", help="案例 spec.json 路径")
    run_parser.add_argument("--evidence", help="证据输出目录")

    sub.add_parser("doctor", help="检查嘉立创EDA CLI 与桥接状态")

    args = parser.parse_args(argv)
    if args.command == "doctor":
        return _doctor()
    if args.command == "run":
        return _run(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
