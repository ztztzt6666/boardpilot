"""Audit the committed board-advice second-round report offline.

The EDA runs happen on a machine with the JLCEDA Pro CLI; CI only sees the
summary in `evidence/advice-check/*.json`. This script re-checks that the summary
is internally consistent, so a hand-edited or truncated report cannot claim
`verified` without the corresponding first/second-round facts.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "advice-check"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def audit(directory: Path) -> list[str]:
    failures: list[str] = []
    reports = sorted(directory.glob("*.json"))
    if not reports:
        return ["缺少 advice-check/*.json"]
    for path in reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        name = path.name
        advice = report.get("advice") or {}
        first = report.get("first") or {}
        second = report.get("second") or {}
        candidate = report.get("candidate") or {}

        def check(condition: bool, message: str) -> None:
            if not condition:
                failures.append(f"{name}: {message}")

        check(report.get("status") == "verified", "status 不是 verified")
        check(report.get("verified") is True, "verified 不是 true")
        check(not report.get("reasons"), f"仍记录了阻塞原因 {report.get('reasons')}")

        check(bool(HEX64.match(str(report.get("spec_sha256") or ""))), "spec_sha256 不是 64 位十六进制")
        check(
            bool(HEX64.match(str(candidate.get("spec_sha256") or ""))),
            "candidate.spec_sha256 不是 64 位十六进制",
        )
        check(
            report.get("spec_sha256") != candidate.get("spec_sha256"),
            "第一轮与候选 spec 哈希相同，说明板框没有变化",
        )

        width = int(advice.get("min_width") or 0)
        height = int(advice.get("min_height") or 0)
        current_width = int(advice.get("current_width") or 0)
        current_height = int(advice.get("current_height") or 0)
        reason = advice.get("reason")
        reserve = advice.get("connector_reserve") or {}

        check(reason in {"oversize", "density"}, f"reason 不是 oversize/density: {reason}")
        check(width > 0 and height > 0, "建议尺寸缺失")
        check(
            (current_width, current_height) != (width, height),
            "当前板框已等于建议尺寸，二次验证没有意义",
        )
        check(
            width >= current_width and height >= current_height
            and (width > current_width or height > current_height),
            "建议尺寸没有相对当前板框放大",
        )
        candidate_width = int(candidate.get("board_width") or 0)
        candidate_height = int(candidate.get("board_height") or 0)
        check(
            candidate_width >= width and candidate_height >= height,
            "候选板框小于建议尺寸",
        )

        attempts = report.get("attempts")
        if attempts is not None:
            check(bool(attempts), "attempts 为空")
            if attempts:
                check(
                    (int(attempts[0].get("board_width") or 0), int(attempts[0].get("board_height") or 0))
                    == (width, height),
                    "第一次尝试的板框不等于建议尺寸",
                )
                dims = [
                    (int(item.get("board_width") or 0), int(item.get("board_height") or 0))
                    for item in attempts
                ]
                check(
                    all(a[0] < b[0] and a[1] < b[1] for a, b in zip(dims, dims[1:])),
                    "attempts 尺寸没有严格递增",
                )
                check(dims[-1] == (candidate_width, candidate_height), "attempts 末次板框与 candidate 不一致")

        oversize = advice.get("oversize") or []
        if reason == "oversize":
            check(bool(oversize), "oversize 建议没有列出超框器件")
            # A non-connector wide part can be oversize without needing a width
            # reserve; only density is forbidden from widening.
        elif reason == "density":
            check(not oversize, "density 建议不应列出超框器件")
            check(
                int(reserve.get("width") or 0) == 0,
                "density 建议不应加宽（3400 加宽到 3600 实测反而失败）",
            )

        check(
            int(first.get("total") or 0) > 0 and int(first.get("passed") or 0) < int(first.get("total") or 0),
            "第一轮没有记录失败，建议来源不成立",
        )
        check(
            int(second.get("total") or 0) == int(first.get("total") or 0),
            "两轮校核项数量不一致",
        )
        check(
            int(second.get("passed") or 0) == int(second.get("total") or 0) and not second.get("failed"),
            "第二轮并未全部通过",
        )
        check(int(second.get("drc_total") or 0) == 0, "第二轮归档 DRC 不为 0")
        check(
            second.get("drc_after_route") is True or second.get("drc_after_retry") is True,
            "第二轮布线后 DRC 闸门未通过",
        )
    return failures


def main() -> int:
    failures = audit(EVIDENCE)
    if failures:
        print("[advice-cycle] FAIL")
        for item in failures:
            print(f"  - {item}")
        return 1
    print(f"[advice-cycle] PASS: {len(list(EVIDENCE.glob('*.json')))} 份建议复验报告内部一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
