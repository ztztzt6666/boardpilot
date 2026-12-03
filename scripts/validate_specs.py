"""Validate case specs without requiring the EDA client (CI friendly)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases"


def check_spec(path: Path) -> list[str]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))

    for key in ("name", "parts", "nets"):
        if key not in data:
            errors.append(f"{path.name}: missing '{key}'")

    refs = [part.get("ref") for part in data.get("parts", [])]
    if len(refs) != len(set(refs)):
        errors.append(f"{path.name}: duplicate part refs")

    for part in data.get("parts", []):
        if not part.get("lcsc", "").startswith("C"):
            errors.append(f"{path.name}: invalid LCSC id for {part.get('ref')}")

    for net in data.get("nets", []):
        for pin_ref in net.get("pins", []):
            if "." not in pin_ref:
                errors.append(f"{path.name}: invalid pin ref '{pin_ref}'")
                continue
            ref = pin_ref.split(".", 1)[0]
            if ref not in refs:
                errors.append(f"{path.name}: net {net.get('name')} references unknown part {ref}")

    return errors


def main() -> int:
    specs = sorted(CASES.glob("*/spec.json"))
    if len(specs) < 3:
        print(f"expected >= 3 cases, found {len(specs)}", file=sys.stderr)
        return 1

    errors: list[str] = []
    for spec in specs:
        errors.extend(check_spec(spec))
        print(f"checked {spec.relative_to(ROOT)}")

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"all {len(specs)} specs valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
