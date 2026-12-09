"""Independent placement-geometry checks.

The EDA-side audit and the Python pipeline both run in the same session, so
their overlap counts are not independent evidence.  This module reads only the
exported ``placement.json`` geometry (one body box per designator) and
re-derives the facts that can be checked offline:

* every spec designator has exactly one box;
* every box has a non-zero width and height;
* every box is inside the declared board outline;
* no two body boxes overlap.

The boxes are intentionally the *union* of the component body and its pads.
A pad-only box can have zero height and hide a package collision; the exporter
must therefore fail closed if it cannot measure a real two-dimensional box.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA = "boardpilot-placement-v1"


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def check_placement_data(
    data: Any,
    expected_refs: set[str],
    board_width: float,
    board_height: float,
) -> dict[str, Any]:
    """Recompute placement validity from raw boxes, without trusting counts."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return {"ok": False, "errors": ["placement.json 不是对象"], "warnings": []}
    if data.get("schema") != SCHEMA:
        errors.append(f"schema 不是 {SCHEMA}")
    parts = data.get("parts")
    if not isinstance(parts, list) or not parts:
        errors.append("placement.json 没有器件盒")
        return {"ok": False, "errors": errors, "warnings": warnings, "parts": 0}

    boxes: dict[str, dict[str, float]] = {}
    zero_size: list[str] = []
    outside: list[str] = []
    bad: list[str] = []
    for item in parts:
        if not isinstance(item, dict):
            bad.append("非对象器件项")
            continue
        ref = str(item.get("designator") or "")
        if not ref:
            bad.append("缺 designator")
            continue
        if ref in boxes:
            errors.append(f"器件重复: {ref}")
            continue
        min_x = _number(item.get("minX"))
        max_x = _number(item.get("maxX"))
        min_y = _number(item.get("minY"))
        max_y = _number(item.get("maxY"))
        if min_x is None or max_x is None or min_y is None or max_y is None:
            bad.append(ref)
            continue
        if max_x <= min_x + 0.01 or max_y <= min_y + 0.01:
            zero_size.append(ref)
        if min_x < 0 or min_y < 0 or max_x > board_width or max_y > board_height:
            outside.append(ref)
        boxes[ref] = {"minX": min_x, "maxX": max_x, "minY": min_y, "maxY": max_y}

    if bad:
        errors.append("盒字段无效: " + ", ".join(sorted(set(bad))))
    if zero_size:
        errors.append("盒宽/高为 0 或接近 0: " + ", ".join(sorted(set(zero_size))))
    if outside:
        errors.append("盒超出板框: " + ", ".join(sorted(set(outside))))
    if expected_refs and set(boxes) != expected_refs:
        missing = sorted(expected_refs - set(boxes))
        extra = sorted(set(boxes) - expected_refs)
        if missing:
            errors.append("缺少器件盒: " + ", ".join(missing))
        if extra:
            errors.append("多出器件盒: " + ", ".join(extra))

    overlaps: list[str] = []
    overlap_count = 0
    refs = sorted(boxes)
    for index, ref_a in enumerate(refs):
        a = boxes[ref_a]
        for ref_b in refs[index + 1:]:
            b = boxes[ref_b]
            overlap_x = min(a["maxX"], b["maxX"]) - max(a["minX"], b["minX"])
            overlap_y = min(a["maxY"], b["maxY"]) - max(a["minY"], b["minY"])
            if overlap_x > 0 and overlap_y > 0:
                overlap_count += 1
                if len(overlaps) < 8:
                    overlaps.append(f"{ref_a}/{ref_b}")
    if overlaps:
        errors.append("本体盒重叠: " + ", ".join(overlaps))

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "parts": len(boxes),
        "overlaps": overlap_count,
        "outside": len(outside),
        "zero_size": len(zero_size),
        "missing": sorted(expected_refs - set(boxes)),
    }


def check_placement_file(
    path: Path,
    expected_refs: set[str],
    board_width: float,
    board_height: float,
) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "errors": [f"placement.json 无法解析: {exc}"], "warnings": [], "parts": 0}
    return check_placement_data(data, expected_refs, board_width, board_height)
