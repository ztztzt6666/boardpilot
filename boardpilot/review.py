"""Offline design review scorecard for BoardPilot evidence.

The scorecard reads a committed ``result.json`` and checks that the expected
specification, exported artifacts, constraint/DRC/DFM signals and optional
model-matrix records are present and internally consistent.  It deliberately
does not require the EDA desktop client: reviewers can inspect the recorded
evidence without reopening a LCEDA Pro session.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .pipeline import ROOT, _repo_display_path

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

    report = json.loads(matrix_path.read_text(encoding="utf-8"))
    providers: list[str] = []
    details: list[str] = []
    for provider, cases in report.get("models", {}).items():
        statuses = [info.get("status") for info in cases.values()]
        all_passed = bool(statuses) and all(status == "passed" for status in statuses)
        details.append(f"{provider}: {len(statuses)} 个案例，{'全部通过' if all_passed else '未全部通过'}")
        if all_passed and provider != "reference":
            providers.append(provider)

    if providers:
        return [
            _item(
                STATUS_PASS,
                "已实测模型厂商",
                "通过: " + "、".join(providers),
                _repo_display_path(matrix_path),
            )
        ]

    status = STATUS_FAIL if require_model else STATUS_WARN
    return [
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
    categories.append({"id": "checks", "title": "程序化校核", "items": check_items})
    categories.append(
        {
            "id": "artifacts",
            "title": "导出证据",
            "items": _artifact_items(result, result_path, pcb_expected),
        }
    )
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
