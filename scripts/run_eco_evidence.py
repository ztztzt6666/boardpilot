"""Save reproducible constraint-lock and ECO evidence for the demo case."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from boardpilot.constraints import eco_report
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

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
