"""Physical floor for board-size advice.

The EDA-side heuristic adds a 25% area reserve and a connector-height reserve.
Those numbers are useful, but they are not a proof that a smaller board is
impossible.  This module computes a conservative lower bound from the measured
component bounding boxes: every part must fit, and the board area must be at
least the sum of the part areas.  The pipeline uses it as a floor, so a future
heuristic change cannot recommend a board smaller than the parts themselves.
"""

from __future__ import annotations

import math
from typing import Any

ROUND_TO = 100.0


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def bbox_floor(
    parts: list[dict[str, Any]],
    edge: float,
    board_width: float,
    board_height: float,
) -> dict[str, Any] | None:
    """Return a conservative minimum board size, or None without measurements."""
    if not parts:
        return None
    try:
        width = float(board_width)
        height = float(board_height)
    except (TypeError, ValueError):
        return None
    if width <= 0 or height <= 0:
        return None
    edge = max(0.0, float(edge or 0))

    max_w = 0.0
    max_h = 0.0
    bbox_area = 0.0
    for part in parts:
        if not isinstance(part, dict):
            continue
        min_x = _number(part.get("minX"))
        max_x = _number(part.get("maxX"))
        min_y = _number(part.get("minY"))
        max_y = _number(part.get("maxY"))
        if min_x is None or max_x is None or min_y is None or max_y is None:
            continue
        w = max(1.0, max_x - min_x)
        h = max(1.0, max_y - min_y)
        max_w = max(max_w, w)
        max_h = max(max_h, h)
        bbox_area += w * h
    if max_w <= 0 or max_h <= 0:
        return None

    ratio = width / height
    area_w = math.sqrt(bbox_area * ratio)
    area_h = math.sqrt(bbox_area / ratio)
    min_w = max(max_w + 2 * edge, area_w + 2 * edge)
    min_h = max(max_h + 2 * edge, area_h + 2 * edge)
    return {
        "method": "bbox_area_envelope",
        "min_width": int(math.ceil(min_w / ROUND_TO) * ROUND_TO),
        "min_height": int(math.ceil(min_h / ROUND_TO) * ROUND_TO),
        "bbox_width": round(max_w, 2),
        "bbox_height": round(max_h, 2),
        "bbox_area": round(bbox_area, 2),
        "edge": round(edge, 2),
        "parts": len(parts),
    }


def apply_packing_floor(
    advice: dict[str, Any] | None,
    parts: list[dict[str, Any]],
    edge: float,
    board_width: float,
    board_height: float,
) -> dict[str, Any] | None:
    """Attach the floor and raise an under-sized recommendation to it."""
    if not isinstance(advice, dict):
        return advice
    floor = bbox_floor(parts, edge, board_width, board_height)
    if not floor:
        return advice
    advice["packing_floor"] = floor
    current_w = _number(advice.get("min_width"))
    current_h = _number(advice.get("min_height"))
    raised = False
    if current_w is None or current_w < floor["min_width"]:
        advice["min_width"] = floor["min_width"]
        raised = True
    if current_h is None or current_h < floor["min_height"]:
        advice["min_height"] = floor["min_height"]
        raised = True
    if raised:
        advice["floor_applied"] = True
        advice["note"] = (
            str(advice.get("note") or "")
            + f"；已抬到器件包围盒物理下界 {floor['min_width']}×{floor['min_height']}"
        )
    else:
        advice["floor_applied"] = False
        advice["note"] = (
            str(advice.get("note") or "")
            + f"；包围盒物理下界 {floor['min_width']}×{floor['min_height']}"
        )
    return advice
