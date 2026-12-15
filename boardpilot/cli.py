"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

from .audit import ERROR, audit_file, summarize
from .acceptance import accept_evidence
from .constraints import Lock, create_lock, eco_report
from .manifest import write_manifest
from .mechanical import mechanical_report
from .diagnostics import build_planner_feedback
from .eda import EdaError, LcedaCLI
from .freehand import (
    compare as compare_freehand,
    placement_usage,
    run_plan,
    tool_catalog,
)
from .matrix import run_matrix
from .pipeline import DesignSpec, Pipeline
from .repair import build_repair_plan
from .repeat import repeat_case
from .review import resolve_artifact, score_evidence
from .revision import build_revision_plan
from .speccheck import check_spec_data, has_error

ROOT = Path(__file__).resolve().parents[1]


def _run(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    evidence = Path(args.evidence).resolve() if args.evidence else (
        Path.cwd() / "evidence" / spec_path.parent.name
    )
    try:
        result = Pipeline().run(spec_path, evidence)
    except EdaError as exc:
        print(f"[BoardPilot] 失败: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[BoardPilot] 失败: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    checks = result.get("checks", {})
    passed = sum(1 for value in checks.values() if value)
    print(f"[BoardPilot] 案例: {result['case']}")
    print(f"[BoardPilot] 工程: {result['steps']['bootstrap']['projectDir']}")
    print(f"[BoardPilot] 校核: {passed}/{len(checks)} 通过")
    print(f"[BoardPilot] 证据: {evidence / 'result.json'}")
    failed = [name for name, value in checks.items() if not value]
    advice = (
        ((result.get("steps", {}).get("pcb_auto") or {}).get("placement") or {})
        .get("board_advice")
    )
    if advice:
        if (
            int(advice["min_width"]) <= int(advice["current_width"])
            and int(advice["min_height"]) <= int(advice["current_height"])
        ):
            print("[BoardPilot] 板框建议: 当前几何无法给出放大方向（no_growth）")
        else:
            print(
                f"[BoardPilot] 板框建议: {advice['current_width']}×{advice['current_height']}"
                f" 不足，建议 {advice['min_width']}×{advice['min_height']}"
                f"（原因: {advice['reason']}）"
            )
        floor = advice.get("packing_floor")
        if isinstance(floor, dict) and "min_width" in floor:
            print(
                f"[BoardPilot] 板框物理下界: {floor['min_width']}×{floor['min_height']}"
                f"（{floor.get('parts', '?')} 个器件包围盒面积 {floor.get('bbox_area', '?')}）"
            )
    if failed:
        print(f"[BoardPilot] 未通过: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(json.dumps(result.get("evidence", {}), ensure_ascii=False, indent=2))
    return 0


def _repeat(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    out = Path(args.out).resolve() if args.out else (
        Path.cwd() / "evidence" / "repeat" / spec_path.stem
    )
    report = repeat_case(
        spec_path,
        out,
        lambda path, evidence: Pipeline().run(path, evidence),
        times=args.times,
        slim=getattr(args, "slim", False),
    )
    print(
        f"[BoardPilot] 重复运行: {report['passed_runs']}/{report['times']} 通过"
        f"（通过率 {report['pass_rate']:.0%}，稳定={report['stable']}）"
    )
    print(f"[BoardPilot] 报告: {out / 'repeat.json'}")
    for run in report["runs"]:
        print(
            f"  run-{run['run']}: ok={run['ok']} checks={run['passed']}/{run['total']}"
            f" drc={run['drc_export_total']}"
        )
    return 0 if report["stable"] else 1


def _doctor() -> int:
    try:
        cli = LcedaCLI()
    except EdaError as exc:
        print(f"[BoardPilot] {exc}", file=sys.stderr)
        return 1
    print(f"[BoardPilot] CLI: {cli.executable}")
    print(f"[BoardPilot] 版本: {cli.version()}")
    print(json.dumps(cli.doctor(), ensure_ascii=False, indent=2))
    return 0


def _lock(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    spec = DesignSpec.load(spec_path)
    lock = create_lock(
        spec,
        mutable_parts=args.mutable_part or [],
        mutable_nets=args.mutable_net or [],
    )
    out = Path(args.out).resolve() if args.out else spec_path.parent / "constraints.lock.json"
    out.write_text(json.dumps(lock.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[BoardPilot] 约束锁: {out}")
    print(f"[BoardPilot] 锁定器件: {len(lock.parts)}，锁定网络: {len(lock.nets)}")
    return 0


def _eco(args: argparse.Namespace) -> int:
    report = eco_report(Path(args.base).resolve(), Path(args.new).resolve(), Path(args.lock).resolve())
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        diff = report["diff"]
        print(f"[BoardPilot] ECO: {report['base']} -> {report['new']}")
        print(f"  器件: +{diff['parts']['added']} -{diff['parts']['removed']} ~{diff['parts']['changed']}")
        print(f"  网络: +{diff['nets']['added']} -{diff['nets']['removed']} ~{diff['nets']['changed']}")
        print(f"  影响器件: {diff['impacted_parts']}")
        print(f"  需要复验: {', '.join(diff['recheck'])}")
        if report["violations"]:
            print("[BoardPilot] 约束冲突:")
            for item in report["violations"]:
                print(f"  - {item}")
        else:
            print("[BoardPilot] 约束全部保留")
    return 0 if report["ok"] else 1


def _verify(args: argparse.Namespace) -> int:
    evidence = Path(args.evidence).resolve()
    result_path = evidence / "result.json"
    if not result_path.exists():
        print(f"[BoardPilot] 缺少 {result_path}", file=sys.stderr)
        return 1
    result = json.loads(result_path.read_text(encoding="utf-8"))
    checks = result.get("checks", {})
    failed = [name for name, value in checks.items() if not value]
    missing = [
        name
        for name, path in result.get("evidence", {}).items()
        if path and resolve_artifact(result_path, path) is None
    ]
    print(f"[BoardPilot] 案例: {result.get('case')}")
    print(f"[BoardPilot] 校核: {len(checks) - len(failed)}/{len(checks)}")
    print(f"[BoardPilot] 产物缺失: {missing or '无'}")
    if failed:
        print(f"[BoardPilot] 未通过: {', '.join(failed)}", file=sys.stderr)
    if missing:
        return 1
    return 0 if not failed else 1


def _matrix(args: argparse.Namespace) -> int:
    report = run_matrix(
        Path(args.models).resolve(),
        [Path(item).resolve() for item in args.cases],
        Path(args.out).resolve(),
        dry_run=args.dry_run,
    )
    for model, cases in report["models"].items():
        summary = ", ".join(f"{name}={info.get('status')}" for name, info in cases.items())
        print(f"[BoardPilot] {model}: {summary}")
    print(f"[BoardPilot] 矩阵报告: {Path(args.out).resolve() / 'matrix.json'}")
    return 0


def _review(args: argparse.Namespace) -> int:
    matrix_dir = Path(args.matrix).resolve() if args.matrix else None
    report = score_evidence(
        Path(args.evidence).resolve(),
        matrix_dir=matrix_dir,
        require_model=args.require_model,
    )
    summary = report["summary"]
    if args.out:
        out_path = Path(args.out).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[BoardPilot] 验收记分卡: {summary['readiness']}，得分 {summary['score']}")
        print(f"  通过: {summary['pass']}，警告: {summary['warn']}，失败: {summary['fail']}")
        for failed in summary["failed"]:
            print(f"  - {failed}", file=sys.stderr)
    return 0 if summary["readiness"] == "pass" else 1


def _revise(args: argparse.Namespace) -> int:
    out = Path(args.out).resolve() if args.out else ROOT / "evidence" / "eco"
    manifest = build_revision_plan(
        Path(args.base).resolve(),
        Path(args.new).resolve(),
        Path(args.lock).resolve(),
        request=args.request,
        out=out,
    )
    revision = manifest["revision"]
    if args.json:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    else:
        print(f"[BoardPilot] 改版计划: {revision['status']}")
        if manifest.get("request"):
            print(f"  需求: {manifest['request']}")
        print(f"  影响器件: {revision['impacted_parts']}")
        print(f"  影响网络: {revision['impacted_nets']}")
        print(f"  需要复验: {', '.join(revision['recheck'])}")
        if revision["violations"]:
            print("[BoardPilot] 约束冲突:")
            for item in revision["violations"]:
                print(f"  - {item}", file=sys.stderr)
        if manifest.get("plan"):
            print(f"  计划证据: {manifest['plan']}")
    return 0 if revision["status"] == "approved" else 1


def _speccheck(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    issues = check_spec_data(data)
    errors = [item for item in issues if item["severity"] == "error"]
    warnings = [item for item in issues if item["severity"] == "warning"]
    print(f"[BoardPilot] spec 预检: {len(errors)} 错误，{len(warnings)} 警告")
    for item in issues:
        prefix = "错误" if item["severity"] == "error" else "警告"
        print(f"  [{prefix}] {item['code']}: {item['message']}")
    return 1 if has_error(issues) else 0


def _audit(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    spec, findings = audit_file(spec_path)
    summary = summarize(findings)
    if args.json:
        print(json.dumps(
            {"case": spec.get("name", spec_path.parent.name),
             "summary": summary,
             "findings": [f.as_dict() for f in findings]},
            ensure_ascii=False, indent=2,
        ))
        return 0 if summary["passed"] else 1
    print(f"[BoardPilot] 设计审计: {spec.get('name', spec_path.parent.name)}"
          f" — {summary['errors']} 错误，{summary['warnings']} 警告")
    for item in findings:
        prefix = "错误" if item.severity == ERROR else "警告"
        print(f"  [{prefix}] {item.rule} {item.subject}: {item.message}")
    if not findings:
        print("  [通过] 没有发现结构性或电学上的明显错误")
    return 0 if summary["passed"] else 1


def _freehand(args: argparse.Namespace) -> int:
    if not args.freehand_command:
        print("用法: boardpilot freehand {tools,run,compare}")
        return 2
    if args.freehand_command == "tools":
        print(json.dumps(tool_catalog(), ensure_ascii=False, indent=2))
        return 0
    if args.freehand_command == "run":
        plan_path = Path(args.plan).resolve()
        plan_case = plan_path.parent.name
        try:
            declared = json.loads(plan_path.read_text(encoding="utf-8")).get("case")
            plan_case = declared or plan_case
        except (OSError, json.JSONDecodeError):
            declared = None
        evidence = Path(args.evidence) if args.evidence else ROOT / "evidence" / plan_case / "freehand"
        summary = run_plan(plan_path, evidence, on_error=args.on_error)
        meter = summary["meter"]
        print(
            f"[BoardPilot] freehand: {summary.get('case') or case}"
            f" — {summary['status']}，{meter['ok']}/{meter['calls']} 次调用成功，"
            f"{meter['wall_s']} s"
        )
        if summary["error"]:
            print(f"  失败: {summary['error']}")
        for entry in meter["journal"]:
            mark = "ok  " if entry["status"] == "ok" else "fail"
            print(f"  [{mark}] {entry['seq']:>2} {entry['op']} ({entry['ms']} ms)")
        print(f"  证据: {evidence}")
        return 0 if summary["status"] == "ok" else 1
    baseline_path = Path(args.baseline)
    hand_path = Path(args.freehand)
    if baseline_path.is_dir():
        baseline_path = baseline_path / "result.json"
    if hand_path.is_dir():
        hand_path = hand_path / "freehand.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    hand = json.loads(hand_path.read_text(encoding="utf-8"))
    usage = {
        "baseline": placement_usage(baseline_path.parent),
        "freehand": placement_usage(hand_path.parent),
    }
    rows = compare_freehand(baseline, hand, usage)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    width = max(sum(_visual_len(ch) for ch in row["metric"]) for row in rows)
    print(f"{_pad('指标', width)}  {'基线 run'.ljust(30)}freehand")
    for row in rows:
        base_width = sum(_visual_len(ch) for ch in row["baseline"])
        print(
            f"{_pad(row['metric'], width)}  {row['baseline']}{' ' * max(2, 32 - base_width)}"
            f"{row['freehand']}"
        )
    return 0


def _visual_len(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1


def _pad(text: str, width: int) -> str:
    used = sum(_visual_len(ch) for ch in text)
    return text + " " * max(0, width - used)


def _fit(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    report = mechanical_report(data)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if not report["configured"]:
            print("[BoardPilot] mechanical 未配置：跳过外壳/安装孔预检")
            return 0
        board = report["board_mm"]
        enclosure = report["enclosure_mm"] or {}
        if not board:
            print("[BoardPilot] 机械预检失败: 缺少有效板框尺寸", file=sys.stderr)
            return 1
        print(f"[BoardPilot] 机械适配: {'pass' if report['fit'] else 'fail'}")
        print(
            f"  板框: {board['width_mm']}×{board['height_mm']} mm；"
            f"外壳: {enclosure.get('width_mm', '?')}×{enclosure.get('height_mm', '?')} mm；"
            f"边距: {report['edge_clearance_mm']} mm"
        )
        for item in report["issues"]:
            print(f"  [{item['severity']}] {item['code']}: {item['message']}")
    return 0 if report["fit"] else 1


def _repair(args: argparse.Namespace) -> int:
    manifest = build_repair_plan(
        Path(args.evidence).resolve(),
        Path(args.base).resolve(),
        Path(args.new).resolve(),
        Path(args.lock).resolve(),
        request=args.request,
        out=Path(args.out).resolve() if args.out else None,
        second_round=Path(args.second_round).resolve() if args.second_round else None,
    )
    revision = manifest["revision"]
    if args.json:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    else:
        print(f"[BoardPilot] 修复复验计划: {revision['status']}")
        print(f"  候选 spec: {manifest['candidate']['spec']}")
        print(f"  候选 spec 预检: {'通过' if manifest['candidate']['valid'] else '未通过'}")
        print(f"  影响器件: {revision['impacted_parts']}")
        print(f"  影响网络: {revision['impacted_nets']}")
        print(f"  复验项: {', '.join(revision['recheck'])}")
        if revision["violations"]:
            print("[BoardPilot] 约束冲突:")
            for item in revision["violations"]:
                print(f"  - {item}", file=sys.stderr)
        for item in revision.get("blocked_reasons", []):
            if isinstance(item, str):
                print(f"  - {item}", file=sys.stderr)
            else:
                print(f"  - [{item.get('code', 'ERROR')}] {item.get('message', '')}", file=sys.stderr)
        if manifest.get("plan"):
            print(f"  计划证据: {manifest['plan']}")
    return 1 if revision["status"] == "blocked" else 0


def _feedback(args: argparse.Namespace) -> int:
    evidence = Path(args.evidence).resolve()
    result_path = evidence / "result.json"
    if not result_path.exists():
        print(f"[BoardPilot] 缺少 {result_path}", file=sys.stderr)
        return 1
    result = json.loads(result_path.read_text(encoding="utf-8"))
    constraints = Lock.load(Path(args.lock).resolve()).to_dict() if args.lock else None
    feedback = build_planner_feedback(result, constraints)

    out = Path(args.out).resolve() if args.out else evidence / "feedback.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(feedback, ensure_ascii=False, indent=2), encoding="utf-8")
    # feedback.json is sealed by the manifest, so a refresh after the run (e.g.
    # with a constraint lock) has to re-seal; otherwise every later `accept`
    # reports the sealed copy as drifted.
    if out == evidence / "feedback.json":
        try:
            write_manifest(evidence)
        except Exception as exc:  # keep the report readable, but say it loudly
            print(f"[BoardPilot] 重新封存失败: {exc}", file=sys.stderr)

    summary = feedback["summary"]
    if args.json:
        print(json.dumps(feedback, ensure_ascii=False, indent=2))
    else:
        print(f"[BoardPilot] 规划器修复提示: {feedback['status']}")
        print(f"  错误: {summary['errors']}，警告: {summary['warnings']}")
        print(f"  涉及器件: {summary['affected_designators'] or '无'}")
        print(f"  涉及网络: {summary['affected_nets'] or '无'}")
        print(f"  复验项: {', '.join(feedback['recheck'])}")
        print(f"  提示证据: {out}")
    return 1 if feedback["status"] == "blocked" else 0


def _accept(args: argparse.Namespace) -> int:
    evidence = Path(args.evidence).resolve()
    out = Path(args.out).resolve() if args.out else evidence / "acceptance.json"
    report = accept_evidence(
        evidence,
        Path(args.spec).resolve() if args.spec else None,
        out,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        summary = report["summary"]
        print(f"[BoardPilot] 独立验收: {report['status']}")
        print(f"  pass={summary['pass']} fail={summary['fail']} not_checked={summary['not_checked']}")
        for item in report["checks"]:
            if item["status"] != "pass":
                print(f"  [{item['status']}] {item['title']}: {item['detail']}")
        print(f"  报告: {out}")
    return 0 if report["status"] == "pass" else 1


def _manifest(args: argparse.Namespace) -> int:
    evidence = Path(args.evidence).resolve()
    out = Path(args.out).resolve() if args.out else None
    target = write_manifest(evidence, out)
    print(f"[BoardPilot] 产物清单: {target}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Single source of truth for subcommands.

    The polish audit reads this to check that every ``boardpilot <cmd>`` in the
    docs really exists; a hardcoded list in the audit drifted the moment a new
    command was added.
    """

    parser = argparse.ArgumentParser(prog="boardpilot")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="编译一个设计案例")
    run_parser.add_argument("spec", help="案例 spec.json 路径")
    run_parser.add_argument("--evidence", help="证据输出目录")

    repeat_parser = sub.add_parser("repeat", help="同一 spec 连续跑多次，记录通过率与 DRC 波动")
    repeat_parser.add_argument("spec", help="案例 spec.json 路径")
    repeat_parser.add_argument("--times", type=int, default=2, help="运行次数，至少 2，默认 2")
    repeat_parser.add_argument("--out", help="重复运行报告目录")
    repeat_parser.add_argument(
        "--slim",
        action="store_true",
        help="每轮只保留 result/placement/PCB 图，删掉 Gerber/STEP/PDF 等重复大文件",
    )

    sub.add_parser("doctor", help="检查嘉立创EDA CLI 与桥接状态")

    lock_parser = sub.add_parser("lock", help="从 spec 生成约束锁")
    lock_parser.add_argument("spec", help="案例 spec.json 路径")
    lock_parser.add_argument("--out", help="输出路径，默认 spec 同目录 constraints.lock.json")
    lock_parser.add_argument("--mutable-part", action="append", default=[], help="允许变更的器件位号")
    lock_parser.add_argument("--mutable-net", action="append", default=[], help="允许变更的网络名")

    eco_parser = sub.add_parser("eco", help="比较两个 spec 并检查约束锁")
    eco_parser.add_argument("--base", required=True, help="变更前 spec")
    eco_parser.add_argument("--new", required=True, help="变更后 spec")
    eco_parser.add_argument("--lock", required=True, help="constraints.lock.json")
    eco_parser.add_argument("--json", action="store_true", help="输出 JSON")

    verify_parser = sub.add_parser("verify", help="离线复核证据目录")
    verify_parser.add_argument("evidence", help="evidence/<case> 目录")

    accept_parser = sub.add_parser("accept", help="独立复验证据：重读 spec 与产物，不信任 result.json 的 checks")
    accept_parser.add_argument("evidence", help="evidence/<case> 目录")
    accept_parser.add_argument("--spec", help="spec.json 路径，默认读取 result.json 的记录")
    accept_parser.add_argument("--out", help="验收报告路径，默认写入证据目录的 acceptance.json")
    accept_parser.add_argument("--json", action="store_true", help="输出 JSON 验收报告")

    manifest_parser = sub.add_parser("manifest", help="为证据目录生成 SHA-256 产物清单")
    manifest_parser.add_argument("evidence", help="evidence/<case> 目录")
    manifest_parser.add_argument("--out", help="清单路径，默认 evidence/<case>/manifest.json")

    matrix_parser = sub.add_parser("matrix", help="运行多模型兼容矩阵")
    matrix_parser.add_argument("--models", default="configs/models.example.json", help="模型配置 JSON")
    matrix_parser.add_argument(
        "--cases",
        nargs="+",
        default=["cases/02_555_astable/spec.json"],
        help="测试案例 spec 列表",
    )
    matrix_parser.add_argument("--out", default="evidence/matrix", help="输出目录")
    matrix_parser.add_argument("--dry-run", action="store_true", help="只生成 prompt")

    review_parser = sub.add_parser("review", help="离线生成设计验收记分卡")
    review_parser.add_argument("evidence", help="evidence/<case> 目录")
    review_parser.add_argument("--matrix", help="模型矩阵目录，默认不复核矩阵记录")
    review_parser.add_argument("--require-model", action="store_true", help="把非 reference 模型实测记录作为必填项")
    review_parser.add_argument("--out", help="把 JSON 验收记分卡写入指定路径")
    review_parser.add_argument("--json", action="store_true", help="输出 JSON 记分卡")

    revise_parser = sub.add_parser("revise", help="生成改版计划并做约束/ECO 检查")
    revise_parser.add_argument("--base", required=True, help="变更前 spec")
    revise_parser.add_argument("--new", required=True, help="变更后 spec")
    revise_parser.add_argument("--lock", required=True, help="constraints.lock.json")
    revise_parser.add_argument("--request", help="原始改版需求（由规划器/Agent 转成结构化 spec）")
    revise_parser.add_argument("--out", help="改版计划输出目录，默认 evidence/eco")
    revise_parser.add_argument("--json", action="store_true", help="输出 JSON 改版计划")

    repair_parser = sub.add_parser("repair", help="基于 feedback 候选修复 spec 生成第二轮复验计划")
    repair_parser.add_argument("--evidence", required=True, help="原始案例 evidence 目录（含 result.json/feedback.json）")
    repair_parser.add_argument("--base", required=True, help="修复前 spec.json")
    repair_parser.add_argument("--new", required=True, help="规划器/Agent 提出的候选修复 spec.json")
    repair_parser.add_argument("--lock", required=True, help="constraints.lock.json")
    repair_parser.add_argument("--request", help="原始修复需求或 DRC/DFM 问题摘要")
    repair_parser.add_argument("--out", help="修复计划与第二轮证据目录，默认 evidence/<case>/repair")
    repair_parser.add_argument("--second-round", help="第二轮证据目录（默认 <out>/second-round）")
    repair_parser.add_argument("--json", action="store_true", help="输出 JSON 修复复验计划")

    feedback_parser = sub.add_parser("feedback", help="把 DRC/DFM 问题整理成规划器修复提示")
    feedback_parser.add_argument("evidence", help="evidence/<case> 目录")
    feedback_parser.add_argument("--lock", help="constraints.lock.json，用于列出必须保留的锁定项")
    feedback_parser.add_argument("--out", help="feedback.json 输出路径，默认证据目录")
    feedback_parser.add_argument("--json", action="store_true", help="输出 JSON 修复提示")

    speccheck_parser = sub.add_parser("speccheck", help="离线检查 spec 一致性，不打开 EDA 客户端")
    speccheck_parser.add_argument("spec", help="BoardPilot spec.json 路径")

    fit_parser = sub.add_parser("fit", help="离线检查外壳内腔、边距、安装孔和连接器禁布区")
    fit_parser.add_argument("spec", help="BoardPilot spec.json 路径")
    fit_parser.add_argument("--json", action="store_true", help="输出 JSON 机械适配报告")

    audit_parser = sub.add_parser("audit", help="网表级设计审计：去耦、晶振、复位、USB 等易漏项")
    audit_parser.add_argument("spec", help="BoardPilot spec.json 路径")
    audit_parser.add_argument("--json", action="store_true", help="输出 JSON 审计报告")

    freehand_parser = sub.add_parser(
        "freehand", help="薄 harness：只暴露工具，不预设流程/尺寸/预算"
    )
    freehand_sub = freehand_parser.add_subparsers(dest="freehand_command")
    freehand_sub.add_parser("tools", help="打印工具目录与对照的基线固定参数")
    fh_run = freehand_sub.add_parser("run", help="执行一份调用方自己写的计划")
    fh_run.add_argument("plan", help="计划文件（ops 数组）")
    fh_run.add_argument("--evidence", help="证据目录（默认 evidence/<case>/freehand）")
    fh_run.add_argument(
        "--on-error",
        choices=["abort", "continue"],
        default="abort",
        help="失败即回滚中止，或继续执行收集全部错误",
    )
    fh_compare = freehand_sub.add_parser("compare", help="基线 run 与 freehand 证据对照")
    fh_compare.add_argument("baseline", help="基线证据目录或 result.json")
    fh_compare.add_argument("freehand", help="freehand 证据目录或 freehand.json")
    fh_compare.add_argument("--json", action="store_true", help="输出 JSON")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "doctor":
        return _doctor()
    if args.command == "run":
        return _run(args)
    if args.command == "repeat":
        return _repeat(args)
    if args.command == "lock":
        return _lock(args)
    if args.command == "eco":
        return _eco(args)
    if args.command == "verify":
        return _verify(args)
    if args.command == "accept":
        return _accept(args)
    if args.command == "manifest":
        return _manifest(args)
    if args.command == "matrix":
        return _matrix(args)
    if args.command == "review":
        return _review(args)
    if args.command == "revise":
        return _revise(args)
    if args.command == "repair":
        return _repair(args)
    if args.command == "feedback":
        return _feedback(args)
    if args.command == "speccheck":
        return _speccheck(args)
    if args.command == "fit":
        return _fit(args)
    if args.command == "audit":
        return _audit(args)
    if args.command == "freehand":
        return _freehand(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
