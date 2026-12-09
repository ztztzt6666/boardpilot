"""Verify `board_advice` with a real second EDA run.

Usage:
    python scripts/verify_board_advice.py --spec demo/autocorrect/04_type_c_autocorrect.json
    python scripts/verify_board_advice.py --spec spec.json --reuse-first evidence/autocorrect-04

The first run is executed unless `--reuse-first` points at an existing evidence
directory. The second run always uses a fresh evidence directory so the check
cannot silently reuse the first run's artifacts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from boardpilot.advice_check import verify  # noqa: E402
from boardpilot.pipeline import Pipeline  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="待验证的设计 spec")
    parser.add_argument("--out", help="校验输出目录，默认 evidence/advice-check/<spec 名>")
    parser.add_argument("--reuse-first", help="复用已有的第一轮证据目录，跳过第一次运行")
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=1,
        help="建议尺寸失败后按 10%% 逐级放大重试的次数（默认 1，设为 3 可自动寻找可行尺寸）",
    )
    parser.add_argument(
        "--set-board",
        nargs=2,
        type=int,
        metavar=("WIDTH", "HEIGHT"),
        help="把 spec 的板框改成指定尺寸再作为第一轮输入，便于复现‘小板上放不下’",
    )
    args = parser.parse_args(argv)

    spec = Path(args.spec).resolve()
    out = Path(args.out).resolve() if args.out else ROOT / "evidence" / "advice-check" / spec.stem
    report = verify(
        spec,
        out,
        lambda path, evidence: Pipeline().run(path, evidence),
        reuse_first=Path(args.reuse_first).resolve() if args.reuse_first else None,
        board=tuple(args.set_board) if args.set_board else None,
        max_attempts=args.max_attempts,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] in {"failed", "no_growth"}:
        print(f"[advice-check] 未得到可验证的放大建议 ({report['status']})，详见 {out / 'advice-check.json'}", file=sys.stderr)
        return 1
    if report["status"] == "verified":
        print(f"[advice-check] 建议尺寸通过，详见 {out / 'advice-check.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
