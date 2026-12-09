"""Offline spec consistency checks used before opening the EDA client.

These checks do not replace ERC/DRC/DFM.  They catch deterministic mistakes
that would otherwise waste a desktop session: duplicate designators, unknown
pins, the same pin assigned to two nets, a no-connect pin that is also wired,
or a single-pin signal net that would be left floating.
"""

from __future__ import annotations

import math
from typing import Any

from .mechanical import check_mechanical

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

VALID_NET_KINDS = {"signal", "power", "ground"}
VALID_PCB_PLACEMENT = {"auto", "shelf", "none", "autocorrect"}
KNOWN_EXPORT_KEYS = {"netlist", "bom", "png"}


def _issue(
    severity: str,
    code: str,
    message: str,
    *,
    part: str | None = None,
    net: str | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {"severity": severity, "code": code, "message": message}
    if part:
        item["part"] = part
    if net:
        item["net"] = net
    return item


def check_spec_data(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return error/warning issues found in a parsed BoardPilot spec dict."""
    issues: list[dict[str, Any]] = []

    for required in ("name", "parts", "nets"):
        if required not in data:
            issues.append(_issue(SEVERITY_ERROR, "MISSING_FIELD", f"缺少必填字段: {required}"))

    parts = data.get("parts")
    nets = data.get("nets")
    if not isinstance(parts, list) or not isinstance(nets, list):
        return issues

    if not parts:
        issues.append(_issue(SEVERITY_ERROR, "EMPTY_PARTS", "spec 至少需要一个器件"))
    if not nets:
        issues.append(_issue(SEVERITY_ERROR, "EMPTY_NETS", "spec 至少需要一个网络"))

    refs: list[str] = []
    positions: list[tuple[str, float, float]] = []
    for index, part in enumerate(parts):
        if not isinstance(part, dict):
            issues.append(_issue(SEVERITY_ERROR, "PART_NOT_OBJECT", f"第 {index + 1} 个器件不是对象"))
            continue
        ref = str(part.get("ref") or "")
        lcsc = str(part.get("lcsc") or "")
        if not ref:
            issues.append(_issue(SEVERITY_ERROR, "MISSING_REF", f"第 {index + 1} 个器件缺少位号"))
        elif ref in refs:
            issues.append(_issue(SEVERITY_ERROR, "DUPLICATE_REF", f"器件位号重复: {ref}", part=ref))
        refs.append(ref)

        if not lcsc.startswith("C"):
            issues.append(
                _issue(SEVERITY_ERROR, "INVALID_LCSC", f"器件 {ref} 的立创编号无效: {lcsc or '<空>'}", part=ref)
            )
        coords: dict[str, float] = {}
        for coord in ("x", "y"):
            value = part.get(coord)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                issues.append(
                    _issue(SEVERITY_ERROR, "INVALID_COORD", f"器件 {ref} 的 {coord} 不是数值", part=ref)
                )
            else:
                number = float(value)
                coords[coord] = number
                if number < 0:
                    issues.append(
                        _issue(
                            SEVERITY_ERROR,
                            "INVALID_COORD",
                            f"器件 {ref} 的 {coord} 不能为负数",
                            part=ref,
                        )
                    )
        if "x" in coords and "y" in coords:
            positions.append((ref, coords["x"], coords["y"]))

    known_refs = set(refs)
    for index, (ref_a, x_a, y_a) in enumerate(positions):
        for ref_b, x_b, y_b in positions[index + 1 :]:
            distance = math.hypot(x_a - x_b, y_a - y_b)
            if distance == 0:
                issues.append(
                    _issue(
                        SEVERITY_ERROR,
                        "PART_OVERLAP",
                        f"器件 {ref_a} 与 {ref_b} 坐标完全重合",
                        part=ref_a,
                    )
                )
            elif distance < 40:
                issues.append(
                    _issue(
                        SEVERITY_WARNING,
                        "PART_NEAR_OVERLAP",
                        f"器件 {ref_a} 与 {ref_b} 距离过近（{distance:.1f}），可能在原理图上重叠",
                        part=ref_a,
                    )
                )

    net_names: list[str] = []
    pin_to_nets: dict[str, list[str]] = {}
    no_connect = data.get("no_connect") or []
    if not isinstance(no_connect, list):
        no_connect = []
    no_connect_pins = {str(pin) for pin in no_connect}

    for net in nets:
        if not isinstance(net, dict):
            issues.append(_issue(SEVERITY_ERROR, "NET_NOT_OBJECT", "网络不是对象"))
            continue
        name = str(net.get("name") or "")
        if not name:
            issues.append(_issue(SEVERITY_ERROR, "MISSING_NET_NAME", "存在缺少名称的网络"))
        elif name in net_names:
            issues.append(_issue(SEVERITY_ERROR, "DUPLICATE_NET", f"网络名重复: {name}", net=name))
        net_names.append(name)

        kind = str(net.get("kind") or "signal")
        if kind not in VALID_NET_KINDS:
            issues.append(
                _issue(
                    SEVERITY_ERROR,
                    "INVALID_NET_KIND",
                    f"网络 {name} 的 kind 无效: {kind}",
                    net=name,
                )
            )

        pins = net.get("pins")
        if not isinstance(pins, list) or not pins:
            issues.append(_issue(SEVERITY_ERROR, "EMPTY_NET_PINS", f"网络 {name} 缺少引脚", net=name))
            continue

        seen_pins: set[str] = set()
        for pin_ref in pins:
            pin = str(pin_ref)
            if "." not in pin:
                issues.append(
                    _issue(SEVERITY_ERROR, "INVALID_PIN_REF", f"引脚格式应为 位号.引脚: {pin}", net=name)
                )
                continue
            ref, _pin_name = pin.split(".", 1)
            if ref not in known_refs:
                issues.append(
                    _issue(SEVERITY_ERROR, "UNKNOWN_PART_PIN", f"网络 {name} 引用未知器件: {ref}", net=name)
                )
            if pin in seen_pins:
                issues.append(
                    _issue(SEVERITY_ERROR, "DUPLICATE_NET_PIN", f"网络 {name} 重复连接 {pin}", net=name)
                )
            seen_pins.add(pin)
            pin_to_nets.setdefault(pin, []).append(name)

        if len(pins) == 1 and kind == "signal":
            issues.append(
                _issue(
                    SEVERITY_WARNING,
                    "FLOATING_SIGNAL_PIN",
                    f"单引脚信号网络 {name} 可能悬空；若为有意预留，请使用 no_connect 并在说明中记录",
                    net=name,
                )
            )

    for pin in sorted(no_connect_pins):
        if "." not in pin:
            issues.append(_issue(SEVERITY_ERROR, "INVALID_NO_CONNECT", f"无连接引脚格式无效: {pin}"))
            continue
        ref, _pin_name = pin.split(".", 1)
        if ref not in known_refs:
            issues.append(_issue(SEVERITY_ERROR, "UNKNOWN_NO_CONNECT_PART", f"无连接项引用未知器件: {ref}", part=ref))
        if pin in pin_to_nets:
            issues.append(
                _issue(
                    SEVERITY_ERROR,
                    "NO_CONNECT_WIRED",
                    f"引脚 {pin} 同时标记 no_connect 并接入网络: {', '.join(pin_to_nets[pin])}",
                    part=ref,
                )
            )

    for pin, net_list in sorted(pin_to_nets.items()):
        if len(net_list) > 1:
            issues.append(
                _issue(
                    SEVERITY_ERROR,
                    "PIN_MULTIPLE_NETS",
                    f"引脚 {pin} 被分配到多个网络: {', '.join(net_list)}",
                    part=pin.split(".", 1)[0],
                    net=", ".join(net_list),
                )
            )

    exports = data.get("exports") or {}
    if not isinstance(exports, dict):
        issues.append(_issue(SEVERITY_ERROR, "INVALID_EXPORTS", "exports 必须是对象"))
    else:
        for key in exports:
            if key not in KNOWN_EXPORT_KEYS:
                issues.append(_issue(SEVERITY_WARNING, "UNKNOWN_EXPORT", f"未识别的导出项: {key}"))

    if bool(data.get("pcb", False)):
        width = data.get("board_width")
        height = data.get("board_height")
        if not isinstance(width, (int, float)) or not isinstance(height, (int, float)):
            issues.append(_issue(SEVERITY_ERROR, "PCB_MISSING_BOARD_SIZE", "PCB 案例必须提供数值板宽和板高"))
        elif float(width) <= 0 or float(height) <= 0:
            issues.append(_issue(SEVERITY_ERROR, "INVALID_BOARD_SIZE", "板框尺寸必须为正数"))

        placement = data.get("pcb_placement", "auto")
        if placement not in VALID_PCB_PLACEMENT:
            issues.append(
                _issue(
                    SEVERITY_ERROR,
                    "INVALID_PCB_PLACEMENT",
                    f"pcb_placement 无效: {placement}（可选: {', '.join(sorted(VALID_PCB_PLACEMENT))}）",
                )
            )
        if placement == "autocorrect":
            # The containment/overlap pass works in board units; a margin below
            # the 1.18 mm outline clearance still trips Safe Spacing after routing.
            margin = data.get("contain_margin", 150)
            clearance = data.get("overlap_clearance", 30)
            if not isinstance(margin, (int, float)) or float(margin) < 60:
                issues.append(
                    _issue(
                        SEVERITY_WARNING,
                        "SMALL_CONTAIN_MARGIN",
                        f"contain_margin={margin} 低于 60，焊盘可能压到板框边线导致 Safe Spacing",
                    )
                )
            if not isinstance(clearance, (int, float)) or float(clearance) < 0:
                issues.append(_issue(SEVERITY_ERROR, "INVALID_OVERLAP_CLEARANCE", "overlap_clearance 不能为负数"))

        issues.extend(check_mechanical(data))

    return issues


def has_error(issues: list[dict[str, Any]]) -> bool:
    return any(item["severity"] == SEVERITY_ERROR for item in issues)
