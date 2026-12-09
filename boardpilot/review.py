"""Offline design review scorecard for BoardPilot evidence.

The scorecard reads a committed ``result.json`` and checks that the expected
specification, exported artifacts, constraint/DRC/DFM signals and optional
model-matrix records are present and internally consistent.  It deliberately
does not require the EDA desktop client: reviewers can inspect the recorded
evidence without reopening a LCEDA Pro session.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

from .pipeline import ROOT, _repo_display_path
from .spechash import normalized_spec_hash

STATUS_PASS = "pass"
STATUS_WARN = "warn"
STATUS_FAIL = "fail"


def resolve_artifact(result_path: Path, stored: str | None) -> Path | None:
    """Resolve an evidence artifact, tolerating machine-specific absolute paths."""
    if not stored:
        return None
    stored_path = Path(stored)
    candidates: list[Path] = []
    if stored_path.is_absolute():
        candidates.append(stored_path)
    else:
        candidates.append(ROOT / stored_path)
    candidates.extend(
        [
            result_path.parent / stored_path.name,
            ROOT / "evidence" / result_path.parent.name / stored_path.name,
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _item(status: str, title: str, detail: str = "", evidence: str | None = None) -> dict[str, Any]:
    return {"status": status, "title": title, "detail": detail, "evidence": evidence}


def _route_items(pcb_auto: dict[str, Any]) -> list[dict[str, Any]]:
    """Summarize the PCB placement/routing stage from its job evidence."""
    if not pcb_auto:
        return []
    if pcb_auto.get("error"):
        return [_item(STATUS_FAIL, "PCB 布局布线", f"阶段失败: {pcb_auto['error']}")]

    items: list[dict[str, Any]] = []
    placement = pcb_auto.get("placement")
    if isinstance(placement, dict):
        strategy = placement.get("strategy")
        if strategy == "shelf":
            skipped = placement.get("skipped") or []
            detail = f"确定性货架摆放 {placement.get('placed', 0)} 个器件"
            if placement.get("order"):
                detail += f"（{placement['order']} 顺序"
                if placement.get("estimated_length") is not None:
                    detail += f"，预估线长 {placement['estimated_length']}"
                detail += "）"
            if skipped:
                detail += f"，跳过 {', '.join(map(str, skipped))}"
            status = STATUS_WARN if skipped else STATUS_PASS if placement.get("placed") else STATUS_WARN
            items.append(_item(status, "器件摆放", detail))
        elif strategy == "auto":
            state = (placement.get("status") or {}).get("state")
            items.append(
                _item(
                    STATUS_PASS if state == "completed" else STATUS_WARN,
                    "器件摆放",
                    f"自动布局作业 {state or placement.get('error', 'unknown')}",
                )
            )

    route = pcb_auto.get("route") or {}
    state = (route.get("status") or {}).get("state")
    if state == "completed":
        engine = route.get("engine", "auto")
        items.append(_item(STATUS_PASS, "自动布线作业", f"{engine} 引擎完成"))
    elif pcb_auto.get("routeFallback"):
        items.append(_item(STATUS_PASS, "自动布线作业", "回退到阻塞式自动布线"))
    else:
        detail = route.get("error") or f"状态 {state or 'unknown'}"
        items.append(_item(STATUS_FAIL, "自动布线作业", detail))

    gate = pcb_auto.get("drcAfterRoute")
    retry = pcb_auto.get("routeRetry")
    if gate is True:
        items.append(_item(STATUS_PASS, "布线后 DRC 闸门", "首轮布线后 DRC 通过"))
    elif isinstance(retry, dict) and pcb_auto.get("drcAfterRetry") is True:
        items.append(
            _item(
                STATUS_PASS,
                "布线后 DRC 闸门",
                "首轮布线未通过 DRC，已清除走线并用保布通率引擎重试，复检通过",
            )
        )
    elif gate is False:
        items.append(_item(STATUS_FAIL, "布线后 DRC 闸门", "重试后 DRC 仍未通过"))
    return items


def _check_items(
    checks: dict[str, Any],
    required: list[str],
    pcb_expected: bool,
    dfm_available: bool,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    titles = {
        "netlist_saved": "网表已保存",
        "bom_saved": "BOM 已保存",
        "png_saved": "原理图截图已保存",
        "eprj3_saved": ".eprj3 工程归档已保存",
        "sch_drc_no_error": "原理图 DRC 无错误",
        "pcb_created": "PCB 已创建",
        "pcb_imported": "原理图已导入 PCB",
        "pcb_outline": "PCB 板框已生成",
        "pcb_drc_no_error": "PCB DRC 无错误",
        "gerber_saved": "Gerber 已保存",
        "pnp_saved": "Pick&Place 文件已保存",
        "pcb_pdf_saved": "PCB PDF 已保存",
        "dfm_no_issue": "DFM 未报告问题",
    }
    for check in required:
        if check not in checks:
            items.append(_item(STATUS_FAIL, titles.get(check, check), "result.json 未记录该项校核"))
        elif checks[check] is True:
            items.append(_item(STATUS_PASS, titles.get(check, check)))
        else:
            items.append(_item(STATUS_FAIL, titles.get(check, check), "校核结果为 false"))
    if pcb_expected and not dfm_available:
        items.append(
            _item(
                STATUS_WARN,
                "DFM 记录",
                "PCB 案例未记录 DFM 可用性；复核时应确认官方 DFM 检查结果。",
            )
        )
    return items


def _artifact_items(result: dict[str, Any], result_path: Path, pcb_expected: bool) -> list[dict[str, Any]]:
    evidence = result.get("evidence", {})
    artifacts = {
        "netlist": "网表文件",
        "bom": "BOM 文件",
        "png": "原理图截图",
        "eprj3": ".eprj3 工程归档",
    }
    if pcb_expected:
        artifacts.update(
            {
                "gerber": "Gerber 制造文件",
                "pnp": "Pick&Place 坐标文件",
                "pcb_pdf": "PCB PDF",
            }
        )
    items: list[dict[str, Any]] = []
    for key, title in artifacts.items():
        stored = evidence.get(key)
        resolved = resolve_artifact(result_path, stored)
        if stored and resolved:
            items.append(_item(STATUS_PASS, title, evidence=resolved.name))
        else:
            items.append(_item(STATUS_FAIL, title, f"缺少产物记录或文件: {stored or '<未记录>'}"))
    return items


def _spec_check_items(result: dict[str, Any]) -> list[dict[str, Any]]:
    issues = result.get("spec_check")
    if issues is None:
        return [_item(STATUS_WARN, "spec 预检记录", "result.json 未记录离线 spec 预检结果（旧证据）")]
    errors = [item for item in issues if item.get("severity") == "error"]
    warnings = [item for item in issues if item.get("severity") == "warning"]
    if errors:
        detail = "; ".join(f"[{item['code']}] {item['message']}" for item in errors[:3])
        return [_item(STATUS_FAIL, "spec 预检", f"存在 {len(errors)} 个预检错误: {detail}")]
    if warnings:
        return [_item(STATUS_WARN, "spec 预检", f"存在 {len(warnings)} 个预检警告")]
    return [_item(STATUS_PASS, "spec 预检", "离线 spec 一致性检查无错误")]


def _spec_hash_item(result: dict[str, Any]) -> list[dict[str, Any]]:
    recorded = result.get("spec_sha256")
    if not recorded:
        return [_item(STATUS_WARN, "spec 哈希", "result.json 未记录 spec SHA-256；旧证据不参与哈希复核")]
    spec_ref = result.get("spec")
    if not spec_ref:
        return [_item(STATUS_FAIL, "spec 哈希", "记录了哈希但缺少 spec 路径")]
    spec_path = Path(spec_ref)
    if not spec_path.is_absolute():
        spec_path = ROOT / spec_path
    if not spec_path.exists():
        return [_item(STATUS_WARN, "spec 哈希", f"当前仓库未找到 spec: {spec_ref}，跳过哈希复核")]
    current = normalized_spec_hash(spec_path)
    if current != recorded:
        return [_item(STATUS_FAIL, "spec 哈希", "当前 spec 与生成证据时记录的 SHA-256 不一致")]
    return [_item(STATUS_PASS, "spec 哈希", "证据记录与当前 spec 哈希一致", spec_ref)]


def _unsafe_archive_member(name: str) -> bool:
    if name.startswith("/"):
        return True
    parts = Path(name).parts
    return ".." in parts or any(re.match(r"^[A-Za-z]:", part) for part in parts)


def _archive_integrity_item(result: dict[str, Any], result_path: Path) -> list[dict[str, Any]]:
    stored = result.get("evidence", {}).get("eprj3")
    if not stored:
        return []
    resolved = resolve_artifact(result_path, stored)
    if not resolved:
        return [_item(STATUS_FAIL, ".eprj3 归档", "归档记录存在但文件无法解析")]
    try:
        with zipfile.ZipFile(resolved) as archive:
            names = archive.namelist()
    except Exception as exc:
        return [_item(STATUS_FAIL, ".eprj3 归档", f"归档无法打开: {exc}")]

    if not names:
        return [_item(STATUS_FAIL, ".eprj3 归档", "归档为空")]
    unsafe = [name for name in names if _unsafe_archive_member(name)]
    if unsafe:
        return [_item(STATUS_FAIL, ".eprj3 归档", f"归档包含不安全路径: {unsafe[0]}")]
    eprj3_members = [name for name in names if name.endswith(".eprj3")]
    if not eprj3_members:
        return [_item(STATUS_WARN, ".eprj3 归档", "归档中未找到 .eprj3 工程描述文件")]

    try:
        with zipfile.ZipFile(resolved) as archive:
            project = json.loads(archive.read(eprj3_members[0]).decode("utf-8"))
        if not isinstance(project, dict) or not project.get("name") or not project.get("owner_uuid"):
            return [_item(STATUS_FAIL, ".eprj3 归档", "工程描述文件缺少项目名称或 owner_uuid")]
    except Exception as exc:
        return [_item(STATUS_FAIL, ".eprj3 归档", f"工程描述文件无法解析: {exc}")]

    return [_item(STATUS_PASS, ".eprj3 归档完整性", f"归档包含 {len(names)} 个工程文件", resolved.name)]


def _fab_items(result: dict[str, Any], pcb_expected: bool) -> list[dict[str, Any]]:
    if not pcb_expected:
        return []
    fab = result.get("fab")
    if not fab:
        return [_item(STATUS_WARN, "制造检查记录", "result.json 未记录 Gerber/PnP 离线检查结果")]
    if fab.get("error"):
        return [_item(STATUS_FAIL, "制造检查记录", f"离线制造检查失败: {fab['error']}")]

    items: list[dict[str, Any]] = []
    gerber = fab.get("gerber") or {}
    pnp = fab.get("pnp") or {}
    if gerber:
        if gerber.get("ok"):
            items.append(_item(STATUS_PASS, "Gerber 层完整性", f"识别 {gerber.get('file_count', 0)} 个层文件"))
        else:
            items.append(_item(STATUS_FAIL, "Gerber 层完整性", f"缺少层: {', '.join(gerber.get('missing') or [])}"))
    if pnp:
        if pnp.get("ok"):
            items.append(_item(STATUS_PASS, "PnP 位号记录", f"识别 {pnp.get('rows', 0)} 个贴装位号"))
        else:
            items.append(_item(STATUS_FAIL, "PnP 位号记录", "未解析到贴装位号"))
    inside = fab.get("pnp_inside_board")
    if inside is True:
        items.append(_item(STATUS_PASS, "PnP 坐标在板框内", "所有贴装坐标位于板框允许范围内"))
    elif inside is False:
        items.append(_item(STATUS_FAIL, "PnP 坐标在板框内", "存在超出板框允许范围的贴装坐标"))
    else:
        items.append(_item(STATUS_WARN, "PnP 坐标在板框内", "result.json 未记录板框内坐标校核结果"))
    return items


def _diagnostic_key(item: dict[str, Any]) -> tuple[Any, ...]:
    return (
        item.get("source"),
        item.get("severity"),
        item.get("rule"),
        tuple(sorted(item.get("designators") or [])),
        tuple(sorted(item.get("nets") or [])),
    )


def _feedback_items(result: dict[str, Any], result_path: Path) -> list[dict[str, Any]]:
    feedback_path = result_path.parent / "feedback.json"
    if not feedback_path.exists():
        return [
            _item(
                STATUS_WARN,
                "规划器反馈记录",
                "未提交 feedback.json；DRC/DFM 回灌提示未随证据保存（可选证据）",
            )
        ]
    try:
        feedback = json.loads(feedback_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [_item(STATUS_FAIL, "规划器反馈记录", f"feedback.json 无法解析: {exc}")]

    items: list[dict[str, Any]] = []
    recorded_diagnostics = feedback.get("diagnostics") or []
    result_diagnostics = result.get("diagnostics")
    if result_diagnostics is not None:
        current = {_diagnostic_key(item) for item in result_diagnostics}
        recorded = {_diagnostic_key(item) for item in recorded_diagnostics}
        if current != recorded:
            items.append(_item(STATUS_FAIL, "规划器反馈一致性", "feedback.json 诊断与 result.json 记录不一致"))

    summary = feedback.get("summary") or {}
    if len(recorded_diagnostics) != int(summary.get("errors", 0)) + int(summary.get("warnings", 0)):
        items.append(_item(STATUS_FAIL, "规划器反馈一致性", "诊断数量与 summary 错误/警告计数不一致"))

    expected_designators = sorted({d for item in recorded_diagnostics for d in item.get("designators") or []})
    expected_nets = sorted({n for item in recorded_diagnostics for n in item.get("nets") or []})
    if sorted(summary.get("affected_designators") or []) != expected_designators:
        items.append(_item(STATUS_FAIL, "规划器反馈一致性", "影响器件清单与诊断明细不一致"))
    if sorted(summary.get("affected_nets") or []) != expected_nets:
        items.append(_item(STATUS_FAIL, "规划器反馈一致性", "影响网络清单与诊断明细不一致"))

    if feedback.get("status") == "blocked":
        items.append(_item(STATUS_WARN, "规划器反馈状态", "修复被约束锁阻断，需要规划器调整方案或人工确认约束"))
    if not items:
        items.append(_item(STATUS_PASS, "规划器反馈记录", "feedback.json 诊断、影响对象和计数一致", feedback_path.name))
    return items


def _model_items(matrix_dir: Path | None, require_model: bool) -> list[dict[str, Any]]:
    if matrix_dir is None:
        return [
            _item(
                STATUS_WARN,
                "模型矩阵记录",
                "未提供 --matrix 目录；验收记分卡未复核模型实测记录。",
            )
        ]

    matrix_path = matrix_dir / "matrix.json"
    if not matrix_path.exists():
        status = STATUS_FAIL if require_model else STATUS_WARN
        return [_item(status, "模型矩阵记录", f"缺少 {_repo_display_path(matrix_path)}")]

    try:
        report = json.loads(matrix_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [_item(STATUS_FAIL, "模型矩阵记录", f"matrix.json 无法解析: {exc}")]
    providers: list[str] = []
    details: list[str] = []
    items: list[dict[str, Any]] = []
    for provider, cases in report.get("models", {}).items():
        statuses = [info.get("status") for info in cases.values()]
        all_passed = bool(statuses) and all(status == "passed" for status in statuses)
        details.append(f"{provider}: {len(statuses)} 个案例，{'全部通过' if all_passed else '未全部通过'}")
        if provider == "reference":
            continue
        for case_name, info in cases.items():
            if info.get("status") != "passed":
                continue
            stored = info.get("evidence")
            candidates = []
            if stored:
                stored_path = Path(stored)
                candidates.append(stored_path if stored_path.is_absolute() else ROOT / stored_path)
                candidates.append(matrix_dir / stored_path)
            evidence_path = next((candidate for candidate in candidates if candidate.exists()), None)
            if not evidence_path:
                items.append(
                    _item(
                        STATUS_FAIL,
                        "模型实测证据",
                        f"{provider}/{case_name} 标记为 passed，但找不到结果证据: {stored or '<未记录>'}",
                    )
                )
        if all_passed:
            providers.append(provider)

    if providers:
        items.append(
            _item(
                STATUS_PASS,
                "已实测模型厂商",
                "通过: " + "、".join(providers),
                _repo_display_path(matrix_path),
            )
        )

    if providers:
        return items

    status = STATUS_FAIL if require_model else STATUS_WARN
    return items + [
        _item(
            status,
            "已实测模型厂商",
            "未发现非 reference 基线且全部案例通过的模型记录。" + "；".join(details),
            _repo_display_path(matrix_path),
        )
    ]


def score_evidence(
    evidence_dir: Path,
    matrix_dir: Path | None = None,
    require_model: bool = False,
) -> dict[str, Any]:
    evidence_dir = evidence_dir.resolve()
    result_path = evidence_dir / "result.json"
    categories: list[dict[str, Any]] = []

    if not result_path.exists():
        categories.append(
            {
                "id": "run",
                "title": "运行记录",
                "items": [_item(STATUS_FAIL, "result.json", f"缺少 {result_path}")],
            }
        )
        return _summary(categories, readiness=False)

    result = json.loads(result_path.read_text(encoding="utf-8"))
    steps = result.get("steps", {})
    pcb_expected = bool(steps.get("pcb_create") or result.get("evidence", {}).get("gerber"))
    pcb_export = steps.get("pcb_export") or {}
    dfm_info = pcb_export.get("dfmAvailability") or result.get("dfm") or {}
    dfm_available = bool(dfm_info.get("available"))

    run_items = []
    for field, title in [("case", "案例名称"), ("cli", "EDA CLI"), ("spec", "spec 路径")]:
        if result.get(field):
            run_items.append(_item(STATUS_PASS, title, str(result[field])))
        else:
            run_items.append(_item(STATUS_FAIL, title, "result.json 未记录"))
    if result.get("duration_s") is not None:
        run_items.append(_item(STATUS_PASS, "运行时长", f"{result['duration_s']} 秒"))
    else:
        run_items.append(_item(STATUS_WARN, "运行时长", "result.json 未记录 duration_s"))
    if result.get("error"):
        run_items.append(
            _item(
                STATUS_FAIL,
                "运行错误",
                f"{result.get('error_type') or 'Error'}: {result['error']}",
            )
        )
    categories.append({"id": "run", "title": "运行记录", "items": run_items})

    baseline_checks = [
        "netlist_saved",
        "bom_saved",
        "png_saved",
        "eprj3_saved",
        "sch_drc_no_error",
    ]
    if pcb_expected:
        baseline_checks.extend(
            [
                "pcb_created",
                "pcb_imported",
                "pcb_outline",
                "pcb_drc_no_error",
                "gerber_saved",
                "pnp_saved",
                "pcb_pdf_saved",
            ]
        )
        if dfm_available:
            baseline_checks.append("dfm_no_issue")
    check_items = _check_items(result.get("checks", {}), baseline_checks, pcb_expected, dfm_available)
    check_items += _route_items(steps.get("pcb_auto") or {})
    categories.append({"id": "checks", "title": "程序化校核", "items": check_items})
    categories.append(
        {
            "id": "artifacts",
            "title": "导出证据",
            "items": _artifact_items(result, result_path, pcb_expected),
        }
    )
    integrity_items = (
        _spec_check_items(result)
        + _spec_hash_item(result)
        + _archive_integrity_item(result, result_path)
        + _fab_items(result, pcb_expected)
        + _feedback_items(result, result_path)
    )
    if integrity_items:
        categories.append({"id": "integrity", "title": "证据完整性", "items": integrity_items})
    categories.append(
        {
            "id": "models",
            "title": "模型矩阵",
            "items": _model_items(matrix_dir, require_model),
        }
    )

    return _summary(categories, readiness=not any(item["status"] == STATUS_FAIL for cat in categories for item in cat["items"]))


def _summary(categories: list[dict[str, Any]], readiness: bool) -> dict[str, Any]:
    counts = {STATUS_PASS: 0, STATUS_WARN: 0, STATUS_FAIL: 0}
    failed: list[str] = []
    for category in categories:
        for item in category["items"]:
            counts[item["status"]] += 1
            if item["status"] == STATUS_FAIL:
                failed.append(f"[{category['title']}] {item['title']}: {item['detail']}")
    checked = counts[STATUS_PASS] + counts[STATUS_FAIL]
    score = round(100.0 * counts[STATUS_PASS] / checked, 1) if checked else 0.0
    return {
        "summary": {
            "pass": counts[STATUS_PASS],
            "warn": counts[STATUS_WARN],
            "fail": counts[STATUS_FAIL],
            "score": score,
            "readiness": "pass" if readiness else "needs-work",
            "failed": failed,
        },
        "categories": categories,
    }
