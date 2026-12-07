"""Validate case specs without requiring the EDA client (CI friendly)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases"

sys.path.insert(0, str(ROOT))
from boardpilot.speccheck import check_spec_data, has_error


def check_spec(path: Path) -> tuple[list[str], list[str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    issues = check_spec_data(data)
    errors = [
        f"{path.name}: [{item['code']}] {item['message']}"
        for item in issues
        if item["severity"] == "error"
    ]
    warnings = [
        f"{path.name}: [{item['code']}] {item['message']}"
        for item in issues
        if item["severity"] == "warning"
    ]
    return errors, warnings


def main() -> int:
    specs = sorted(CASES.glob("*/spec.json"))
    if len(specs) < 3:
        print(f"expected >= 3 cases, found {len(specs)}", file=sys.stderr)
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    for spec in specs:
        spec_errors, spec_warnings = check_spec(spec)
        errors.extend(spec_errors)
        warnings.extend(spec_warnings)
        print(f"checked {spec.relative_to(ROOT)}")

    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"all {len(specs)} specs valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
