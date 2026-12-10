"""Pre-flight checks for the mechanical envelope of a PCB.

BoardPilot's board width/height are stored in mil, while enclosure and mounting
holes are naturally described in millimetres.  These checks catch a board that
cannot physically fit its case, a mounting hole that breaks the outline, or two
holes that overlap before an EDA session is opened.
"""

from __future__ import annotations

from typing import Any

MIL_TO_MM = 0.0254
MM_TO_MIL = 1 / MIL_TO_MM
VALID_KEEPOUT_SIDES = {"left", "right", "top", "bottom"}
# How much board area a part needs beyond its measured box: a mechanical cavity
# (slot/shield), an unknown connector, a plain through-hole lead, or nothing.
VALID_CONNECTOR_KINDS = {"slot", "lead", "unknown", "part"}


def mounting_holes_mil(mechanical: dict[str, Any] | None) -> list[dict[str, float]]:
    """Convert validated mechanical holes from millimetres to board mil."""
    if not isinstance(mechanical, dict):
        return []
    holes = mechanical.get("mounting_holes") or []
    if not isinstance(holes, list):
        return []
    converted: list[dict[str, float]] = []
    for hole in holes:
        if not isinstance(hole, dict):
            continue
        try:
            x = float(hole["x_mm"]) * MM_TO_MIL
            y = float(hole["y_mm"]) * MM_TO_MIL
            diameter = float(hole["diameter_mm"]) * MM_TO_MIL
        except (KeyError, TypeError, ValueError):
            continue
        converted.append({"x": round(x, 3), "y": round(y, 3), "diameter": round(diameter, 3)})
    return converted


def _issue(severity: str, code: str, message: str) -> dict[str, Any]:
    return {"severity": severity, "code": code, "message": message}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _board_mm(data: dict[str, Any]) -> tuple[float, float] | None:
    width = _number(data.get("board_width"))
    height = _number(data.get("board_height"))
    if width is None or height is None or width <= 0 or height <= 0:
        return None
    return width * MIL_TO_MM, height * MIL_TO_MM


def check_mechanical(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return mechanical errors for a spec that declares a ``mechanical`` block.

    No block means no opinion: existing cases remain unchanged.  Once a block
    is declared, both enclosure dimensions are required so a half-specified
    envelope cannot silently pass.
    """
    if not bool(data.get("pcb", False)):
        return []
    mechanical = data.get("mechanical")
    if mechanical is None:
        return []
    if not isinstance(mechanical, dict):
        return [_issue("error", "MECHANICAL_NOT_OBJECT", "mechanical 必须是对象")]

    issues: list[dict[str, Any]] = []
    board = _board_mm(data)
    if board is None:
        return issues  # board-size errors are already reported by speccheck

    width_mm, height_mm = board
    edge = _number(mechanical.get("edge_clearance_mm", 1.0))
    if edge is None or edge < 0:
        issues.append(_issue("error", "INVALID_EDGE_CLEARANCE", "edge_clearance_mm 必须是非负数"))
        edge = 1.0

    enclosure_w = _number(mechanical.get("enclosure_inner_width_mm"))
    enclosure_h = _number(mechanical.get("enclosure_inner_height_mm"))
    if enclosure_w is None or enclosure_h is None:
        issues.append(
            _issue(
                "error",
                "MECHANICAL_MISSING_ENCLOSURE",
                "声明 mechanical 时必须同时给出 enclosure_inner_width_mm 和 enclosure_inner_height_mm",
            )
        )
    elif enclosure_w <= 0 or enclosure_h <= 0:
        issues.append(_issue("error", "INVALID_ENCLOSURE", "外壳内腔尺寸必须为正数"))
    elif width_mm + 2 * edge > enclosure_w + 1e-9 or height_mm + 2 * edge > enclosure_h + 1e-9:
        issues.append(
            _issue(
                "error",
                "BOARD_EXCEEDS_ENCLOSURE",
                f"板框 {width_mm:.2f}×{height_mm:.2f} mm 加 {edge:.2f} mm 边距后超过外壳内腔 "
                f"{enclosure_w:.2f}×{enclosure_h:.2f} mm",
            )
        )

    holes = mechanical.get("mounting_holes") or []
    if not isinstance(holes, list):
        issues.append(_issue("error", "INVALID_MOUNTING_HOLES", "mounting_holes 必须是数组"))
        holes = []

    normalized_holes: list[tuple[float, float, float]] = []
    for index, hole in enumerate(holes):
        if not isinstance(hole, dict):
            issues.append(_issue("error", "HOLE_NOT_OBJECT", f"第 {index + 1} 个安装孔不是对象"))
            continue
        x = _number(hole.get("x_mm"))
        y = _number(hole.get("y_mm"))
        diameter = _number(hole.get("diameter_mm"))
        if x is None or y is None or diameter is None:
            issues.append(_issue("error", "INVALID_HOLE", f"第 {index + 1} 个安装孔缺少数值 x_mm/y_mm/diameter_mm"))
            continue
        if diameter <= 0:
            issues.append(_issue("error", "INVALID_HOLE_DIAMETER", f"第 {index + 1} 个安装孔直径必须为正数"))
            continue
        radius = diameter / 2
        if x - radius < edge - 1e-9 or x + radius > width_mm - edge + 1e-9:
            issues.append(
                _issue(
                    "error",
                    "HOLE_OUTSIDE_BOARD",
                    f"安装孔 {index + 1} 的 X 范围 [{x - radius:.2f}, {x + radius:.2f}] mm 超出板框或边距",
                )
            )
        if y - radius < edge - 1e-9 or y + radius > height_mm - edge + 1e-9:
            issues.append(
                _issue(
                    "error",
                    "HOLE_OUTSIDE_BOARD",
                    f"安装孔 {index + 1} 的 Y 范围 [{y - radius:.2f}, {y + radius:.2f}] mm 超出板框或边距",
                )
            )
        normalized_holes.append((x, y, radius))

    for index, (x_a, y_a, r_a) in enumerate(normalized_holes):
        for x_b, y_b, r_b in normalized_holes[index + 1 :]:
            distance = ((x_a - x_b) ** 2 + (y_a - y_b) ** 2) ** 0.5
            if distance + 1e-9 < r_a + r_b + edge:
                issues.append(
                    _issue(
                        "error",
                        "HOLE_OVERLAP",
                        f"两个安装孔间距 {distance:.2f} mm 小于半径和加边距 {r_a + r_b + edge:.2f} mm",
                    )
                )

    keepout = mechanical.get("connector_keepout")
    if keepout is not None:
        if not isinstance(keepout, dict):
            issues.append(_issue("error", "INVALID_KEEPOUT", "connector_keepout 必须是对象"))
        else:
            side = str(keepout.get("side") or "")
            depth = _number(keepout.get("depth_mm"))
            if side not in VALID_KEEPOUT_SIDES:
                issues.append(
                    _issue(
                        "error",
                        "INVALID_KEEPOUT_SIDE",
                        f"connector_keepout.side 无效: {side or '<空>'}（可选: {', '.join(sorted(VALID_KEEPOUT_SIDES))}）",
                    )
                )
            if depth is None or depth <= 0:
                issues.append(_issue("error", "INVALID_KEEPOUT_DEPTH", "connector_keepout.depth_mm 必须为正数"))
            else:
                limit = width_mm if side in {"left", "right"} else height_mm
                if depth > limit:
                    issues.append(
                        _issue(
                            "error",
                            "KEEPOUT_EXCEEDS_BOARD",
                            f"连接器禁布深度 {depth:.2f} mm 超过对应板边长度 {limit:.2f} mm",
                        )
                    )

    kinds = mechanical.get("connector_kinds")
    if kinds is not None:
        # This is the escape hatch for a footprint whose name does not reveal a
        # cavity, so a typo must not silently fall back to "no reserve".
        if not isinstance(kinds, dict):
            issues.append(
                _issue("error", "INVALID_CONNECTOR_KINDS", "connector_kinds 必须是对象：位号 -> slot/lead/unknown/part")
            )
        else:
            refs = {str(part.get("ref")) for part in data.get("parts") or [] if isinstance(part, dict)}
            for ref, kind in kinds.items():
                name = str(ref)
                if name not in refs:
                    issues.append(
                        _issue("error", "UNKNOWN_CONNECTOR_KIND_REF", f"connector_kinds 的位号 {name} 不在 parts 中")
                    )
                if str(kind) not in VALID_CONNECTOR_KINDS:
                    issues.append(
                        _issue(
                            "error",
                            "INVALID_CONNECTOR_KIND",
                            f"{name} 的 connector_kinds 值无效: {kind}（可选: {', '.join(sorted(VALID_CONNECTOR_KINDS))}）",
                        )
                    )

    return issues


def evaluate_board_advice(
    advice: dict[str, Any] | None,
    board_width: float,
    board_height: float,
    mechanical: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Attach an enclosure verdict to a board-size recommendation.

    The advice is a minimum board size.  If that minimum plus the mechanical
    edge clearance does not fit the declared enclosure, say how much larger the
    enclosure must be instead of silently shrinking the recommendation.
    """
    if not isinstance(mechanical, dict) or not mechanical:
        return None
    edge = _number(mechanical.get("edge_clearance_mm", 1.0)) or 0.0
    enclosure_w = _number(mechanical.get("enclosure_inner_width_mm"))
    enclosure_h = _number(mechanical.get("enclosure_inner_height_mm"))
    if enclosure_w is None or enclosure_h is None:
        return {
            "configured": True,
            "fit": None,
            "reason": "enclosure_not_declared",
            "required_inner_width_mm": None,
            "required_inner_height_mm": None,
        }

    if isinstance(advice, dict):
        advised_w = _number(advice.get("min_width")) or board_width
        advised_h = _number(advice.get("min_height")) or board_height
    else:
        advised_w = board_width
        advised_h = board_height
    required_w = advised_w * MIL_TO_MM + 2 * edge
    required_h = advised_h * MIL_TO_MM + 2 * edge
    fit = required_w <= enclosure_w + 1e-9 and required_h <= enclosure_h + 1e-9
    result: dict[str, Any] = {
        "configured": True,
        "fit": fit,
        "required_inner_width_mm": round(required_w, 2),
        "required_inner_height_mm": round(required_h, 2),
        "enclosure_inner_width_mm": round(enclosure_w, 2),
        "enclosure_inner_height_mm": round(enclosure_h, 2),
        "edge_clearance_mm": round(edge, 2),
    }
    if fit:
        result["spare_width_mm"] = round(enclosure_w - required_w, 2)
        result["spare_height_mm"] = round(enclosure_h - required_h, 2)
    else:
        result["shortfall_width_mm"] = round(max(0.0, required_w - enclosure_w), 2)
        result["shortfall_height_mm"] = round(max(0.0, required_h - enclosure_h), 2)
    return result


def mechanical_report(data: dict[str, Any]) -> dict[str, Any]:
    """Summarize the mechanical envelope for the CLI and docs."""
    mechanical = data.get("mechanical")
    issues = check_mechanical(data)
    board = _board_mm(data)
    edge = 1.0
    if isinstance(mechanical, dict):
        edge_value = _number(mechanical.get("edge_clearance_mm", 1.0))
        if edge_value is not None:
            edge = edge_value
    enclosure = None
    if isinstance(mechanical, dict):
        width = _number(mechanical.get("enclosure_inner_width_mm"))
        height = _number(mechanical.get("enclosure_inner_height_mm"))
        if width is not None and height is not None:
            enclosure = {"width_mm": width, "height_mm": height}
    return {
        "configured": isinstance(mechanical, dict),
        "fit": not any(item["severity"] == "error" for item in issues),
        "board_mm": {"width_mm": round(board[0], 2), "height_mm": round(board[1], 2)} if board else None,
        "enclosure_mm": enclosure,
        "edge_clearance_mm": round(edge, 2),
        "issues": issues,
    }
