"""Independent acceptance for BoardPilot evidence.

The normal pipeline writes ``result.json`` with its own ``checks`` and ``ok``.
This module deliberately does not trust those conclusions: it re-reads the
source spec and the exported artifacts (netlist, BOM, PnP, Gerber, project
archive) and re-derives the facts that can be checked offline.  It is a second
entry point, not a scorecard: a caller can run it without the EDA client and
without reading the pipeline's verdict.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

from .fab import gerber_copper_layers, gerber_outline_size, inspect_gerber, inspect_pnp
from .geometry import check_placement_file
from .manifest import verify_manifest
from .netlist import parse_designator_list, parse_protel, pin_alias
from .speccheck import check_spec_data
from .spechash import normalized_spec_hash

ROOT = Path(__file__).resolve().parents[1]

STATUS_PASS = "pass"
STATUS_FAIL = "fail"
STATUS_NOT_CHECKED = "not_checked"

_REQUIRED_ARTIFACTS = ("netlist", "bom", "png", "eprj3")
_PCB_ARTIFACTS = ("gerber", "pnp", "pcb_pdf")


def _item(check_id: str, title: str, status: str, detail: str = "") -> dict[str, Any]:
    return {"id": check_id, "title": title, "status": status, "detail": detail}


def _resolve(evidence_dir: Path, stored: str | None) -> Path | None:
    if not stored:
        return None
    path = Path(stored)
    candidates = [
        path if path.is_absolute() else ROOT / path,
        evidence_dir / path.name,
        ROOT / "evidence" / evidence_dir.name / path.name,
    ]
    return next((candidate for candidate in candidates if candidate.exists()), None)


def _load_spec(evidence_dir: Path, result: dict[str, Any], spec_path: Path | None) -> Path | None:
    if spec_path is not None:
        return spec_path
    stored = result.get("spec")
    if not stored:
        return None
    path = Path(stored)
    return path if path.is_absolute() else ROOT / path


def _check_spec(spec_path: Path | None, result: dict[str, Any], spec: dict[str, Any] | None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if spec_path is None or not spec_path.exists():
        items.append(_item("spec", "spec 文件", STATUS_FAIL, "找不到生成证据时使用的 spec"))
        return items
    try:
        display = spec_path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        display = str(spec_path)
    items.append(_item("spec", "spec 文件", STATUS_PASS, display))
    if spec is None:
        items.append(_item("spec_json", "spec 可解析", STATUS_FAIL, "spec 不是合法 JSON"))
        return items

    recorded = result.get("spec_sha256")
    if not recorded:
        items.append(_item("spec_hash", "spec 哈希", STATUS_FAIL, "result.json 未记录 spec SHA-256，无法证明证据对应哪版规格"))
    else:
        current = normalized_spec_hash(spec_path)
        status = STATUS_PASS if current == recorded else STATUS_FAIL
        detail = "当前 spec 与生成证据时记录的哈希一致" if status == STATUS_PASS else "当前 spec 已被改动，证据失效"
        items.append(_item("spec_hash", "spec 哈希", status, detail))

    issues = check_spec_data(spec)
    errors = [issue for issue in issues if issue.get("severity") == "error"]
    if errors:
        detail = "; ".join(f"[{issue.get('code')}] {issue.get('message')}" for issue in errors[:3])
        items.append(_item("spec_semantics", "spec 自洽性", STATUS_FAIL, detail))
    else:
        items.append(_item("spec_semantics", "spec 自洽性", STATUS_PASS, "无预检错误"))
    return items


def _check_artifacts(evidence_dir: Path, result: dict[str, Any], spec: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    expected = list(_REQUIRED_ARTIFACTS)
    if bool(spec.get("pcb")):
        expected.extend(_PCB_ARTIFACTS)
    evidence = result.get("evidence") or {}
    for key in expected:
        stored = evidence.get(key)
        resolved = _resolve(evidence_dir, stored)
        if stored and resolved:
            items.append(_item(f"artifact:{key}", f"产物 {key}", STATUS_PASS, resolved.name))
        else:
            items.append(_item(f"artifact:{key}", f"产物 {key}", STATUS_FAIL, f"缺少文件: {stored or '<未记录>'}"))
    return items


def _check_netlist(
    evidence_dir: Path,
    result: dict[str, Any],
    spec: dict[str, Any],
) -> list[dict[str, Any]]:
    stored = (result.get("evidence") or {}).get("netlist")
    resolved = _resolve(evidence_dir, stored)
    if not resolved:
        return [_item("netlist", "网表", STATUS_FAIL, "缺少网表文件")]
    text = resolved.read_text(encoding="utf-8", errors="replace")
    designator_list = parse_designator_list(text)
    designators = set(designator_list)
    expected_refs = {str(part.get("ref")) for part in spec.get("parts") or [] if part.get("ref")}
    duplicates = sorted({ref for ref in designator_list if designator_list.count(ref) > 1})
    missing = sorted(expected_refs - designators)
    extra = sorted(designators - expected_refs)
    if duplicates or missing or extra:
        detail = f"重复: {duplicates or '无'}；缺少位号: {missing or '无'}；多出位号: {extra or '无'}"
        return [_item("netlist_designators", "网表位号", STATUS_FAIL, detail)]
    items = [_item("netlist_designators", "网表位号", STATUS_PASS, f"{len(designators)} 个位号与 spec 一致")]

    parsed = parse_protel(text)
    pins = result.get("steps", {}).get("pins") or {}
    alias = pin_alias(pins)
    failures: list[str] = []
    for net in spec.get("nets") or []:
        name = str(net.get("name") or "")
        expected_pins = {str(pin) for pin in net.get("pins") or []}
        if len(expected_pins) < 2:
            continue
        if name not in parsed:
            failures.append(f"{name}: 网表中不存在")
            continue
        expected = {alias.get(pin, pin) for pin in expected_pins}
        actual = parsed[name]
        if expected != actual:
            missing_pins = sorted(expected - actual)
            extra_pins = sorted(actual - expected)
            failures.append(f"{name}: 缺 {missing_pins or '无'} / 多 {extra_pins or '无'}")
    if failures:
        return items + [_item("netlist_membership", "网表连接", STATUS_FAIL, "；".join(failures[:4]))]
    return items + [_item("netlist_membership", "网表连接", STATUS_PASS, f"{len(parsed)} 条网络与 spec 逐引脚一致")]


def _read_bom(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    text = raw.decode(encoding, errors="replace")
    first = text.splitlines()[0] if text.splitlines() else ""
    delimiter = "\t" if "\t" in first else ","
    return list(csv.DictReader(io.StringIO(text), delimiter=delimiter))


def _check_bom(evidence_dir: Path, result: dict[str, Any], spec: dict[str, Any]) -> list[dict[str, Any]]:
    stored = (result.get("evidence") or {}).get("bom")
    resolved = _resolve(evidence_dir, stored)
    if not resolved:
        return [_item("bom", "BOM", STATUS_FAIL, "缺少 BOM 文件")]
    try:
        rows = _read_bom(resolved)
    except Exception as exc:
        return [_item("bom", "BOM", STATUS_FAIL, f"BOM 无法解析: {exc}")]

    refs: list[str] = []
    lcsc_by_ref: dict[str, str] = {}
    quantity_errors: list[str] = []
    for row in rows:
        designators = [part.strip() for part in (row.get("Designator") or "").split(",") if part.strip()]
        if not designators:
            continue
        quantity_text = (row.get("Quantity") or "").strip()
        if quantity_text:
            try:
                quantity = int(float(quantity_text))
            except ValueError:
                quantity_errors.append(f"数量无法解析: {quantity_text}")
            else:
                if quantity != len(designators):
                    quantity_errors.append(f"{','.join(designators)}: 数量 {quantity} != 位号数 {len(designators)}")
        refs.extend(designators)
        lcsc = (row.get("Supplier Part") or "").strip()
        for ref in designators:
            if lcsc:
                lcsc_by_ref.setdefault(ref, lcsc)

    if quantity_errors:
        return [_item("bom_quantity", "BOM 数量", STATUS_FAIL, "；".join(quantity_errors[:4]))]

    expected_refs = {str(part.get("ref")) for part in spec.get("parts") or [] if part.get("ref")}
    duplicates = sorted({ref for ref in refs if refs.count(ref) > 1})
    missing = sorted(expected_refs - set(refs))
    extra = sorted(set(refs) - expected_refs)
    if duplicates or missing or extra:
        return [
            _item(
                "bom_designators",
                "BOM 位号",
                STATUS_FAIL,
                f"重复: {duplicates or '无'}；缺少: {missing or '无'}；多出: {extra or '无'}",
            )
        ]
    items = [_item("bom_designators", "BOM 位号", STATUS_PASS, f"{len(refs)} 个位号与 spec 一致")]

    items.append(_item("bom_quantity", "BOM 数量", STATUS_PASS, "每行数量与位号列表一致"))

    wrong_lcsc = []
    for part in spec.get("parts") or []:
        ref = str(part.get("ref") or "")
        expected = str(part.get("lcsc") or "")
        actual = lcsc_by_ref.get(ref, "")
        if expected and actual and actual != expected:
            wrong_lcsc.append(f"{ref}: {actual} != {expected}")
    if wrong_lcsc:
        return items + [_item("bom_lcsc", "BOM 料号", STATUS_FAIL, "；".join(wrong_lcsc[:4]))]
    return items + [_item("bom_lcsc", "BOM 料号", STATUS_PASS, "立创料号与 spec 一致")]


def _check_pnp(evidence_dir: Path, result: dict[str, Any], spec: dict[str, Any]) -> list[dict[str, Any]]:
    stored = (result.get("evidence") or {}).get("pnp")
    resolved = _resolve(evidence_dir, stored)
    if not resolved:
        return [_item("pnp", "PnP", STATUS_FAIL, "缺少 PnP 文件")]
    info = inspect_pnp(resolved)
    expected_refs = {str(part.get("ref")) for part in spec.get("parts") or [] if part.get("ref")}
    all_designators = [ref for ref in info.get("designators") or [] if ref]
    duplicates = sorted({ref for ref in all_designators if all_designators.count(ref) > 1})
    positions = {
        item["designator"]: item
        for item in info.get("positions") or []
        if item.get("designator")
    }
    missing = sorted(expected_refs - set(positions))
    extra = sorted(set(positions) - expected_refs)
    if duplicates or missing or extra:
        return [
            _item(
                "pnp_designators",
                "PnP 位号",
                STATUS_FAIL,
                f"重复: {duplicates or '无'}；缺少: {missing or '无'}；多出: {extra or '无'}",
            )
        ]
    items = [_item("pnp_designators", "PnP 位号", STATUS_PASS, f"{len(positions)} 个贴装位号与 spec 一致")]

    width_mm = float(spec.get("board_width") or 0) * 0.0254
    height_mm = float(spec.get("board_height") or 0) * 0.0254
    margin = 0.5
    outside = [
        f"{ref}({item['x_mm']:.2f},{item['y_mm']:.2f})"
        for ref, item in positions.items()
        if not (-margin <= item["x_mm"] <= width_mm + margin and -margin <= item["y_mm"] <= height_mm + margin)
    ]
    if outside:
        return items + [_item("pnp_inside_board", "PnP 板框", STATUS_FAIL, f"超出板框: {outside[:4]}")]
    return items + [
        _item(
            "pnp_inside_board",
            "PnP 板框",
            STATUS_PASS,
            f"全部位于 {width_mm:.2f}×{height_mm:.2f} mm 板框内",
        )
    ]


def _check_placement(
    evidence_dir: Path,
    result: dict[str, Any],
    spec: dict[str, Any],
) -> list[dict[str, Any]]:
    if not bool(spec.get("pcb")):
        return [_item("placement", "布局几何", STATUS_NOT_CHECKED, "该案例不生成 PCB")]
    stored = (result.get("evidence") or {}).get("placement")
    resolved = _resolve(evidence_dir, stored)
    if not stored or not resolved:
        return [
            _item(
                "placement",
                "布局几何",
                STATUS_NOT_CHECKED,
                "旧证据未导出 placement.json；无法独立复算本体盒重叠",
            )
        ]
    expected_refs = {str(part.get("ref")) for part in spec.get("parts") or [] if part.get("ref")}
    report = check_placement_file(
        resolved,
        expected_refs,
        float(spec.get("board_width") or 0),
        float(spec.get("board_height") or 0),
    )
    if report.get("ok"):
        return [
            _item(
                "placement",
                "布局几何",
                STATUS_PASS,
                f"{report['parts']} 个器件盒独立复算：无重叠、无出界、无零尺寸盒",
            )
        ]
    detail = "；".join(report.get("errors") or ["未知几何错误"])
    return [_item("placement", "布局几何", STATUS_FAIL, detail)]


def _check_pnp_matches_placement(
    evidence_dir: Path,
    result: dict[str, Any],
) -> list[dict[str, Any]]:
    """Cross-read the two position records: PnP point vs body box, same part.

    They are written by different exporters and neither is derived from the
    other, so a part that moved, rotated or got mirrored after the layout
    report shows up here as a point outside its own body box.  The layout
    report is in canvas units (1 unit = 1 mil); PnP is in mm.
    """

    evidence = result.get("evidence") or {}
    pnp_path = _resolve(evidence_dir, evidence.get("pnp"))
    placement_path = _resolve(evidence_dir, evidence.get("placement"))
    if not pnp_path or not placement_path:
        return [
            _item(
                "pnp_placement",
                "PnP 与本体盒一致",
                STATUS_NOT_CHECKED,
                "缺 PnP 或 placement.json，两份位置记录无法互相核对",
            )
        ]
    try:
        placement = json.loads(placement_path.read_text(encoding="utf-8"))
        info = inspect_pnp(pnp_path)
    except Exception as exc:
        return [_item("pnp_placement", "PnP 与本体盒一致", STATUS_FAIL, f"无法核对: {exc}")]
    boxes = {
        str(part.get("designator")): part
        for part in placement.get("parts") or []
        if isinstance(part, dict) and part.get("designator")
    }
    unit_mm = 0.0254
    tolerance_mm = 0.1
    missing: list[str] = []
    outside: list[str] = []
    checked = 0
    for item in info.get("positions") or []:
        ref = str(item.get("designator") or "")
        box = boxes.get(ref)
        if box is None:
            missing.append(ref)
            continue
        checked += 1
        x = float(item["x_mm"])
        y = float(item["y_mm"])
        min_x = float(box["minX"]) * unit_mm
        max_x = float(box["maxX"]) * unit_mm
        min_y = float(box["minY"]) * unit_mm
        max_y = float(box["maxY"]) * unit_mm
        if not (
            min_x - tolerance_mm <= x <= max_x + tolerance_mm
            and min_y - tolerance_mm <= y <= max_y + tolerance_mm
        ):
            over = max(min_x - x, x - max_x, min_y - y, y - max_y)
            outside.append(f"{ref}(偏 {over:.2f} mm)")
    if missing or outside:
        parts = []
        if outside:
            parts.append(f"贴装点跑出本体盒: {outside[:4]}")
        if missing:
            parts.append(f"placement.json 里没有这些位号: {missing[:4]}")
        return [_item("pnp_placement", "PnP 与本体盒一致", STATUS_FAIL, "；".join(parts))]
    return [
        _item(
            "pnp_placement",
            "PnP 与本体盒一致",
            STATUS_PASS,
            f"{checked} 个贴装点都落在各自本体盒内（画布单位按 1 mil 换算）",
        )
    ]


def _check_gerber(
    evidence_dir: Path, result: dict[str, Any], spec: dict[str, Any]
) -> list[dict[str, Any]]:
    stored = (result.get("evidence") or {}).get("gerber")
    resolved = _resolve(evidence_dir, stored)
    if not resolved:
        return [_item("gerber", "Gerber", STATUS_FAIL, "缺少 Gerber 文件")]
    try:
        info = inspect_gerber(resolved)
    except Exception as exc:
        return [_item("gerber", "Gerber", STATUS_FAIL, f"Gerber 无法解析: {exc}")]
    if not info.get("ok"):
        return [_item("gerber", "Gerber", STATUS_FAIL, f"缺少层: {info.get('missing')}")]
    items = [_item("gerber", "Gerber", STATUS_PASS, f"{info.get('file_count', 0)} 个层文件齐全")]
    items.extend(_check_copper_layers(resolved, spec))
    items.extend(_check_gerber_outline(resolved, spec))
    return items


def _check_copper_layers(gerber_path: Path, spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Does the archive carry the stackup the spec asked for?"""

    declared = int(spec.get("layers") or 2)
    try:
        found = gerber_copper_layers(gerber_path)
    except Exception as exc:
        return [_item("copper_layers", "铜层数", STATUS_FAIL, f"Gerber 无法解析: {exc}")]
    count = found.get("count", 0)
    label = f"声明 {declared} 层，Gerber 里 {count} 层铜"
    status = STATUS_PASS if count == declared else STATUS_FAIL
    return [_item("copper_layers", "铜层数", status, label)]


def _check_gerber_outline(gerber_path: Path, spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Measure the drawn outline and compare it with the declared board frame.

    Layers being present says nothing about scale or origin: an exporter that
    writes the outline in the wrong unit still produces a complete six-layer
    zip.  The declared frame is in canvas units (mil), so it converts 1:1 with
    the outline's millimetres.  Arcs are followed too, so a rounded corner
    measures at the bulge it draws, not at its endpoints.
    """

    width_mil = float(spec.get("board_width") or 0)
    height_mil = float(spec.get("board_height") or 0)
    if not width_mil or not height_mil:
        return [
            _item(
                "gerber_outline",
                "Gerber 板框尺寸",
                STATUS_NOT_CHECKED,
                "spec 没声明板框尺寸，无法比对",
            )
        ]
    try:
        size = gerber_outline_size(gerber_path)
    except Exception as exc:
        return [_item("gerber_outline", "Gerber 板框尺寸", STATUS_FAIL, f"轮廓层无法解析: {exc}")]
    if not size.get("ok"):
        return [
            _item("gerber_outline", "Gerber 板框尺寸", STATUS_FAIL, str(size.get("error") or "轮廓层为空"))
        ]
    expected_w = width_mil * 0.0254
    expected_h = height_mil * 0.0254
    tolerance = 0.5
    drawn_w = float(size["width_mm"])
    drawn_h = float(size["height_mm"])
    if abs(drawn_w - expected_w) > tolerance or abs(drawn_h - expected_h) > tolerance:
        return [
            _item(
                "gerber_outline",
                "Gerber 板框尺寸",
                STATUS_FAIL,
                f"画出来的是 {drawn_w:.2f}×{drawn_h:.2f} mm，声明的是 {expected_w:.2f}×{expected_h:.2f} mm",
            )
        ]
    return [
        _item(
            "gerber_outline",
            "Gerber 板框尺寸",
            STATUS_PASS,
            f"{drawn_w:.2f}×{drawn_h:.2f} mm 与声明板框一致（容差 {tolerance} mm，弧段按扫过角度计算鼓出）",
        )
    ]


def _check_archive(evidence_dir: Path, result: dict[str, Any]) -> list[dict[str, Any]]:
    stored = (result.get("evidence") or {}).get("eprj3")
    resolved = _resolve(evidence_dir, stored)
    if not resolved:
        return [_item("archive", ".eprj3 归档", STATUS_FAIL, "缺少工程归档")]
    try:
        with zipfile.ZipFile(resolved) as archive:
            names = archive.namelist()
            project = None
            for name in names:
                if name.endswith(".eprj3"):
                    project = json.loads(archive.read(name).decode("utf-8"))
                    break
    except Exception as exc:
        return [_item("archive", ".eprj3 归档", STATUS_FAIL, f"归档无法打开: {exc}")]

    if not names:
        return [_item("archive", ".eprj3 归档", STATUS_FAIL, "归档为空")]
    unsafe = [
        name
        for name in names
        if name.startswith("/")
        or name.startswith("\\")
        or re.match(r"^[A-Za-z]:", name)
        or ".." in Path(name).parts
    ]
    if unsafe:
        return [_item("archive", ".eprj3 归档", STATUS_FAIL, f"归档包含不安全路径: {unsafe[0]}")]
    if not isinstance(project, dict) or not project.get("name") or not project.get("owner_uuid"):
        return [_item("archive", ".eprj3 归档", STATUS_FAIL, "工程描述缺少名称或 owner_uuid")]
    return [_item("archive", ".eprj3 归档", STATUS_PASS, f"{len(names)} 个文件，工程描述可解析")]


def _check_drc(result: dict[str, Any], spec: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if result.get("error"):
        items.append(_item("run", "运行状态", STATUS_FAIL, f"{result.get('error_type')}: {result['error']}"))
    else:
        items.append(_item("run", "运行状态", STATUS_PASS, "无运行错误"))

    sch_drc = result.get("steps", {}).get("drc")
    if not isinstance(sch_drc, dict):
        items.append(_item("sch_drc", "原理图 DRC", STATUS_FAIL, "未记录原理图 DRC 原始返回"))
    elif int(sch_drc.get("errorCount", 1)) != 0:
        items.append(_item("sch_drc", "原理图 DRC", STATUS_FAIL, f"errorCount={sch_drc.get('errorCount')}"))
    else:
        items.append(_item("sch_drc", "原理图 DRC", STATUS_PASS, "原理图 DRC 0 error"))

    if not bool(spec.get("pcb")):
        items.append(_item("pcb_drc", "PCB DRC", STATUS_NOT_CHECKED, "该案例不生成 PCB"))
        return items
    pcb_drc = (result.get("steps", {}).get("pcb_export") or {}).get("drc")
    if not isinstance(pcb_drc, dict):
        items.append(_item("pcb_drc", "PCB DRC", STATUS_FAIL, "未记录 PCB DRC 原始返回"))
    elif pcb_drc.get("state") == "passed" or int(pcb_drc.get("totalCount", 1)) == 0:
        items.append(_item("pcb_drc", "PCB DRC", STATUS_PASS, "PCB DRC 0 violation"))
    else:
        items.append(_item("pcb_drc", "PCB DRC", STATUS_FAIL, f"totalCount={pcb_drc.get('totalCount')}"))
    return items


def accept_evidence(
    evidence_dir: Path,
    spec_path: Path | None = None,
    out: Path | None = None,
) -> dict[str, Any]:
    """Re-derive acceptance from artifacts and return a machine-readable report."""
    evidence_dir = evidence_dir.resolve()
    result_path = evidence_dir / "result.json"
    freehand_path = evidence_dir / "freehand.json"
    checks: list[dict[str, Any]] = []

    if not result_path.exists() and freehand_path.exists():
        return _accept_freehand(evidence_dir, freehand_path, spec_path, out)

    if not result_path.exists():
        checks.append(_item("result", "result.json", STATUS_FAIL, f"缺少 {result_path}"))
        report = _report(checks)
        if out:
            _write(out, report)
        return report

    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except Exception as exc:
        checks.append(_item("result", "result.json", STATUS_FAIL, f"无法解析: {exc}"))
        report = _report(checks)
        if out:
            _write(out, report)
        return report

    resolved_spec_path = _load_spec(evidence_dir, result, spec_path)
    spec: dict[str, Any] | None = None
    if resolved_spec_path and resolved_spec_path.exists():
        try:
            spec = json.loads(resolved_spec_path.read_text(encoding="utf-8"))
        except Exception:
            spec = None

    checks.extend(_check_spec(resolved_spec_path, result, spec))
    if spec is None:
        checks.append(_item("spec", "spec", STATUS_FAIL, "spec 不可用，无法继续独立验收"))
        report = _report(checks)
        if out:
            _write(out, report)
        return report

    checks.extend(_check_artifacts(evidence_dir, result, spec))
    ok, detail = verify_manifest(evidence_dir, result)
    checks.append(_item("manifest", "产物哈希清单", STATUS_PASS if ok else STATUS_FAIL, detail))
    checks.extend(_check_netlist(evidence_dir, result, spec))
    checks.extend(_check_bom(evidence_dir, result, spec))
    if bool(spec.get("pcb")):
        checks.extend(_check_pnp(evidence_dir, result, spec))
        checks.extend(_check_gerber(evidence_dir, result, spec))
        checks.extend(_check_placement(evidence_dir, result, spec))
        checks.extend(_check_pnp_matches_placement(evidence_dir, result))
    else:
        checks.append(_item("pnp", "PnP", STATUS_NOT_CHECKED, "该案例不生成 PCB"))
        checks.append(_item("gerber", "Gerber", STATUS_NOT_CHECKED, "该案例不生成 PCB"))
        checks.append(_item("placement", "布局几何", STATUS_NOT_CHECKED, "该案例不生成 PCB"))
        checks.append(
            _item("pnp_placement", "PnP 与本体盒一致", STATUS_NOT_CHECKED, "该案例不生成 PCB")
        )
    checks.extend(_check_archive(evidence_dir, result))
    checks.extend(_check_drc(result, spec))

    report = _report(checks)
    if out:
        _write(out, report)
    return report


def _freehand_result(summary: dict[str, Any]) -> dict[str, Any]:
    """Reshape a freehand meter into the record the checks consume.

    Only bookkeeping fields are translated (artifact names, DRC record, pin
    alias). Nothing here re-derives a verdict: every check still reads the
    artifact bytes.
    """

    drc = summary.get("drc") or {}
    return {
        "case": summary.get("case"),
        "spec": summary.get("spec"),
        "spec_sha256": summary.get("spec_sha256"),
        "evidence": summary.get("evidence") or {},
        "steps": {
            "pins": (summary.get("steps") or {}).get("pins") or {},
            "drc": drc.get("schematic"),
            "pcb_export": {"drc": drc.get("pcb")},
        },
        "error": summary.get("error"),
    }


def _verify_freehand_hashes(evidence_dir: Path, summary: dict[str, Any]) -> tuple[bool, str]:
    recorded = summary.get("artifacts") or {}
    if not recorded:
        return False, "freehand.json 未记录产物哈希"
    bad: list[str] = []
    for name, digest in recorded.items():
        path = evidence_dir / name
        if not path.is_file():
            bad.append(f"{name} 缺失")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            bad.append(f"{name} 哈希不一致")
    if bad:
        return False, "；".join(bad[:4])
    return True, f"{len(recorded)} 件产物与 freehand.json 记录的 SHA-256 一致"


def _accept_freehand(
    evidence_dir: Path,
    freehand_path: Path,
    spec_path: Path | None,
    out: Path | None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    try:
        summary = json.loads(freehand_path.read_text(encoding="utf-8"))
    except Exception as exc:
        checks.append(_item("result", "freehand.json", STATUS_FAIL, f"无法解析: {exc}"))
        report = _report(checks)
        if out:
            _write(out, report)
        return report

    result = _freehand_result(summary)
    checks.append(
        _item(
            "result",
            "运行记录",
            STATUS_PASS if summary.get("status") == "ok" else STATUS_FAIL,
            f"freehand 计划 {summary.get('plan')}，{summary.get('meter', {}).get('calls')} 次工具调用",
        )
    )

    resolved_spec_path = _load_spec(evidence_dir, result, spec_path)
    spec: dict[str, Any] | None = None
    if resolved_spec_path and resolved_spec_path.exists():
        try:
            spec = json.loads(resolved_spec_path.read_text(encoding="utf-8"))
        except Exception:
            spec = None
    if resolved_spec_path is None:
        checks.append(
            _item(
                "spec",
                "spec",
                STATUS_FAIL,
                "freehand 计划没有声明来源 spec，请用 --spec 指一份再验收",
            )
        )
        report = _report(checks)
        if out:
            _write(out, report)
        return report

    checks.extend(_check_spec(resolved_spec_path, result, spec))
    if spec is None:
        checks.append(_item("spec", "spec", STATUS_FAIL, "spec 不可用，无法继续独立验收"))
        report = _report(checks)
        if out:
            _write(out, report)
        return report

    checks.extend(_check_artifacts(evidence_dir, result, spec))
    ok, detail = _verify_freehand_hashes(evidence_dir, summary)
    checks.append(_item("manifest", "产物哈希", STATUS_PASS if ok else STATUS_FAIL, detail))
    checks.extend(_check_netlist(evidence_dir, result, spec))
    checks.extend(_check_bom(evidence_dir, result, spec))
    if bool(spec.get("pcb")):
        checks.extend(_check_pnp(evidence_dir, result, spec))
        checks.extend(_check_gerber(evidence_dir, result, spec))
        if (result.get("evidence") or {}).get("placement"):
            checks.extend(_check_placement(evidence_dir, result, spec))
            checks.extend(_check_pnp_matches_placement(evidence_dir, result))
        else:
            checks.append(
                _item(
                    "placement",
                    "布局几何",
                    STATUS_NOT_CHECKED,
                    "freehand 没有导出布局本体盒；这一项看 PnP 坐标与 PCB DRC",
                )
            )
            checks.append(
                _item(
                    "pnp_placement",
                    "PnP 与本体盒一致",
                    STATUS_NOT_CHECKED,
                    "freehand 没有导出布局本体盒，无法与 PnP 互核",
                )
            )
    else:
        checks.append(_item("pnp", "PnP", STATUS_NOT_CHECKED, "该案例不生成 PCB"))
        checks.append(_item("gerber", "Gerber", STATUS_NOT_CHECKED, "该案例不生成 PCB"))
        checks.append(_item("placement", "布局几何", STATUS_NOT_CHECKED, "该案例不生成 PCB"))
        checks.append(
            _item("pnp_placement", "PnP 与本体盒一致", STATUS_NOT_CHECKED, "该案例不生成 PCB")
        )
    checks.extend(_check_archive(evidence_dir, result))
    checks.extend(_check_drc(result, spec))

    report = _report(checks)
    if out:
        _write(out, report)
    return report


def _report(checks: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {
        STATUS_PASS: sum(1 for item in checks if item["status"] == STATUS_PASS),
        STATUS_FAIL: sum(1 for item in checks if item["status"] == STATUS_FAIL),
        STATUS_NOT_CHECKED: sum(1 for item in checks if item["status"] == STATUS_NOT_CHECKED),
    }
    return {
        "status": STATUS_FAIL if counts[STATUS_FAIL] else STATUS_PASS,
        "summary": counts,
        "checks": checks,
    }


def _write(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
