"""Normalize machine-specific recorded evidence paths for fresh-clone review.

The recorded ``result.json`` files may contain absolute paths from the machine
where the evidence was generated.  Check status, checks, artifact names and
timestamps are unchanged; this script only converts stored executable/spec/artifact
references to portable names or repo-relative paths.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD_PREFIX = "E:/XZ/temp_20261203_01/boardpilot/"


def normalize_spec(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return value
    normalized = value.replace("\\", "/")
    if normalized.startswith(OLD_PREFIX):
        return normalized[len(OLD_PREFIX) :]
    path = Path(value)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return path.name
    return value


def main() -> int:
    for result_path in sorted((ROOT / "evidence").glob("**/result.json")):
        data = json.loads(result_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue

        if isinstance(data.get("cli"), str):
            data["cli"] = Path(data["cli"]).name
        data["spec"] = normalize_spec(data.get("spec"))

        bootstrap = data.get("steps", {}).get("bootstrap")
        if isinstance(bootstrap, dict) and isinstance(bootstrap.get("projectDir"), str):
            bootstrap["projectDir"] = "[local LCEDA-Pro project directory]"

        evidence = data.get("evidence")
        if isinstance(evidence, dict):
            for key, value in evidence.items():
                if isinstance(value, str):
                    evidence[key] = Path(value).name

        result_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[normalize] {result_path.relative_to(ROOT).as_posix()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
