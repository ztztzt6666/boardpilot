"""Save reproducible constraint-lock and ECO evidence for the demo case."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from boardpilot.constraints import eco_report
from boardpilot.revision import build_revision_plan

CASE = ROOT / "cases" / "04_type_c_555"
OUT = ROOT / "evidence" / "eco"


def main() -> int:
    reports = {
        "eco-report.json": eco_report(
            CASE / "spec.json",
            CASE / "spec.eco.json",
            CASE / "constraints.lock.json",
        ),
        "violation-report.json": eco_report(
            CASE / "spec.json",
            CASE / "spec.violation.json",
            CASE / "constraints.lock.json",
        ),
    }

    OUT.mkdir(parents=True, exist_ok=True)
    for name, report in reports.items():
        (OUT / name).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[eco-evidence] {(OUT / name).relative_to(ROOT).as_posix()}")

    plan = build_revision_plan(
        CASE / "spec.json",
        CASE / "spec.eco.json",
        CASE / "constraints.lock.json",
        request="把 R2 由 100kΩ 改为 4.7kΩ，提高 555 闪烁频率；锁定其余器件、网络和板框。",
        out=OUT,
    )
    print(f"[eco-evidence] {plan['plan']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
