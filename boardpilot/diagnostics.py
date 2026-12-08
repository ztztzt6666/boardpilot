"""Collect DRC/DFM/manufacturing diagnostics and package planner feedback.

This module does not mutate a spec or call the EDA desktop client.  It reads a
recorded ``result.json``, normalizes unresolved diagnostics, lists affected
designators/nets, and builds the structured brief/prompt a planner or Agent
should use to propose a revised spec.  The pipeline then revalidates that
revised spec under the same constraint lock and evidence checks.
"""

from __future__ import annotations

import re
from typing import Any

DESIGNATOR_RE = re.compile(r"\b([A-Z]{1,4}\d+)\b")


def _designators(*texts: str) -> list[str]:
    values: set[str] = set()
    for text in texts:
        if text:
            values.update(DESIGNATOR_RE.findall(text))
    return sorted(values)


def _primitive_designators(primitive: dict[str, Any]) -> list[str]:
    name = str(primitive.get("name") or primitive.get("designator") or "")
    return DESIGNATOR_RE.findall(name.split("(")[0])


def _issue(
    source: str,
    severity: str,
    rule: str,
    message: str,
    designators: list[str] | None = None,
    nets: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "source": source,
        "severity": severity,
        "rule": rule or "",
        "message": message or "",
        "designators": sorted(set(designators or [])),
        "nets": sorted(set(nets or [])),
    }


def _add_violation(
    issues: list[dict[str, Any]],
    source: str,
    violation: Any,
    fallback_severity: str,
) -> None:
    if not isinstance(violation, dict):
        issues.append(_issue(source, fallback_severity, "", str(violation)))
        return

    severity = str(violation.get("type") or violation.get("severity") or fallback_severity)
    if severity not in {"error", "warning", "info"}:
        severity = fallback_severity
    error_type = str(violation.get("errorType") or violation.get("error_type") or "")
    rule = str(
        violation.get("rule")
        or violation.get("code")
        or error_type
        or violation.get("type")
        or ""
    )
    message = str(
        violation.get("message")
        or violation.get("description")
        or violation.get("title")
        or ""
    )
    if not message:
        # EDA DRC payloads use errorType ("No Connection" / "Safe Spacing") plus
        # obj1Type ("SMD Pad" / "Track"); without this the feedback degrades to
        # a useless "pcb-drc issue".
        subject = violation.get("obj1Type") or violation.get("obj1_type") or ""
        message = " ".join(part for part in (error_type, subject) if part) or rule or f"{source} issue"

    designators: list[str] = list(
        violation.get("designators") or violation.get("affectedDesignators") or []
    )
    nets: list[str] = list(violation.get("nets") or violation.get("affectedNets") or [])
    primitives = violation.get("primitives") or violation.get("primitivesList") or []
    if isinstance(primitives, list):
        for primitive in primitives:
            if isinstance(primitive, dict):
                designators.extend(_primitive_designators(primitive))
                nets.extend(primitive.get("nets") or [])
    designators.extend(_designators(message, rule))
    issues.append(_issue(source, severity, rule, message, designators, nets))


def _schematic_diagnostics(steps: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    drc = steps.get("drc") or {}
    error_count = int(drc.get("errorCount", 0) or 0)
    violations = drc.get("violations") or []
    for violation in violations:
        fallback = "error" if error_count > 0 else "warning"
        _add_violation(issues, "schematic-drc", violation, fallback)
    if error_count > 0 and not violations:
        issues.append(
            _issue("schematic-drc", "error", "SCH_DRC", f"原理图 DRC 报告 {error_count} 个错误")
        )
    return issues


def _pcb_diagnostics(steps: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    pcb_export = steps.get("pcb_export") or {}
    pcb_drc = pcb_export.get("drc") or {}

    if pcb_drc:
        state = str(pcb_drc.get("state") or "")
        total = int(pcb_drc.get("totalCount", 0) or 0)
        violations = pcb_drc.get("violations") or pcb_drc.get("issues") or []
        fallback = "error" if state != "passed" else "warning"
        for violation in violations:
            _add_violation(issues, "pcb-drc", violation, fallback)
        if not violations and (state != "passed" or total > 0):
            issues.append(
                _issue(
                    "pcb-drc",
                    fallback,
                    "PCB_DRC",
                    f"PCB DRC 状态 {state or 'unknown'}，问题数 {total}",
                )
            )

    dfm = pcb_export.get("dfm") or {}
    dfm_issues = dfm.get("issues") or []
    for item in dfm_issues:
        _add_violation(issues, "dfm", item, "warning")
    availability = pcb_export.get("dfmAvailability") or {}
    if pcb_export and availability and availability.get("available") is False:
        reason = availability.get("reason") or "unknown"
        issues.append(
            _issue("dfm", "warning", "DFM_UNAVAILABLE", f"DFM 检查当前不可用: {reason}")
        )
    if pcb_export.get("dfmAvailabilityError"):
        issues.append(
            _issue(
                "dfm",
                "warning",
                "DFM_AVAILABILITY",
                str(pcb_export["dfmAvailabilityError"]),
            )
        )
    return issues


def _manufacturing_diagnostics(result: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    fab = result.get("fab") or {}
    if fab.get("error"):
        issues.append(_issue("manufacturing", "error", "FAB", str(fab["error"])))

    gerber = fab.get("gerber") or {}
    if gerber and not gerber.get("ok"):
        missing = ", ".join(gerber.get("missing") or [])
        issues.append(_issue("manufacturing", "error", "GERBER", f"Gerber 缺少层: {missing}"))

    pnp = fab.get("pnp") or {}
    if pnp and not result.get("fab", {}).get("pnp_inside_board", True):
        designators = pnp.get("designators") or []
        issues.append(
            _issue(
                "manufacturing",
                "error",
                "PNP_OUTLINE",
                "Pick&Place 器件超出板框",
                designators,
            )
        )
    return issues


def collect_diagnostics(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize all recorded DRC/DFM/manufacturing diagnostics."""
    steps = result.get("steps") or {}
    issues = _schematic_diagnostics(steps) + _pcb_diagnostics(steps) + _manufacturing_diagnostics(result)

    deduped: dict[tuple[str, str, str, str, tuple[str, ...], tuple[str, ...]], dict[str, Any]] = {}
    for issue in issues:
        key = (
            issue["source"],
            issue["severity"],
            issue["rule"],
            issue["message"],
            tuple(issue["designators"]),
            tuple(issue["nets"]),
        )
        if key in deduped:
            deduped[key]["count"] = int(deduped[key].get("count", 1)) + 1
        else:
            deduped[key] = dict(issue, count=1)

    severity_rank = {"error": 0, "warning": 1, "info": 2}
    return sorted(
        deduped.values(),
        key=lambda item: (severity_rank.get(item["severity"], 9), item["source"], item["rule"]),
    )


def _render_prompt(feedback: dict[str, Any]) -> str:
    opening = (
        "你是 BoardPilot 硬件设计规划器。上一版 spec 未记录未解决诊断；若需要改版，请在不破坏约束的前提下提出完整 spec JSON。"
        if feedback["status"] == "clean"
        else "你是 BoardPilot 硬件设计规划器。上一版 spec 存在未解决诊断，请在不破坏约束的前提下提出修复后的完整 spec JSON。"
    )
    lines = [
        opening,
        "",
        "必须保留的约束：",
        f"- 锁定器件: {', '.join(feedback['constraints_to_preserve']['locked_parts']) or '未在锁文件中列出'}",
        f"- 锁定网络: {', '.join(feedback['constraints_to_preserve']['locked_nets']) or '未在锁文件中列出'}",
        f"- 外部接口: {', '.join(feedback['constraints_to_preserve']['interfaces']) or '保持原 spec 接口'}",
        "",
        "未解决诊断：",
    ]
    for issue in feedback["diagnostics"]:
        affected = ", ".join(issue["designators"] or issue["nets"] or [])
        suffix = f"；涉及 {affected}" if affected else ""
        count = int(issue.get("count", 1) or 1)
        times = f"（{count} 处）" if count > 1 else ""
        lines.append(
            f"- [{issue['severity']}] {issue['source']}/{issue['rule']}: {issue['message']}{times}{suffix}"
        )
    lines.extend(
        [
            "",
            "修复要求：",
            "1. 只修改诊断指向的器件、网络或布局约束，不重排无关部分；",
            "2. 不得替换锁定器件、删除锁定网络或改变板框/外部接口；",
            "3. 若诊断无法在现有约束内修复，在 spec.description 中说明冲突，不要伪造通过；",
            "4. 输出 BoardPilot spec 字段的完整 JSON，不要输出 Markdown 或解释。",
        ]
    )
    return "\n".join(lines)


def build_planner_feedback(
    result: dict[str, Any],
    constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a structured repair brief and planner prompt from recorded evidence."""
    constraints = constraints or {}
    diagnostics = collect_diagnostics(result)
    errors = [item for item in diagnostics if item["severity"] == "error"]
    warnings = [item for item in diagnostics if item["severity"] == "warning"]
    affected_designators = sorted({designator for item in diagnostics for designator in item["designators"]})
    affected_nets = sorted({net for item in diagnostics for net in item["nets"]})
    status = "blocked" if errors else "review" if warnings else "clean"

    feedback: dict[str, Any] = {
        "status": status,
        "summary": {
            "errors": len(errors),
            "warnings": len(warnings),
            "affected_designators": affected_designators,
            "affected_nets": affected_nets,
        },
        "diagnostics": diagnostics,
        "constraints_to_preserve": {
            "locked_parts": list((constraints.get("parts") or {}).keys()),
            "locked_nets": list((constraints.get("nets") or {}).keys()),
            "interfaces": list(constraints.get("interfaces") or []),
            "note": "锁定项来自 constraints.lock.json；没有锁文件时，规划器仍必须保持原 spec 的板框、接口和关键网络。",
        },
        "recheck": ["ERC", "DRC", "DFM"],
        "planner_instructions": [
            "只修复诊断指向的问题，避免无关重排；",
            "保留锁定器件、锁定网络、外部接口和板框尺寸；",
            "输出修复后的完整 BoardPilot spec JSON；",
            "修复后重新运行管线，并通过 verify 与 review 复验 ERC/DRC/DFM、网表/BOM、.eprj3 归档和制造文件。",
        ],
        "pipeline_next": [
            "python -m boardpilot run <revised-spec> --evidence evidence/<case>",
            "python -m boardpilot verify evidence/<case>",
            "python -m boardpilot review evidence/<case> --matrix evidence/matrix",
        ],
        "boundary": "BoardPilot 只结构化诊断、影响对象、约束保留要求和复验流程；自由文本到修复 spec 的转换由规划器/Agent 完成，修复结果必须再次通过管线校核。",
    }
    feedback["planner_prompt"] = _render_prompt(feedback)
    return feedback
