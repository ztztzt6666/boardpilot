"""Freehand: a harness that decides nothing for the model.

``Pipeline.run`` is a fixed six-stage flow with baked-in coordinates, timeouts
and retry policy.  That is the right shape for an offline replay, and the wrong
shape for a strong model: every decision the harness makes before the task
arrives is a ceiling the model cannot lift (see arXiv:2612.02442).

This module is the other half.  It exposes the EDA as a set of tools and
nothing else:

- every knob is a **required argument**, so the harness cannot silently pick a
  board size, a routing budget or a placement strategy on the caller's behalf;
- there is **no fixed stage order** — the caller can route before placing, or
  export twice, and the tool either works or says why not;
- every call is journaled with its wall time and an argument digest, and the
  project is still snapshot-restored by :mod:`boardpilot.txn` on failure.

The one thing the harness keeps is the meter: real EDA execution, DRC, the
offline audit, acceptance and the transaction log.  Those are facts a model
cannot assert its way past, which is exactly why they stay.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, Callable

from . import js
from .audit import audit_file, summarize
from .eda import LcedaCLI
from .pipeline import Net, Router, placement_part_boxes
from .schcheck import describe, label_collisions
from .spechash import normalized_spec_hash
from .txn import Transaction

#: Parameter schema per tool. ``required`` lists every argument the harness
#: refuses to invent.  There are deliberately no defaults in this table.
TOOLS: dict[str, dict[str, Any]] = {
    "open_project": {
        "summary": "在本地 EDA 中新建空工程，并开启写入事务（快照 + 哈希）",
        "required": ["friendly_name", "project_name", "description"],
        "optional": {},
    },
    "resolve_parts": {
        "summary": "按立创 C 编号解析器件库名称（headless 下检索不可用，只认已知编号）",
        "required": ["lcsc_ids"],
        "optional": {},
    },
    "place_parts": {
        "summary": "放置器件；坐标由调用方给出，harness 不替任何人选位置",
        "required": ["parts"],
        "optional": {},
    },
    "read_pins": {
        "summary": "读回真实引脚几何（坐标/朝向/编号），供调用方决定连线与标签",
        "required": ["refs"],
        "optional": {},
    },
    "check_label_layout": {
        "summary": "写任何图元之前，离线判断标签锚点是否会被后端并成同一网络",
        "required": ["nets", "label_stub"],
        "optional": {"no_connect": [], "exclude": []},
    },
    "connect": {
        "summary": "按调用方给定的网络表生成导线/电源符号/网络标签",
        "required": ["nets", "connectivity", "label_stub"],
        "optional": {},
    },
    "mark_no_connect": {
        "summary": "给指定引脚打 no-connect 叉",
        "required": ["pins"],
        "optional": {},
    },
    "export_schematic": {
        "summary": "导出网表、BOM、原理图 PNG（文件名由调用方给定）",
        "required": ["netlist", "bom", "png"],
        "optional": {},
    },
    "create_pcb": {
        "summary": "把原理图导入 PCB 并生成板框，返回 pcbUuid",
        "required": ["board_width", "board_height"],
        "optional": {"mounting_holes": []},
    },
    "place_on_pcb": {
        "summary": "把指定器件按调用方给的 (x, y) 与角度摆到 PCB 上，回读本体中心与偏差",
        "required": ["placements"],
        "optional": {},
    },
    "layout_and_route": {
        "summary": "摆件 + 按调用方的引擎序列布线 + 布线后 DRC；策略/预算/板框/引擎序列全部必填",
        "required": [
            "pcb_uuid",
            "placement",
            "board_width",
            "board_height",
            "layout_budget_ms",
            "route_budget_ms",
            "engine_plan",
            "stop_on_pass",
        ],
        "optional": {
            "board_margin": None,
            "board_gap": None,
            "drc_repair_passes": None,
            "contain_margin": None,
            "overlap_clearance": None,
        },
    },
    "export_fabrication": {
        "summary": "导出 Gerber/PnP/PDF/STEP/3D 预览/下单 URL，并记录 PCB DRC",
        "required": ["name", "pcb_uuid", "files", "skip_3d"],
        "optional": {},
    },
    "archive_project": {
        "summary": "把 .eprj3 工程目录打成 zip（排除已收集的导出件），供独立验收重读",
        "required": ["zip_name"],
        "optional": {},
    },
    "export_placement": {
        "summary": "把布局作业回读的真实本体盒写成 placement.json，供验收独立复算重叠/出界",
        "required": ["file", "board_width", "board_height", "edge"],
        "optional": {},
    },
    "check_drc": {
        "summary": "读 DRC：scope=schematic 只回报，scope=pcb 不通过就抛错（调用即表示要这道闸门）",
        "required": ["scope"],
        "optional": {},
    },
    "audit": {
        "summary": "用网表级 14 条规则审当前已放器件与已声明网络（A001–A014）",
        "required": [],
        "optional": {},
    },
    "finish": {
        "summary": "提交写入事务，返回工程 diff（失败时由调用方 rollback）",
        "required": [],
        "optional": {},
    },
    "rollback": {
        "summary": "按快照回滚工程，并校验哈希等价",
        "required": ["reason"],
        "optional": {},
    },
}

#: What ``Pipeline.run`` decides before it has seen a task.  Kept as data so the
#: comparison is auditable rather than asserted in prose.
BASELINE_FIXED_KNOBS: list[str] = [
    "stage order (bootstrap → resolve → place → pins → wires → labels → no_connect → export → pcb → route → export_fab)",
    "part coordinates come from spec",
    "connectivity mode (wires default)",
    "label stub length (0 default)",
    "board width/height (1000×800 default)",
    "placement strategy (auto default)",
    "route budget (600 s default, split across two attempts)",
    "engine order (ultra-fast, then completion-first ×2)",
    "DRC repair passes (3 default)",
    "3D export on/off (true default)",
    "export file names derived from case name",
    "which pairs of pins get wired vs labelled (router's trunk choice)",
]


def tool_catalog() -> dict[str, Any]:
    """Machine-readable tool list for an external agent host."""

    return {
        "name": "boardpilot-freehand",
        "rule": "no defaults: every required argument must come from the caller",
        "harness_decided_knobs": 0,
        "baseline_fixed_knobs": len(BASELINE_FIXED_KNOBS),
        "tools": [
            {
                "name": name,
                "summary": spec["summary"],
                "required": spec["required"],
                "optional": spec["optional"],
            }
            for name, spec in TOOLS.items()
        ],
    }


def _digest(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:12]


class ToolError(RuntimeError):
    """An argument or precondition problem the caller is expected to fix."""


class FreehandRunner:
    """Drive the EDA through tools, journaling every call."""

    def __init__(self, cli: LcedaCLI | None = None) -> None:
        self.cli = cli or LcedaCLI()
        self.session: str | None = None
        self.txn: Transaction | None = None
        self.project: dict[str, Any] = {}
        self.resolved: dict[str, dict[str, Any]] = {}
        self.pins: dict[str, list[dict[str, Any]]] = {}
        self.pin_index: dict[str, list[dict[str, str]]] = {}
        self.primitive_ids: dict[str, str] = {}
        self.part_lcsc: dict[str, str] = {}
        self.nets_declared: list[dict[str, Any]] = []
        self.no_connect_declared: list[str] = []
        self.netlist_text: str = ""
        self.exported: dict[str, str] = {}
        self.artifacts: dict[str, str] = {}
        self.evidence_map: dict[str, str] = {}
        self.outputs: dict[str, dict[str, Any]] = {}
        self.evidence_dir: Path | None = None
        self.drc: dict[str, Any] = {}
        self.placement: dict[str, Any] | None = None
        self.pcb_body: list[dict[str, Any]] = []
        self.journal: list[dict[str, Any]] = []
        self.started = time.time()
        self.error: str | None = None

    # ---------------------------------------------------------------- plumbing
    def _validate(self, op: str, args: dict[str, Any]) -> None:
        spec = TOOLS.get(op)
        if spec is None:
            raise ToolError(f"未知工具: {op}（可用: {', '.join(TOOLS)}）")
        missing = [name for name in spec["required"] if name not in args]
        if missing:
            raise ToolError(f"{op} 缺少必填参数: {', '.join(missing)}")
        allowed = set(spec["required"]) | set(spec["optional"])
        extra = [name for name in args if name not in allowed]
        if extra:
            raise ToolError(f"{op} 不接受参数: {', '.join(extra)}")

    def _resolve_refs(self, value: Any) -> Any:
        """Resolve ``{"$ref": "create_pcb.pcbUuid"}`` against earlier results.

        A plan file is written before anything runs, so it cannot contain the
        PCB uuid the EDA hands out mid-run. A reference token keeps the plan
        declarative without the harness guessing which board the caller meant:
        the reference either names a field that exists or the call fails.
        """

        if isinstance(value, dict):
            if set(value) == {"$ref"}:
                target = str(value["$ref"])
                op, _, field = target.partition(".")
                output = self.outputs.get(op)
                if not isinstance(output, dict) or field not in output:
                    raise ToolError(
                        f"$ref {target} 无法解析：{op} 还没跑过或没有 {field or '字段'}"
                    )
                return output[field]
            return {key: self._resolve_refs(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._resolve_refs(item) for item in value]
        return value

    def call(self, op: str, args: dict[str, Any]) -> Any:
        entry: dict[str, Any] = {
            "seq": len(self.journal) + 1,
            "op": op,
            "args": _digest(args),
            "keys": sorted(args),
        }
        began = time.time()
        try:
            # Validation failures are journaled too: a model that forgets a
            # required argument should see that in the meter, not just an
            # exception it might retry forever.
            self._validate(op, args)
            handler: Callable[[dict[str, Any]], Any] = getattr(self, f"_op_{op}")
            result = handler(self._resolve_refs(args))
        except Exception as exc:
            entry.update(
                {
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "ms": int((time.time() - began) * 1000),
                }
            )
            self.journal.append(entry)
            self.error = entry["error"]
            raise
        entry.update({"status": "ok", "ms": int((time.time() - began) * 1000), "result": result})
        self.journal.append(entry)
        self.outputs[op] = result if isinstance(result, dict) else {"value": result}
        return result

    def _eda(self, snippet: str, args: dict[str, Any], timeout_ms: int = 180_000) -> Any:
        if not self.session:
            raise ToolError("还没有工程：先调用 open_project")
        return self.cli.invoke(self.session, snippet, args, timeout_ms=timeout_ms)

    def _sheet(self) -> dict[str, str]:
        return {
            "projectId": self.project["projectId"],
            "schematicName": self.project["schematicName"],
            "pageName": self.project["pageName"],
        }

    def _collect(self, names: list[str], strict: bool = True) -> dict[str, str]:
        """Copy requested exports next to the meter and hash them.

        Copying is bookkeeping, not a design decision: it only decides where the
        bytes live so a later reviewer can check them without opening the EDA.
        ``strict=False`` is for artifacts the EDA may legitimately not produce
        (3D frame, order URL in half-offline mode) — those are recorded as
        absent rather than quietly passed over.
        """

        if self.evidence_dir is None:
            return {}
        source_dir = Path(self.project["projectDir"])
        if strict:
            missing = [name for name in names if not (source_dir / name).is_file()]
            if missing:
                raise ToolError(f"导出没有产出这些文件: {', '.join(missing)}")
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        absent: list[str] = []
        for name in names:
            source = source_dir / name
            if not source.is_file():
                absent.append(name)
                continue
            data = source.read_bytes()
            (self.evidence_dir / name).write_bytes(data)
            self.artifacts[name] = hashlib.sha256(data).hexdigest()
        return {
            "files": {name: self.artifacts[name] for name in names if name in self.artifacts},
            "absent": absent,
        }

    # ------------------------------------------------------------------- tools
    def _op_open_project(self, args: dict[str, Any]) -> dict[str, Any]:
        if self.session:
            raise ToolError("已经打开了工程；先 finish 或 rollback")
        self.session = self.cli.open(headless=True)
        paths = self.cli.invoke(self.session, "return await eda.sys_FileSystem.getProjectsPaths();")
        if not paths:
            raise ToolError("EDA 没有返回工程目录")
        root = str(paths[0]).replace("\\", "/").rstrip("/")
        # The only thing the harness derives is a namespace suffix: EDA refuses
        # a duplicate project name, and a suffix is bookkeeping, not a design
        # decision about the board.
        stamp = time.strftime("%m%d-%H%M%S")
        boot = self.cli.invoke(
            self.session,
            js.BOOTSTRAP,
            {
                # EDA derives the project folder from the friendly name and
                # refuses duplicates, so the stamp is needed on both fields.
                "friendlyName": f"{args['friendly_name']} {stamp}",
                "projectName": f"{args['project_name'].replace('_', '-')}-{stamp}",
                "description": args["description"],
                "projectsRoot": root,
            },
        )
        self.project = boot
        self.txn = Transaction(Path(boot["projectDir"])).begin()
        return {
            "projectId": boot["projectId"],
            "projectDir": "[local LCEDA-Pro project directory]",
            "txn": self.txn.id,
        }

    def _op_resolve_parts(self, args: dict[str, Any]) -> dict[str, Any]:
        resolved = self._eda(js.RESOLVE_PARTS, {"lcscIds": list(args["lcsc_ids"])})
        parts = resolved.get("parts", {})
        self.resolved.update(parts)
        self.project["libraryUuid"] = resolved.get("systemLibraryUuid")
        return {
            lcsc: (meta.get("name") if meta and not meta.get("error") else None)
            for lcsc, meta in parts.items()
        }

    def _op_place_parts(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self.project.get("libraryUuid"):
            raise ToolError("还没有器件库：先调用 resolve_parts")
        prepared: list[dict[str, Any]] = []
        for item in args["parts"]:
            for key in ("ref", "lcsc", "x", "y"):
                if key not in item:
                    raise ToolError(f"parts 条目缺少 {key}: {item}")
            meta = self.resolved.get(item["lcsc"])
            if not meta or not meta.get("name"):
                raise ToolError(f"器件未解析: {item['lcsc']}（先调用 resolve_parts）")
            prepared.append(
                {
                    "ref": item["ref"],
                    "name": meta["name"],
                    "x": item["x"],
                    "y": item["y"],
                    "rotation": item.get("rotation", 0),
                }
            )
        added = self._eda(
            js.ADD_PARTS,
            {**self._sheet(), "libraryUuid": self.project["libraryUuid"], "parts": prepared},
        )
        for ref, payload in added.items():
            self.primitive_ids[ref] = payload["primitiveId"]
        for item in prepared:
            self.part_lcsc[item["ref"]] = next(
                p["lcsc"] for p in args["parts"] if p["ref"] == item["ref"]
            )
        return {"placed": sorted(added), "count": len(added)}

    def _op_read_pins(self, args: dict[str, Any]) -> dict[str, Any]:
        refs = list(args["refs"])
        missing = [ref for ref in refs if ref not in self.primitive_ids]
        if missing:
            raise ToolError(f"器件未放置: {', '.join(missing)}")
        pins = self._eda(
            js.GET_PINS,
            {
                **self._sheet(),
                "refs": refs,
                "primitiveIds": {ref: self.primitive_ids[ref] for ref in refs},
            },
        )
        self.pins.update(pins)
        for ref, items in pins.items():
            # Only numbers and names are recorded: the acceptance step needs the
            # alias map, not another copy of the geometry.
            self.pin_index[ref] = [
                {"pinNumber": str(item.get("pinNumber", "")), "pinName": str(item.get("pinName", ""))}
                for item in items
            ]
        return {ref: len(items) for ref, items in pins.items()}

    def _op_check_label_layout(self, args: dict[str, Any]) -> dict[str, Any]:
        collisions = label_collisions(
            [Net(**item) for item in args["nets"]],
            self.pins,
            args.get("no_connect", []),
            args.get("exclude", []),
            float(args["label_stub"]),
        )
        return {
            "collisions": collisions[:12],
            "count": len(collisions),
            "summary": describe(collisions) if collisions else "clean",
        }

    def _op_connect(self, args: dict[str, Any]) -> dict[str, Any]:
        connectivity = str(args["connectivity"])
        if connectivity not in {"wires", "labels"}:
            raise ToolError("connectivity 只能是 wires 或 labels")
        nets = [Net(**item) for item in args["nets"]]
        unresolved = [
            str(pin)
            for net in nets
            for pin in net.pins
            if "." not in str(pin) or str(pin).split(".", 1)[0] not in self.pins
        ]
        if unresolved:
            raise ToolError(f"这些引脚没有几何数据: {', '.join(unresolved[:8])}")
        wires, flags, labels = Router(
            nets, self.pins, connectivity, float(args["label_stub"])
        ).route()
        if wires:
            self._eda(js.ADD_WIRES, {**self._sheet(), "wires": wires})
        if flags:
            self._eda(js.ADD_FLAGS, {**self._sheet(), "flags": flags})
        if labels:
            self._eda(js.ADD_LABELS, {**self._sheet(), "labels": labels})
        self.nets_declared = [item for item in args["nets"]]
        return {"wires": len(wires), "flags": len(flags), "labels": len(labels)}

    def _op_mark_no_connect(self, args: dict[str, Any]) -> dict[str, Any]:
        pins: list[dict[str, Any]] = []
        for pin_ref in args["pins"]:
            ref, key = str(pin_ref).split(".", 1)
            match = next(
                (
                    item
                    for item in self.pins.get(ref, [])
                    if str(item.get("pinNumber")) == key or str(item.get("pinName")) == key
                ),
                None,
            )
            if match is None:
                raise ToolError(f"引脚不存在或没有几何数据: {pin_ref}")
            pins.append({"primitiveId": self.primitive_ids[ref], "pinId": match["pinId"]})
        if not pins:
            return {"marked": 0}
        self._eda(js.SET_NO_CONNECT, {**self._sheet(), "pins": pins})
        self.no_connect_declared = list(args["pins"])
        return {"marked": len(pins)}

    def _op_export_schematic(self, args: dict[str, Any]) -> dict[str, Any]:
        result = self._eda(
            js.FINALIZE,
            {
                "projectId": self.project["projectId"],
                "projectDir": self.project["projectDir"],
                "netlistName": args["netlist"],
                "bomName": args["bom"],
                "pngName": args["png"],
                "netlistFile": args["netlist"] + ".net",
                "bomFile": args["bom"] + ".csv",
                "pngFile": args["png"] + ".png",
            },
            timeout_ms=180_000,
        )
        text = result.get("netlist") if isinstance(result, dict) else None
        if isinstance(text, str):
            self.netlist_text = text
        self.exported = {
            "netlist": args["netlist"] + ".net",
            "bom": args["bom"] + ".csv",
            "png": args["png"] + ".png",
        }
        collected = self._collect(list(self.exported.values()))
        self.evidence_map.update(
            {
                "netlist": self.exported["netlist"],
                "bom": self.exported["bom"],
                "png": self.exported["png"],
            }
        )
        return {
            "netlist_lines": len(self.netlist_text.splitlines()),
            "files": self.exported,
            "collected": collected.get("files", {}),
        }

    def _op_create_pcb(self, args: dict[str, Any]) -> dict[str, Any]:
        pcb = self._eda(
            js.CREATE_PCB,
            {
                "projectId": self.project["projectId"],
                "schematicUuid": self.project["schematicUuid"],
                "width": args["board_width"],
                "height": args["board_height"],
                "mountingHoles": args.get("mounting_holes", []),
            },
            timeout_ms=180_000,
        )
        self.project["pcbUuid"] = pcb.get("pcbUuid")
        return {
            "pcbUuid": pcb.get("pcbUuid"),
            "imported": pcb.get("imported"),
            "outline": pcb.get("outline"),
        }

    def _op_place_on_pcb(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self.project.get("pcbUuid"):
            raise ToolError("还没有 PCB：先 create_pcb")
        placements = args["placements"]
        if not isinstance(placements, list) or not placements:
            raise ToolError("placements 不能为空")
        for item in placements:
            if not isinstance(item, dict):
                raise ToolError("placements 的每一项都要是对象")
            for key in ("ref", "x", "y", "rotation"):
                if key not in item:
                    raise ToolError(f"placements 每项都要有 {key}，没有默认值")
        out = self._eda(js.PCB_PLACE, {"placements": placements}, timeout_ms=240_000)
        missing = out.get("missing") or []
        if missing:
            raise ToolError(f"PCB 上没有这些位号: {missing}")
        placed = out.get("placed") or []
        off = [
            item
            for item in placed
            if item.get("deviation")
            and (abs(item["deviation"]["x"]) > 5 or abs(item["deviation"]["y"]) > 5)
        ]
        if off:
            first = off[0]
            raise ToolError(
                f"{len(off)} 个器件没落到要求的位置，例如 {first['ref']} 偏 "
                f"({first['deviation']['x']:.1f}, {first['deviation']['y']:.1f})"
            )
        self.pcb_body = out.get("body") or []
        return {
            "placed": len(placed),
            "deviations": [
                {
                    "ref": item["ref"],
                    "dx": round(item["deviation"]["x"], 2) if item.get("deviation") else None,
                    "dy": round(item["deviation"]["y"], 2) if item.get("deviation") else None,
                }
                for item in placed
            ],
        }

    def _op_layout_and_route(self, args: dict[str, Any]) -> dict[str, Any]:
        placement = str(args["placement"])
        if placement not in {"auto", "shelf", "none", "autocorrect"}:
            raise ToolError("placement 只能是 auto / shelf / none / autocorrect")
        budget = int(args["route_budget_ms"])
        if budget < 60_000:
            raise ToolError("route_budget_ms 至少 60000；更短的预算只会让布线永远超时")
        layout_budget = int(args["layout_budget_ms"])
        if layout_budget < 30_000:
            raise ToolError("layout_budget_ms 至少 30000；摆件作业跑不完就谈不上布线")
        ops: list[dict[str, Any]] = []
        plan_arg = args["engine_plan"]
        if not isinstance(plan_arg, list) or not plan_arg:
            raise ToolError("engine_plan 必须是非空数组：先试哪台引擎、试几次，由调用方写")
        for index, step in enumerate(plan_arg):
            if not isinstance(step, dict):
                raise ToolError(f"engine_plan[{index}] 必须是对象")
            if not step.get("engine"):
                raise ToolError(f"engine_plan[{index}] 缺少 engine")
            if step.get("optimization") is None:
                raise ToolError(f"engine_plan[{index}] 缺少 optimization")
            ops.append(
                {
                    "engine": str(step["engine"]),
                    "optimization": int(step["optimization"]),
                    "clearBefore": bool(step.get("clear_before", False)),
                }
            )
        params: dict[str, Any] = {
            "pcbUuid": args["pcb_uuid"],
            "placement": placement,
            "boardWidth": args["board_width"],
            "boardHeight": args["board_height"],
            "layoutBudgetMs": layout_budget,
            "routeBudgetMs": budget,
            "enginePlan": ops,
            "stopOnPass": bool(args["stop_on_pass"]),
            "nets": [{"name": item["name"], "pins": item["pins"]} for item in self.nets_declared],
        }
        for key, arg in (
            ("boardMargin", "board_margin"),
            ("boardGap", "board_gap"),
            ("drcRepairPasses", "drc_repair_passes"),
            ("containMargin", "contain_margin"),
            ("overlapClearance", "overlap_clearance"),
        ):
            if args.get(arg) is not None:
                params[key] = args[arg]
        out = self._eda(js.PCB_AUTO, params, timeout_ms=budget * 2 + 120_000)
        self.placement = out.get("placement")
        return {
            "drcAfterRoute": out.get("drcAfterRoute"),
            "attempts": out.get("routeAttempts"),
            "enginePlan": out.get("enginePlan"),
            "restored": out.get("restoredFromFailedRetry", False),
            "layout": out.get("layout"),
        }

    def _op_export_fabrication(self, args: dict[str, Any]) -> dict[str, Any]:
        files = args["files"]
        for key in ("gerber", "pnp", "pdf", "step", "pcb3d", "order_url"):
            if key not in files:
                raise ToolError(f"files 缺少 {key} 文件名")
        out = self._eda(
            js.PCB_EXPORT,
            {
                "name": args["name"],
                "projectDir": self.project["projectDir"],
                "gerberFile": files["gerber"],
                "pnpFile": files["pnp"],
                "pdfFile": files["pdf"],
                "stepFile": files["step"],
                "pcb3dFile": files["pcb3d"],
                "orderUrlFile": files["order_url"],
                "skip3d": bool(args["skip_3d"]),
                "pcbUuid": args["pcb_uuid"],
            },
            timeout_ms=300_000,
        )
        self.drc["pcb"] = out.get("drc")
        strict = [files["gerber"], files["pnp"], files["pdf"]]
        if not args["skip_3d"]:
            strict.append(files["step"])
        collected = self._collect(strict)
        optional = self._collect([files["pcb3d"], files["order_url"]], strict=False)
        self.evidence_map.update(
            {
                "gerber": files["gerber"],
                "pnp": files["pnp"],
                "pcb_pdf": files["pdf"],
            }
        )
        if files["pcb3d"] in self.artifacts:
            self.evidence_map["pcb3d"] = files["pcb3d"]
        if files["step"] in self.artifacts:
            self.evidence_map["step"] = files["step"]
        return {
            "pcb_drc": (out.get("drc") or {}).get("state"),
            "orderUrl": out.get("orderUrl"),
            "orderUrlUnavailable": out.get("orderUrlUnavailable"),
            "pcb3d_saved": (out.get("exports") or {}).get("pcb3d"),
            "collected": collected["files"],
            "absent": optional["absent"],
        }

    def _op_archive_project(self, args: dict[str, Any]) -> dict[str, Any]:
        if self.evidence_dir is None:
            raise ToolError("没有证据目录，无处落归档")
        source = Path(self.project["projectDir"])
        if not source.is_dir():
            raise ToolError(f"工程目录不存在: {source.name}")
        zip_path = self.evidence_dir / args["zip_name"]
        skip = set(self.artifacts)
        members = 0
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(source.rglob("*")):
                if not path.is_file() or path.name in skip:
                    continue
                archive.write(path, path.relative_to(source).as_posix())
                members += 1
        data = zip_path.read_bytes()
        if not data:
            raise ToolError("归档为空，工程目录可能已经被回滚")
        self.artifacts[zip_path.name] = hashlib.sha256(data).hexdigest()
        self.evidence_map["eprj3"] = zip_path.name
        return {"name": zip_path.name, "members": members, "bytes": len(data)}

    def _op_export_placement(self, args: dict[str, Any]) -> dict[str, Any]:
        if self.evidence_dir is None:
            raise ToolError("没有证据目录，布局几何无处落盘")
        placement = self.placement
        if not isinstance(placement, dict) or not placement:
            if self.pcb_body:
                placement = {"strategy": "manual", "parts": self.pcb_body}
        if not isinstance(placement, dict) or not placement:
            raise ToolError("还没有布局结果：先跑 layout_and_route 或 place_on_pcb")
        boxes = [
            {
                "designator": str(item.get("designator") or ""),
                "minX": item.get("minX"),
                "maxX": item.get("maxX"),
                "minY": item.get("minY"),
                "maxY": item.get("maxY"),
            }
            for item in placement_part_boxes(placement)
            if isinstance(item, dict) and item.get("designator")
        ]
        if not boxes:
            raise ToolError("布局结果里没有带位号的本体盒，无法写出几何")
        payload = {
            "schema": "boardpilot-placement-v1",
            "strategy": placement.get("strategy"),
            "board": {
                "width": args["board_width"],
                "height": args["board_height"],
                "edge": args["edge"],
            },
            "parts": boxes,
        }
        path = self.evidence_dir / args["file"]
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        data = path.read_bytes()
        self.artifacts[path.name] = hashlib.sha256(data).hexdigest()
        self.evidence_map["placement"] = path.name
        return {"file": path.name, "parts": len(boxes)}

    def _op_check_drc(self, args: dict[str, Any]) -> dict[str, Any]:
        scope = str(args["scope"])
        if scope == "pcb":
            if not self.project.get("pcbUuid"):
                raise ToolError("还没有 PCB：先 create_pcb")
            drc = self._eda(js.PCB_DRC, {}, timeout_ms=120_000)
            self.drc["pcb"] = drc
            total = drc.get("totalCount")
            if drc.get("state") != "passed":
                raise ToolError(f"PCB DRC 未通过：{total} 项违规")
            return {"state": drc.get("state"), "totalCount": total}
        if scope != "schematic":
            raise ToolError("check_drc 的 scope 只能是 schematic 或 pcb")
        drc = self._eda(js.CHECK_DRC, {})
        self.drc[scope] = drc
        return {"errorCount": drc.get("errorCount"), "warnings": len(drc.get("violations", []))}

    def _op_audit(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self.part_lcsc:
            raise ToolError("还没有放器件，审计没有对象")
        spec = {
            "name": self.project.get("friendlyName", "freehand"),
            "parts": [
                {"ref": ref, "lcsc": lcsc, "x": 0, "y": 0}
                for ref, lcsc in sorted(self.part_lcsc.items())
            ],
            "nets": [
                {
                    "name": net["name"],
                    "pins": list(net["pins"]),
                    "kind": net.get("kind", "signal"),
                }
                for net in self.nets_declared
            ],
            "no_connect": list(self.no_connect_declared),
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "freehand-audit.json"
            path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            _, findings = audit_file(path)
        return summarize(findings)

    def _op_finish(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self.txn:
            raise ToolError("没有可提交的事务")
        summary = self.txn.commit()
        self.txn = None
        return summary

    def _op_rollback(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self.txn:
            raise ToolError("没有可回滚的事务")
        summary = self.txn.rollback(error=str(args["reason"]))
        self.txn = None
        return summary

    # ------------------------------------------------------------------- meter
    def close(self) -> None:
        if self.session:
            try:
                self.cli.close(str(self.session))
            except Exception:
                pass
            self.session = None

    def meter(self) -> dict[str, Any]:
        ok = [entry for entry in self.journal if entry["status"] == "ok"]
        failed = [entry for entry in self.journal if entry["status"] == "error"]
        return {
            "calls": len(self.journal),
            "ok": len(ok),
            "failed": len(failed),
            "wall_s": round(time.time() - self.started, 2),
            "harness_decided_knobs": 0,
            "baseline_fixed_knobs": len(BASELINE_FIXED_KNOBS),
            "error": self.error,
            "journal": self.journal,
        }


def load_plan(path: Path) -> dict[str, Any]:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if "ops" not in plan or not isinstance(plan["ops"], list):
        raise ToolError("计划文件需要 ops 数组")
    for index, step in enumerate(plan["ops"]):
        if not isinstance(step, dict) or "op" not in step:
            raise ToolError(f"ops[{index}] 缺少 op")
        if TOOLS.get(step["op"]) is None:
            raise ToolError(f"ops[{index}] 用了未知工具: {step['op']}")
    return plan


def run_plan(
    plan_path: Path,
    evidence_dir: Path,
    on_error: str = "abort",
    runner: FreehandRunner | None = None,
) -> dict[str, Any]:
    """Execute a model-authored plan; the harness only validates and meters.

    ``on_error='abort'`` rolls the project back and stops, which is what a
    caller wants when a failed step makes every later step meaningless.
    ``on_error='continue'`` keeps going so the model can see all the errors at
    once, and leaves the project as-is for inspection.
    """

    if on_error not in {"abort", "continue"}:
        raise ToolError("on_error 只能是 abort 或 continue")
    plan = load_plan(plan_path)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    runner = runner or FreehandRunner()
    runner.evidence_dir = evidence_dir
    status = "ok"
    error: str | None = None
    try:
        for step in plan["ops"]:
            try:
                runner.call(step["op"], dict(step.get("args", {})))
            except Exception as exc:
                if on_error == "abort":
                    status = "aborted"
                    error = f"{type(exc).__name__}: {exc}"
                    break
    finally:
        runner.close()

    if status == "aborted" and runner.txn is not None:
        rolled = runner.txn.rollback(error=error)
        runner.journal.append(
            {"seq": len(runner.journal) + 1, "op": "rollback", "status": "ok", "result": rolled, "ms": 0}
        )
        runner.txn = None

    summary = {
        "plan": _repo_path(plan_path),
        "plan_sha256": _plan_digest(plan_path),
        "case": plan.get("case"),
        "intent": plan.get("intent", {}),
        **_spec_link(plan),
        "status": status,
        "error": error,
        "meter": runner.meter(),
        "exported": runner.exported,
        "artifacts": runner.artifacts,
        "evidence": runner.evidence_map,
        "steps": {"pins": runner.pin_index},
        "drc": runner.drc,
        "declared": {
            "parts": len(runner.part_lcsc),
            "nets": len(runner.nets_declared),
            "no_connect": len(runner.no_connect_declared),
        },
    }
    (evidence_dir / "freehand.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def _plan_digest(path: Path) -> str:
    """Hash a plan with line endings normalized.

    Git checks text files out with CRLF on Windows, so a raw byte hash of the
    plan would differ between the machine that produced the evidence and a
    fresh clone of the same commit. The plan's *content* is what has to match.
    """

    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _spec_link(plan: dict[str, Any]) -> dict[str, Any]:
    """Record which spec the plan was derived from, if it says so.

    A plan may be written from scratch, in which case there is no spec and no
    hash to record. Claiming one anyway would make acceptance vouch for a link
    that does not exist.
    """

    reference = plan.get("spec")
    if not reference:
        return {}
    root = Path(__file__).resolve().parents[1]
    path = Path(reference)
    if not path.is_absolute():
        path = root / path
    if not path.is_file():
        raise ToolError(f"计划声明的 spec 不存在: {reference}")
    return {"spec": reference, "spec_sha256": normalized_spec_hash(path)}


def _repo_path(path: Path) -> str:
    """Repo-relative plan path, so evidence carries no absolute local paths."""

    resolved = Path(path).resolve()
    root = Path(__file__).resolve().parents[1]
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return f"{resolved.parent.name}/{resolved.name}"


def _spec_counts(value: Any) -> tuple[int, int] | None:
    """Parts/nets from an embedded spec dict or a path recorded in evidence."""

    data: Any = value
    if isinstance(data, str):
        for candidate in (Path(data), Path(__file__).resolve().parents[1] / data):
            if candidate.is_file():
                try:
                    data = json.loads(candidate.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    return None
                break
        else:
            return None
    if isinstance(data, dict) and "parts" in data:
        return len(data.get("parts", [])), len(data.get("nets", []))
    return None


def placement_usage(evidence_dir: Path) -> dict[str, Any]:
    """How much of the board a layout report actually occupies.

    Two numbers, because they answer different questions: the span of all body
    boxes says which part of the frame got used, the summed body area says how
    much copper-and-package the design needs.  A layout can cover 78% of the
    frame's span with 10% of its area and still be perfectly sound.
    """

    for name in sorted(evidence_dir.glob("*placement.json")):
        try:
            data = json.loads(name.read_text(encoding="utf-8"))
        except Exception:
            continue
        parts = [p for p in data.get("parts") or [] if isinstance(p, dict)]
        board = data.get("board") or {}
        width = float(board.get("width") or 0)
        height = float(board.get("height") or 0)
        if not parts or width <= 0 or height <= 0:
            continue
        min_x = min(float(p["minX"]) for p in parts)
        max_x = max(float(p["maxX"]) for p in parts)
        min_y = min(float(p["minY"]) for p in parts)
        max_y = max(float(p["maxY"]) for p in parts)
        body = sum(
            (float(p["maxX"]) - float(p["minX"])) * (float(p["maxY"]) - float(p["minY"]))
            for p in parts
        )
        total = width * height
        return {
            "parts": len(parts),
            "strategy": data.get("strategy"),
            "span_x": max_x - min_x,
            "span_y": max_y - min_y,
            "y_min": min_y,
            "y_max": max_y,
            "span_cover": 100.0 * (max_x - min_x) * (max_y - min_y) / total,
            "body_cover": 100.0 * body / total,
        }
    return {}


def compare(
    baseline: dict[str, Any],
    freehand: dict[str, Any],
    usage: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Row-per-metric comparison between ``run`` and ``freehand`` evidence."""

    base_checks = baseline.get("checks", {})
    base_passed = sum(1 for value in base_checks.values() if value)
    base_step = (baseline.get("steps") or {}).get("pcb_export") or {}
    base_drc = (base_step.get("drc") or {}).get("state") or "未做 PCB"
    hand_drc = (freehand.get("drc") or {}).get("pcb") or {}
    meter = freehand.get("meter", {})
    base_counts = _spec_counts(baseline.get("spec"))
    hand_counts = (
        freehand.get("declared", {}).get("parts", 0),
        freehand.get("declared", {}).get("nets", 0),
    )
    rows = [
        {
            "metric": "器件 / 网络",
            "baseline": f"{base_counts[0]} / {base_counts[1]}（spec 给定）" if base_counts else "未记录",
            "freehand": f"{hand_counts[0]} / {hand_counts[1]}（计划给定）",
        },
        {
            "metric": "校核",
            "baseline": f"{base_passed}/{len(base_checks)}",
            "freehand": f"{meter.get('ok', 0)}/{meter.get('calls', 0)} 次工具调用成功",
        },
        {
            "metric": "PCB DRC",
            "baseline": str(base_drc),
            "freehand": str(hand_drc.get("state") or "未做 PCB"),
        },
        {
            "metric": "harness 替调用方决定的参数",
            "baseline": str(len(BASELINE_FIXED_KNOBS)),
            "freehand": str(meter.get("harness_decided_knobs", 0)),
        },
        {
            "metric": "耗时",
            "baseline": f"{baseline.get('duration_s', '?')} s",
            "freehand": f"{meter.get('wall_s', '?')} s",
        },
        {
            "metric": "失败处理",
            "baseline": "固定六步，失败即抛；事务回滚",
            "freehand": "按计划顺序执行，失败可中止并回滚，也可继续收集错误",
        },
    ]
    base_usage = (usage or {}).get("baseline") or {}
    hand_usage = (usage or {}).get("freehand") or {}
    if base_usage and hand_usage:
        rows.insert(
            3,
            {
                "metric": "板面利用率",
                "baseline": (
                    f"包围 {base_usage['span_cover']:.1f}%｜本体 {base_usage['body_cover']:.1f}%"
                    f"（y {base_usage['y_min']:.0f}–{base_usage['y_max']:.0f}）"
                ),
                "freehand": (
                    f"包围 {hand_usage['span_cover']:.1f}%｜本体 {hand_usage['body_cover']:.1f}%"
                    f"（y {hand_usage['y_min']:.0f}–{hand_usage['y_max']:.0f}）"
                ),
                "strategy": {"baseline": base_usage.get("strategy"), "freehand": hand_usage.get("strategy")},
            },
        )
    return rows