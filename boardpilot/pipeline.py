"""Design compilation pipeline: spec -> JLCEDA Pro project -> evidence."""

from __future__ import annotations

import io
import json
import re
import shutil
import time
import traceback
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import js
from .diagnostics import build_planner_feedback
from .eda import EdaError, LcedaCLI
from .manifest import write_manifest
from .netlist import parse_designator_list, parse_protel, pin_alias
from .mechanical import VALID_CONNECTOR_KINDS, evaluate_board_advice, mounting_holes_mil
from .packing import apply_packing_floor
from .schcheck import CLEARANCE, describe, label_collisions, label_stub_end
from .speccheck import check_spec_data, has_error
from .spechash import normalized_spec_hash
from .txn import Transaction

ROOT = Path(__file__).resolve().parents[1]

_ROUTE_LENGTH = re.compile(r"len (\d+)")


def _attach_route_length(step: dict[str, Any]) -> None:
    """Lift the router's reported wire length out of its free-text log."""
    for key in ("route", "routeRetry"):
        entry = step.get(key)
        if not isinstance(entry, dict):
            continue
        tail = str((entry.get("log") or {}).get("tail") or "")
        match = _ROUTE_LENGTH.search(tail)
        if match:
            entry["length"] = int(match.group(1))


def placement_part_boxes(placement: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return the per-part body boxes from a placement report.

    The EDA placement job nests the boxes under ``body.parts`` while older
    runs wrote them straight on ``placement.parts``.  Both shapes appear in
    ``evidence/``, so every reader goes through this one accessor: a reader
    that only knew the flat shape fed an empty list into the packing floor
    and silently skipped it.
    """
    if not isinstance(placement, dict):
        return []
    body = placement.get("body")
    nested = body.get("parts") if isinstance(body, dict) else None
    parts = nested or placement.get("parts") or []
    return [item for item in parts if isinstance(item, dict)]


def _repo_display_path(path: Path) -> str:
    """Return a repo-relative POSIX path when the path is inside the repo."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def connector_kind_overrides(spec: "DesignSpec") -> dict[str, str]:
    """Keep only usable designator->kind overrides for the EDA snippet.

    ``check_mechanical`` already reports bad entries as spec errors; filtering
    here keeps an unvalidated spec from turning a typo into "no reserve".
    """
    raw = spec.mechanical.get("connector_kinds")
    if not isinstance(raw, dict):
        return {}
    refs = {part.ref for part in spec.parts}
    return {
        str(ref): str(kind).lower()
        for ref, kind in raw.items()
        if str(ref) in refs and str(kind).lower() in VALID_CONNECTOR_KINDS
    }


# --------------------------------------------------------------------------- model
@dataclass
class Part:
    ref: str
    lcsc: str
    x: float
    y: float
    rotation: float = 0.0
    name: str | None = None
    library_uuid: str | None = None


@dataclass
class Net:
    name: str
    pins: list[str]
    kind: str = "signal"  # signal | power | ground
    trunk: str = "above"  # above | below | direct
    margin: float = 60.0


@dataclass
class DesignSpec:
    name: str
    friendly_name: str
    description: str
    parts: list[Part]
    nets: list[Net]
    exports: dict[str, str] = field(default_factory=dict)
    connectivity: str = "wires"  # wires | labels
    pcb: bool = False
    pcb_auto: bool = False
    pcb_placement: str = "auto"  # auto | shelf | none | autocorrect
    board_width: float = 1000
    board_height: float = 800
    layers: int = 2
    board_margin: float = 100
    board_gap: float = 150
    mechanical: dict[str, Any] = field(default_factory=dict)
    route_budget_s: int = 600
    contain_margin: float = 150
    overlap_clearance: float = 30
    autocorrect_iterations: int = 24
    autocorrect_compact: bool = True
    compact_step: float = 40
    compact_rounds: int = 3
    drc_repair_passes: int = 3
    export_3d: bool = True
    no_connect: list[str] = field(default_factory=list)
    label_stub: float = 0.0  # labels mode: draw a stub wire and label its end

    @classmethod
    def load(cls, path: Path) -> "DesignSpec":
        data = json.loads(path.read_text(encoding="utf-8"))
        parts = [Part(**item) for item in data["parts"]]
        nets = [Net(**item) for item in data["nets"]]
        exports = data.get("exports", {})
        return cls(
            name=data["name"],
            friendly_name=data.get("friendly_name", data["name"]),
            description=data.get("description", ""),
            parts=parts,
            nets=nets,
            exports=exports,
            connectivity=data.get("connectivity", "wires"),
            pcb=bool(data.get("pcb", False)),
            pcb_auto=bool(data.get("pcb_auto", False)),
            pcb_placement=str(data.get("pcb_placement", "auto")),
            board_width=float(data.get("board_width", 1000)),
            board_height=float(data.get("board_height", 800)),
            layers=int(data.get("layers", 2)),
            board_margin=float(data.get("board_margin", 100)),
            board_gap=float(data.get("board_gap", 150)),
            mechanical=dict(data.get("mechanical") or {}),
            route_budget_s=int(data.get("route_budget_s", 600)),
            contain_margin=float(data.get("contain_margin", 150)),
            overlap_clearance=float(data.get("overlap_clearance", 30)),
            autocorrect_iterations=int(data.get("autocorrect_iterations", 24)),
            autocorrect_compact=bool(data.get("autocorrect_compact", True)),
            compact_step=float(data.get("compact_step", 40)),
            compact_rounds=int(data.get("compact_rounds", 3)),
            drc_repair_passes=int(data.get("drc_repair_passes", 3)),
            export_3d=bool(data.get("export_3d", True)),
            no_connect=list(data.get("no_connect", [])),
            label_stub=float(data.get("label_stub", 0)),
        )


# --------------------------------------------------------------------------- router
class Router:
    """Simple orthogonal bus router using real pin geometry."""

    def __init__(
        self,
        nets: list[Net],
        pins: dict[str, list[dict[str, Any]]],
        connectivity: str = "wires",
        label_stub: float = 0.0,
    ) -> None:
        self.nets = nets
        self.pins = pins
        self.connectivity = connectivity
        self.label_stub = max(0.0, float(label_stub))
        self.lane: dict[str, int] = {"left": 0, "right": 0, "top": 0, "bottom": 0}
        self.above_index = 0
        self.below_index = 0

    def _pin(self, ref: str, key: str) -> dict[str, Any]:
        candidates = self.pins.get(ref, [])
        for pin in candidates:
            if str(pin.get("pinNumber")) == str(key) or str(pin.get("pinName")) == str(key):
                return pin
        raise EdaError(f"引脚不存在: {ref}.{key}（可用: {[p.get('pinNumber') for p in candidates]}）")

    def _stub(self, pin: dict[str, Any]) -> tuple[float, float]:
        side = pin.get("side") or "right"
        side = side if side in self.lane else "right"
        offset = 30 + 12 * self.lane[side]
        self.lane[side] += 1
        x, y = float(pin["x"]), float(pin["y"])
        if side == "left":
            return x - offset, y
        if side == "right":
            return x + offset, y
        if side == "top":
            return x, y - offset
        return x, y + offset

    def route(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        wires: list[dict[str, Any]] = []
        flags: list[dict[str, Any]] = []
        labels: list[dict[str, Any]] = []

        if self.connectivity == "labels":
            for net in self.nets:
                resolved = [self._pin(*pin_ref.split(".", 1)) for pin_ref in net.pins]
                for pin in resolved:
                    if self.label_stub:
                        # A dense symbol (LQFP-48 puts pins 10 units apart) makes
                        # the backend merge two labels that sit on neighbouring
                        # pins. Giving every label its own named stub wire
                        # removes the ambiguity: the wire, not the neighbour,
                        # decides which net the anchor belongs to.
                        end = label_stub_end(pin, self.label_stub)
                        wires.append(
                            {"net": net.name, "line": [[pin["x"], pin["y"]], [end[0], end[1]]]}
                        )
                        labels.append(
                            {"net": net.name, "x": end[0], "y": end[1], "rotation": 0}
                        )
                        continue
                    labels.append({
                        "net": net.name,
                        "x": pin["x"],
                        "y": pin["y"],
                        "rotation": 0,
                    })
                if net.kind in {"power", "ground"} and len(resolved) >= 2:
                    pin = resolved[0]
                    flags.append({
                        "net": net.name,
                        "type": "Power" if net.kind == "power" else "Ground",
                        "x": pin["x"],
                        "y": pin["y"],
                        "rotation": 0,
                    })
            return wires, flags, labels

        for net in self.nets:
            resolved = [self._pin(*pin_ref.split(".", 1)) for pin_ref in net.pins]
            if not resolved:
                continue

            # A single-pin power net only needs a net flag on the pin.
            if len(resolved) == 1:
                if net.kind in {"power", "ground"}:
                    pin = resolved[0]
                    flags.append({
                        "net": net.name,
                        "type": "Power" if net.kind == "power" else "Ground",
                        "x": pin["x"],
                        "y": pin["y"],
                        "rotation": 0,
                    })
                continue

            # A two-pin net on the same horizontal line is a single segment.
            ys = {round(float(p["y"]), 3) for p in resolved}
            if len(resolved) == 2 and len(ys) == 1 and net.trunk != "direct":
                a, b = sorted(resolved, key=lambda p: float(p["x"]))
                wires.append({"net": net.name, "line": [[a["x"], a["y"]], [b["x"], b["y"]]]})
                continue

            if net.trunk == "direct":
                for pin in resolved[1:]:
                    wires.append({
                        "net": net.name,
                        "line": [[resolved[0]["x"], resolved[0]["y"]], [pin["x"], pin["y"]]],
                    })
                continue

            points = [self._stub(p) for p in resolved]
            if net.trunk == "above":
                trunk_y = min(float(p["y"]) for p in resolved) - net.margin - 20 * self.above_index
                self.above_index += 1
            else:
                trunk_y = max(float(p["y"]) for p in resolved) + net.margin + 15 * self.below_index
                self.below_index += 1

            for pin, (sx, sy) in zip(resolved, points):
                branch = [[pin["x"], pin["y"]], [sx, sy]]
                if round(sy, 3) != round(trunk_y, 3):
                    branch.append([sx, trunk_y])
                wires.append({"net": net.name, "line": branch})

            xs = [p[0] for p in points]
            wires.append({"net": net.name, "line": [[min(xs), trunk_y], [max(xs), trunk_y]]})

            if net.kind in {"power", "ground"}:
                flag_type = "Power" if net.kind == "power" else "Ground"
                flags.append({
                    "net": net.name,
                    "type": flag_type,
                    "x": min(xs),
                    "y": trunk_y,
                    "rotation": 0,
                })

        return wires, flags, labels


# --------------------------------------------------------------------------- pipeline
class Pipeline:
    def __init__(self, cli: LcedaCLI | None = None) -> None:
        self.cli = cli or LcedaCLI()

    def run(self, spec_path: Path, evidence_dir: Path) -> dict[str, Any]:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        started = time.time()
        result: dict[str, Any] = {
            "case": None,
            "cli": Path(self.cli.executable).name,
            "cli_version": "unknown",
            "session": None,
            "spec": _repo_display_path(Path(spec_path)),
            "spec_sha256": None,
            "spec_check": [],
            "steps": {},
        }
        txn: Transaction | None = None
        try:
            spec_bytes = spec_path.read_bytes()
            raw_spec = json.loads(spec_bytes)
            spec_hash = normalized_spec_hash(spec_path)
            spec_issues = check_spec_data(raw_spec)
            result["spec_sha256"] = spec_hash
            result["spec_check"] = spec_issues
            if has_error(spec_issues):
                details = "; ".join(f"[{item['code']}] {item['message']}" for item in spec_issues)
                raise EdaError(f"spec 预检未通过: {details}")
            spec = DesignSpec.load(spec_path)
            result["case"] = spec.name
            result["cli_version"] = self.cli.version()
            session = self.cli.open(headless=True)
            result["session"] = session
            projects_root = self._projects_root(session)
            run_ts = int(time.time())
            bootstrap = self.cli.invoke(
                session,
                js.BOOTSTRAP,
                {
                    "friendlyName": f"{spec.friendly_name} {run_ts}",
                    "projectName": f"bp-{spec.name.replace('_', '-')}-{run_ts}",
                    "description": spec.description,
                    "projectsRoot": projects_root,
                },
            )
            recorded_bootstrap = {
                **bootstrap,
                "projectDir": "[local LCEDA-Pro project directory]",
            }
            result["steps"]["bootstrap"] = recorded_bootstrap
            # Snapshot the freshly created folder project before any write, so
            # a later failure can restore the skeleton byte-for-byte instead of
            # leaving a half-wired project for the next run to inherit.
            txn = Transaction(Path(bootstrap["projectDir"])).begin()

            resolved = self.cli.invoke(
                session,
                js.RESOLVE_PARTS,
                {"lcscIds": sorted({p.lcsc for p in spec.parts})},
            )
            result["steps"]["resolve"] = resolved
            library_uuid = resolved["systemLibraryUuid"]
            for part in spec.parts:
                meta = resolved["parts"].get(part.lcsc)
                if not meta:
                    raise EdaError(f"未找到器件 {part.ref} ({part.lcsc})")
                if meta.get("error"):
                    raise EdaError(f"器件 {part.ref} ({part.lcsc}) 查询失败: {meta['error']}")
                name = meta.get("name")
                if not name:
                    raise EdaError(f"器件 {part.ref} ({part.lcsc}) 缺少库名称")
                part.name = name
                part.library_uuid = library_uuid

            added = self.cli.invoke(
                session,
                js.ADD_PARTS,
                {
                    "projectId": bootstrap["projectId"],
                    "schematicName": bootstrap["schematicName"],
                    "pageName": bootstrap["pageName"],
                    "libraryUuid": library_uuid,
                    "parts": [
                        {
                            "ref": p.ref,
                            "name": p.name,
                            "x": p.x,
                            "y": p.y,
                            "rotation": p.rotation,
                        }
                        for p in spec.parts
                    ],
                },
            )
            result["steps"]["added"] = added

            primitive_ids = {ref: value["primitiveId"] for ref, value in added.items()}
            pins = self.cli.invoke(
                session,
                js.GET_PINS,
                {
                    "projectId": bootstrap["projectId"],
                    "schematicName": bootstrap["schematicName"],
                    "pageName": bootstrap["pageName"],
                    "refs": list(primitive_ids),
                    "primitiveIds": primitive_ids,
                },
            )
            result["steps"]["pins"] = pins

            # Labels mode drops one label on every pin, so two parts whose pins
            # sit almost on top of each other silently become one net — the
            # backend then rejects the label halfway through the run. Catch it
            # here, while nothing has been written to the project yet.
            if spec.connectivity == "labels":
                collisions = label_collisions(spec.nets, pins, spec.no_connect, stub=spec.label_stub)
                result["steps"]["sch_label_check"] = {
                    "ok": not collisions,
                    "clearance": dict(CLEARANCE),
                    "collisions": collisions,
                }
                if collisions:
                    raise EdaError(
                        "原理图坐标冲突（labels 模式下标签会并成同一个网络）: "
                        + describe(collisions)
                        + "。把冲突器件拉开，或改用 connectivity=wires"
                    )

            wires, flags, labels = Router(
                spec.nets, pins, spec.connectivity, spec.label_stub
            ).route()
            result["routes"] = {"wires": wires, "flags": flags, "labels": labels}
            result["steps"]["wires"] = self.cli.invoke(
                session,
                js.ADD_WIRES,
                {
                    "projectId": bootstrap["projectId"],
                    "schematicName": bootstrap["schematicName"],
                    "pageName": bootstrap["pageName"],
                    "wires": wires,
                },
            )
            result["steps"]["flags"] = self.cli.invoke(
                session,
                js.ADD_FLAGS,
                {
                    "projectId": bootstrap["projectId"],
                    "schematicName": bootstrap["schematicName"],
                    "pageName": bootstrap["pageName"],
                    "flags": flags,
                },
            )
            result["steps"]["labels"] = self.cli.invoke(
                session,
                js.ADD_LABELS,
                {
                    "projectId": bootstrap["projectId"],
                    "schematicName": bootstrap["schematicName"],
                    "pageName": bootstrap["pageName"],
                    "labels": labels,
                },
            )

            no_connect_pins: list[dict[str, Any]] = []
            for pin_ref in spec.no_connect:
                ref, key = pin_ref.split(".", 1)
                pin = next(
                    (
                        item
                        for item in pins.get(ref, [])
                        if str(item.get("pinNumber")) == key or str(item.get("pinName")) == key
                    ),
                    None,
                )
                if not pin:
                    raise EdaError(f"引脚不存在: {pin_ref}")
                no_connect_pins.append(
                    {"primitiveId": primitive_ids[ref], "pinId": pin["pinId"]}
                )
            if no_connect_pins:
                result["steps"]["no_connect"] = self.cli.invoke(
                    session,
                    js.SET_NO_CONNECT,
                    {
                        "projectId": bootstrap["projectId"],
                        "schematicName": bootstrap["schematicName"],
                        "pageName": bootstrap["pageName"],
                        "pins": no_connect_pins,
                    },
                )

            exports = spec.exports or {}
            netlist_file = exports.get("netlist", f"{spec.name}.net")
            bom_file = exports.get("bom", f"{spec.name}_bom.csv")
            png_file = exports.get("png", f"{spec.name}_schematic.png")
            export_result = self.cli.invoke(
                session,
                js.FINALIZE,
                {
                    "projectId": bootstrap["projectId"],
                    "projectDir": bootstrap["projectDir"],
                    "netlistName": spec.name,
                    "bomName": spec.name + "_BOM",
                    "pngName": spec.name + "_SCH",
                    "netlistFile": netlist_file,
                    "bomFile": bom_file,
                    "pngFile": png_file,
                },
            )
            result["steps"]["export"] = export_result

            try:
                result["steps"]["drc"] = self.cli.invoke(session, js.CHECK_DRC)
            except EdaError as exc:
                result["steps"]["drc"] = {"error": str(exc), "errorCount": 1}

            if spec.pcb:
                try:
                    result["steps"]["pcb_create"] = self.cli.invoke(
                        session,
                        js.CREATE_PCB,
                        {
                            "projectId": bootstrap["projectId"],
                            "schematicUuid": bootstrap["schematicUuid"],
                            "width": spec.board_width,
                            "height": spec.board_height,
                            "layers": spec.layers,
                            "mountingHoles": mounting_holes_mil(spec.mechanical),
                        },
                        timeout_ms=180_000,
                    )
                except EdaError as exc:
                    result["steps"]["pcb_create"] = {"error": str(exc)}

                if spec.pcb_auto and result["steps"]["pcb_create"].get("imported"):
                    # Two routing attempts share the budget: fast engine first,
                    # completion-first engine only if DRC rejects the first.
                    total_budget = max(180, min(spec.route_budget_s, 780))
                    per_attempt = max(120, total_budget // 2)
                    try:
                        result["steps"]["pcb_auto"] = self.cli.invoke(
                            session,
                            js.PCB_AUTO,
                            {
                                "pcbUuid": result["steps"]["pcb_create"].get("pcbUuid"),
                                "placement": spec.pcb_placement,
                                "boardWidth": spec.board_width,
                                "boardHeight": spec.board_height,
                                "boardMargin": spec.board_margin,
                                "boardGap": spec.board_gap,
                                "containMargin": spec.contain_margin,
                                "overlapClearance": spec.overlap_clearance,
                                "autocorrectIterations": spec.autocorrect_iterations,
                                "autocorrectCompact": spec.autocorrect_compact,
                                "compactStep": spec.compact_step,
                                "compactRounds": spec.compact_rounds,
                                "drcRepairPasses": spec.drc_repair_passes,
                                "nets": [{"name": net.name, "pins": list(net.pins)} for net in spec.nets],
                                "connectorKinds": connector_kind_overrides(spec),
                                "layoutBudgetMs": min(180, per_attempt) * 1000,
                                "routeBudgetMs": per_attempt * 1000,
                            },
                            timeout_ms=min(total_budget + 300, 1080) * 1000,
                        )
                    except EdaError as exc:
                        result["steps"]["pcb_auto"] = {"error": str(exc)}
                    if isinstance(result["steps"].get("pcb_auto"), dict):
                        _attach_route_length(result["steps"]["pcb_auto"])
                        placement = result["steps"]["pcb_auto"].get("placement")
                        if isinstance(placement, dict):
                            advice = placement.get("board_advice")
                            if isinstance(advice, dict):
                                apply_packing_floor(
                                    advice,
                                    placement_part_boxes(placement),
                                    spec.contain_margin,
                                    spec.board_width,
                                    spec.board_height,
                                )
                            if spec.mechanical:
                                verdict = evaluate_board_advice(
                                    advice if isinstance(advice, dict) else None,
                                    spec.board_width,
                                    spec.board_height,
                                    spec.mechanical,
                                )
                                if verdict:
                                    if isinstance(advice, dict):
                                        advice["enclosure"] = verdict
                                    else:
                                        placement["mechanical"] = verdict

                if result["steps"]["pcb_create"].get("pcbUuid"):
                    try:
                        result["steps"]["pcb_export"] = self.cli.invoke(
                            session,
                            js.PCB_EXPORT,
                            {
                                "name": spec.name,
                                "projectDir": bootstrap["projectDir"],
                                "gerberFile": f"{spec.name}_gerber.zip",
                                "pnpFile": f"{spec.name}_pnp.csv",
                                "pdfFile": f"{spec.name}_pcb.pdf",
                                "stepFile": f"{spec.name}_3d.step",
                                "skip3d": not spec.export_3d,
                                "pcbUuid": result["steps"]["pcb_create"]["pcbUuid"],
                                "pcb3dFile": f"{spec.name}_pcb3d.png",
                                "orderUrlFile": f"{spec.name}_order_url.txt",
                            },
                            timeout_ms=300_000,
                        )
                    except EdaError as exc:
                        result["steps"]["pcb_export"] = {"error": str(exc)}
                else:
                    result["steps"]["pcb_export"] = {"skipped": "PCB 创建未成功，跳过导出"}

            if spec.pcb:
                result["dfm"] = (result["steps"].get("pcb_export") or {}).get(
                    "dfmAvailability"
                )

            project_dir = Path(bootstrap["projectDir"])
            copied: dict[str, str | None] = {}
            artifact_names = [("netlist", netlist_file), ("bom", bom_file), ("png", png_file)]
            if spec.pcb:
                artifact_names += [
                    ("gerber", f"{spec.name}_gerber.zip"),
                    ("pnp", f"{spec.name}_pnp.csv"),
                    ("pcb_pdf", f"{spec.name}_pcb.pdf"),
                    ("step", f"{spec.name}_3d.step"),
                    ("pcb3d_png", f"{spec.name}_pcb3d.png"),
                    ("order_url", f"{spec.name}_order_url.txt"),
                ]
            for key, name in artifact_names:
                src = project_dir / name
                if src.exists():
                    dst = evidence_dir / name
                    shutil.copy2(src, dst)
                    copied[key] = dst.name
                else:
                    copied[key] = None

            exclude_names = {name for name in copied.values() if name}
            copied["eprj3"] = self._package_project(
                project_dir,
                evidence_dir / f"{spec.name}_eprj3.zip",
                exclude_names,
            )

            if copied.get("pcb_pdf"):
                try:
                    pcb_png = evidence_dir / f"{spec.name}_pcb.png"
                    self._render_pcb_preview(evidence_dir / copied["pcb_pdf"], pcb_png)
                    copied["pcb_png"] = pcb_png.name
                except Exception:
                    # The PDF is the required artifact; PNG is a convenience preview.
                    copied["pcb_png"] = None

            # Export the body boxes as raw geometry, not just as a self-reported
            # overlap count.  acceptance can then re-derive overlap/containment
            # from this file without reopening the EDA session.
            placement = ((result["steps"].get("pcb_auto") or {}).get("placement") or {})
            if spec.pcb and isinstance(placement, dict):
                geometry_parts = placement_part_boxes(placement)
                boxes = [
                    {
                        "designator": str(item.get("designator") or ""),
                        "minX": item.get("minX"),
                        "maxX": item.get("maxX"),
                        "minY": item.get("minY"),
                        "maxY": item.get("maxY"),
                    }
                    for item in geometry_parts
                    if isinstance(item, dict) and item.get("designator")
                ]
                if boxes:
                    placement_name = f"{spec.name}_placement.json"
                    (evidence_dir / placement_name).write_text(
                        json.dumps(
                            {
                                "schema": "boardpilot-placement-v1",
                                "strategy": placement.get("strategy"),
                                "board": {
                                    "width": spec.board_width,
                                    "height": spec.board_height,
                                    "edge": spec.contain_margin,
                                },
                                "parts": boxes,
                            },
                            ensure_ascii=False,
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                    copied["placement"] = placement_name

            result["evidence"] = copied

            netlist_text = ""
            if copied.get("netlist"):
                netlist_text = (evidence_dir / copied["netlist"]).read_text(
                    encoding="utf-8", errors="replace"
                )
            result["checks"] = self._checks(
                spec, netlist_text, copied, result["steps"], pins
            )

            if spec.pcb and copied.get("gerber") and copied.get("pnp"):
                try:
                    from .fab import inspect_gerber, inspect_pnp, pnp_within_board

                    gerber_info = inspect_gerber(evidence_dir / copied["gerber"])
                    pnp_info = inspect_pnp(evidence_dir / copied["pnp"])
                    result["fab"] = {
                        "gerber": gerber_info,
                        "pnp": pnp_info,
                        "pnp_inside_board": pnp_within_board(
                            pnp_info, spec.board_width, spec.board_height
                        ),
                    }
                    result["checks"]["gerber_layers_ok"] = bool(gerber_info["ok"])
                    result["checks"]["pnp_designators_ok"] = {
                        part.ref for part in spec.parts
                    }.issubset(set(pnp_info["designators"]))
                except Exception as exc:
                    result["fab"] = {"error": str(exc), "error_type": type(exc).__name__}
                    result["checks"]["gerber_layers_ok"] = False
                    result["checks"]["pnp_designators_ok"] = False

            planner_feedback = build_planner_feedback(result)
            result["planner_feedback"] = planner_feedback
            result["diagnostics"] = planner_feedback["diagnostics"]

            if txn is not None:
                txn.notes_from_steps(result["steps"])
                result["txn"] = txn.commit()
                txn = None
            result["ok"] = all(result["checks"].values())
        except Exception as exc:
            result["ok"] = False
            result["error"] = str(exc)
            result["error_type"] = type(exc).__name__
            if txn is not None:
                # Restore the pre-write snapshot and keep the journal as part of
                # the failure evidence: a rollback that cannot be verified is a
                # second failure, so it is reported rather than swallowed.
                result["txn"] = txn.rollback(error=str(exc))
                txn = None
            # ``str(exc)`` alone rarely says where it broke.  Keep the last
            # frame as "file:line in func" so a failed run is diagnosable
            # without re-running it under a debugger.
            frame = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
            if frame is not None:
                result["error_frame"] = f"{Path(frame.filename).name}:{frame.lineno} in {frame.name}"
            result["duration_s"] = round(time.time() - started, 2)
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / "result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            raise
        finally:
            if result.get("session"):
                self.cli.close(str(result["session"]))

        result["duration_s"] = round(time.time() - started, 2)
        # The planner feedback is derived from result.json, so it belongs to
        # the run and must exist *before* the seal.  Leaving it to a separate
        # `boardpilot feedback` call is what made freshly produced evidence
        # fail `accept` with "feedback.json drifted" until someone remembered
        # the extra commands.
        (evidence_dir / "feedback.json").write_text(
            json.dumps(result["planner_feedback"], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (evidence_dir / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        # A run that stops at result.json is not self-verifying: `accept` needs
        # a byte-level manifest, and until now that came from a separate
        # `boardpilot manifest` call people had to remember. Forgetting it
        # left every artifact "unexplained" or, worse, a stale manifest that
        # silently failed months later. Seal the evidence here, after the
        # self-report is final.
        try:
            write_manifest(evidence_dir)
        except Exception as exc:  # a broken seal is a run failure, not a warning
            result["ok"] = False
            result["manifest_error"] = str(exc)
            result["manifest_error_type"] = type(exc).__name__
            (evidence_dir / "result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            raise
        return result

    @staticmethod
    def _package_project(
        project_dir: Path, zip_path: Path, exclude_names: set[str]
    ) -> str | None:
        """Archive the folder-based .eprj3 project without exporting evidence copies."""
        if not project_dir.is_dir():
            return None

        files = [
            src
            for src in project_dir.rglob("*")
            if src.is_file()
            and src.relative_to(project_dir).as_posix() not in exclude_names
        ]
        if not files:
            return None

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for src in sorted(files):
                rel = src.relative_to(project_dir)
                archive.write(src, Path(project_dir.name) / rel)
        return zip_path.name if zip_path.stat().st_size > 0 else None

    def _projects_root(self, session: str) -> str:
        paths = self.cli.invoke(
            session,
            "return await eda.sys_FileSystem.getProjectsPaths();",
        )
        if not paths:
            raise EdaError("无法获取工程目录")
        return str(paths[0]).replace("\\", "/").rstrip("/")

    @staticmethod
    def _render_pcb_preview(pdf_path: Path, out_png: Path) -> str:
        import pymupdf  # optional dependency: pymupdf

        data = pdf_path.read_bytes()
        if data[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = archive.namelist()
                preferred = (
                    next((n for n in names if "装配图顶层" in n), None)
                    or next((n for n in names if "顶面" in n), None)
                    or names[0]
                )
                data = archive.read(preferred)
        doc = pymupdf.open(stream=data, filetype="pdf")
        # Page 1 of the paged export is the designator map: grey body boxes and
        # refdes text, which reads like a diagram of nothing. The assembly view
        # (most vector paths, and not the BOM table) is the page people
        # recognise as "the board", so render that and keep page 1 as fallback.
        page_index = 0
        best = -1
        for index, page in enumerate(doc):
            if "Quantity" in (page.get_text() or ""):
                continue
            count = len(page.get_drawings())
            if count > best:
                best, page_index = count, index
        pix = doc[page_index].get_pixmap(matrix=pymupdf.Matrix(2, 2))
        pix.save(out_png)
        return out_png.as_posix()

    @staticmethod
    def _checks(
        spec: DesignSpec,
        netlist: str,
        copied: dict[str, Any],
        steps: dict[str, Any],
        pins: dict[str, list[dict[str, Any]]],
    ) -> dict[str, bool]:
        drc = steps.get("drc", {})
        checks: dict[str, bool] = {
            "netlist_saved": bool(copied.get("netlist")),
            "bom_saved": bool(copied.get("bom")),
            "png_saved": bool(copied.get("png")),
            "eprj3_saved": bool(copied.get("eprj3")),
            "sch_drc_no_error": int(drc.get("errorCount", 1)) == 0,
        }
        if spec.pcb:
            pcb_create = steps.get("pcb_create", {})
            checks["pcb_created"] = bool(pcb_create.get("pcbUuid"))
            checks["pcb_imported"] = bool(pcb_create.get("imported"))
            checks["pcb_outline"] = bool(pcb_create.get("outline"))
            expected_holes = len(mounting_holes_mil(spec.mechanical))
            if expected_holes:
                checks["pcb_mounting_holes"] = (
                    int(pcb_create.get("mountingHoleCount") or 0) == expected_holes
                )
                checks["pcb_mounting_holes_no_error"] = not pcb_create.get("mountingHoleError")
            pcb_auto = steps.get("pcb_auto") or {}
            if spec.pcb_auto:
                route = pcb_auto.get("route") or {}
                checks["pcb_route_job_completed"] = bool(
                    (route.get("status") or {}).get("state") == "completed"
                    or pcb_auto.get("routeFallback")
                )
                checks["pcb_route_drc_gate"] = bool(
                    pcb_auto.get("drcAfterRoute") is True
                    or pcb_auto.get("drcAfterRetry") is True
                )
                placement = pcb_auto.get("placement") or {}
                if placement.get("strategy") in {"shelf", "shelf->auto"}:
                    # A silently half-placed board routes badly and reports
                    # confusing No Connection errors, so verify every part landed.
                    # A shelf->auto fallback must prove the auto layout produced
                    # boxes for every part; the strategy name alone is not proof.
                    checks["pcb_placement_complete"] = (
                        not placement.get("skipped")
                        and int(placement.get("placed") or 0) >= len(spec.parts)
                    ) if placement.get("strategy") == "shelf" else False
                if placement.get("strategy") == "autocorrect":
                    # Containment/overlap repair must not leave footprints outside
                    # the outline or on top of each other.
                    checks["pcb_placement_complete"] = int(placement.get("remaining_overlaps") or 0) == 0
                    checks["pcb_placement_inside_board"] = int(placement.get("outside_board") or 0) == 0
                    checks["pcb_placement_no_oversize"] = not placement.get("oversize")
                    # A pad-only box can be zero-height and still report no overlap.
                    # Require every reported part to have a real two-dimensional
                    # extent (body + pads), so this bug cannot silently return.
                    parts = placement.get("parts") or []
                    checks["pcb_placement_body_box"] = bool(parts) and all(
                        float(p.get("maxX", 0)) > float(p.get("minX", 0)) + 0.01
                        and float(p.get("maxY", 0)) > float(p.get("minY", 0)) + 0.01
                        for p in parts
                    )
                body = placement.get("body") or {}
                body_parts = body.get("parts") or []
                if body_parts:
                    # Auto/shelf placement also gets a body-box audit. The EDA
                    # auto layout can look fine in pad space while packages
                    # collide, so audit both dimensions and pairwise overlap.
                    checks["pcb_placement_body_box"] = all(
                        float(p.get("maxX", 0)) > float(p.get("minX", 0)) + 0.01
                        and float(p.get("maxY", 0)) > float(p.get("minY", 0)) + 0.01
                        for p in body_parts
                    )
                    checks["pcb_placement_no_body_overlap"] = int(body.get("overlaps") or 0) == 0
                    # A dropped part used to disappear from the audit: all() over
                    # the remaining boxes still passed.  Require the count and
                    # the outside-board count to agree.
                    checks["pcb_placement_body_count"] = (
                        int(body.get("missing") or 0) == 0
                        and len(body_parts) >= len(spec.parts)
                    )
                    checks["pcb_placement_body_inside_board"] = int(body.get("outside") or 0) == 0
                    if placement.get("strategy") == "shelf->auto":
                        checks["pcb_placement_complete"] = checks["pcb_placement_body_count"]
                elif placement.get("strategy") in {"auto", "shelf", "shelf->auto"}:
                    checks["pcb_placement_body_count"] = False
            pcb_export = steps.get("pcb_export", {})
            pcb_drc = pcb_export.get("drc") or {}
            checks["pcb_drc_no_error"] = (
                pcb_drc.get("state") == "passed" or int(pcb_drc.get("totalCount", 1)) == 0
            )
            checks["gerber_saved"] = bool(copied.get("gerber"))
            checks["pnp_saved"] = bool(copied.get("pnp"))
            checks["pcb_pdf_saved"] = bool(copied.get("pcb_pdf"))
            dfm_info = pcb_export.get("dfmAvailability") or {}
            if isinstance(dfm_info, dict) and dfm_info.get("available"):
                checks["dfm_no_issue"] = not (pcb_export.get("dfm") or {}).get("issues")
        designator_list = set(parse_designator_list(netlist))
        for part in spec.parts:
            # Do not use a substring test here: netlist text contains ``U10``
            # while a component named ``U1`` must still be reported missing.
            checks[f"designator:{part.ref}"] = part.ref in designator_list
        parsed = parse_protel(netlist)
        alias = pin_alias(pins)
        for net in spec.nets:
            # Single-pin power nets are represented by flags and are omitted by
            # the Protel exporter, which only lists nets with >= 2 component pins.
            if len(net.pins) >= 2:
                checks[f"net:{net.name}"] = net.name in netlist
                expected = {alias.get(pin, pin) for pin in net.pins}
                checks[f"net_membership:{net.name}"] = expected == parsed.get(net.name, set())
        return checks





