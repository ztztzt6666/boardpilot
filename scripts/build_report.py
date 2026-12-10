"""Build a self-contained HTML report from evidence (stdlib only)."""

from __future__ import annotations

import base64
import html
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "index.html"


def image_data(path: Path, crop: bool = False, mask_title_block: bool = False) -> str:
    if not path.exists() or path.stat().st_size > 3_000_000:
        return ""
    payload = path.read_bytes()
    if crop:
        try:
            from PIL import Image, ImageChops, ImageDraw

            image = Image.open(io.BytesIO(payload)).convert("RGB")
            width, height = image.size
            gray = image.convert("L").point(lambda value: 0 if value < 200 else 255)
            if mask_title_block:
                draw = ImageDraw.Draw(gray)
                # Drop the page frame and the title block so the crop follows
                # the actual circuit, not the A4 sheet border.
                frame_x = int(width * 0.06)
                frame_y = int(height * 0.06)
                draw.rectangle([0, 0, width, frame_y], fill=255)
                draw.rectangle([0, height - frame_y, width, height], fill=255)
                draw.rectangle([0, 0, frame_x, height], fill=255)
                draw.rectangle([width - frame_x, 0, width, height], fill=255)
                draw.rectangle(
                    [int(width * 0.52), int(height * 0.60), width, height],
                    fill=255,
                )
            bbox = ImageChops.invert(gray).getbbox()
            if bbox:
                margin = 40
                image = image.crop(
                    (
                        max(0, bbox[0] - margin),
                        max(0, bbox[1] - margin),
                        min(width, bbox[2] + margin),
                        min(height, bbox[3] + margin),
                    )
                )
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                payload = buffer.getvalue()
        except Exception:
            pass
    encoded = base64.b64encode(payload).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def review_meta(review: dict) -> str:
    if not review:
        return ""
    return (
        f" · 记分卡 {review.get('score', 0):.1f} 分"
        f" · 通过 {review.get('pass', 0)} / 警告 {review.get('warn', 0)} / 失败 {review.get('fail', 0)}"
    )


def main() -> int:
    cases = []
    for spec_path in sorted((ROOT / "cases").glob("*/spec.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        name = spec_path.parent.name
        evidence = ROOT / "evidence" / name
        result_path = evidence / "result.json"
        result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
        review_path = evidence / "review.json"
        review = json.loads(review_path.read_text(encoding="utf-8")) if review_path.exists() else {}
        checks = result.get("checks", {})
        passed = sum(1 for value in checks.values() if value)
        total = len(checks)
        images = {
            "schematic": image_data(
                evidence / f"{name}_schematic.png",
                crop=True,
                mask_title_block=True,
            ),
            "pcb": image_data(evidence / f"{name}_pcb.png", crop=True),
        }
        cases.append(
            {
                "name": name,
                "title": spec.get("friendly_name", name),
                "description": spec.get("description", ""),
                "parts": len(spec.get("parts", [])),
                "nets": len(spec.get("nets", [])),
                "checks": f"{passed}/{total}" if total else "—",
                "ok": bool(checks) and passed == total,
                "review": review.get("summary", {}),
                "evidence": evidence,
                "images": images,
                "files": sorted(p.name for p in evidence.glob("*") if p.is_file()),
                # Real numbers for the KPI strip: the schematic DRC count is
                # recorded, the PCB gate is a boolean (the pipeline only passes
                # it when the post-route DRC is empty).
                "sch_errors": int(((result.get("steps") or {}).get("drc") or {}).get("errorCount") or 0),
                "pcb_gate": ((result.get("steps") or {}).get("pcb_auto") or {}).get("drcAfterRoute"),
            }
        )

    matrix = {}
    matrix_path = ROOT / "evidence" / "matrix" / "matrix.json"
    if matrix_path.exists():
        matrix = json.loads(matrix_path.read_text(encoding="utf-8")).get("models", {})

    benchmark = {}
    benchmark_path = ROOT / "report" / "benchmark.json"
    if benchmark_path.exists():
        benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))

    eco_reports = {}
    eco_dir = ROOT / "evidence" / "eco"
    for report_name in ("eco-report.json", "violation-report.json"):
        report_path = eco_dir / report_name
        if report_path.exists():
            eco_reports[report_name] = json.loads(report_path.read_text(encoding="utf-8"))

    rows = []
    for case in cases:
        status = "通过" if case["ok"] else "未完成"
        rows.append(
            f"<tr><td>{html.escape(case['name'])}</td><td>{case['parts']}</td>"
            f"<td>{case['nets']}</td><td>{case['checks']}</td>"
            f"<td class={'ok' if case['ok'] else 'warn'}>{status}</td></tr>"
        )

    cards = []
    for case in cases:
        links = "".join(
            f'<a href="../evidence/{case["name"]}/{html.escape(name)}">{html.escape(name)}</a> '
            for name in case["files"]
            if name.endswith((".net", ".csv", ".zip", ".pdf", ".step"))
        )
        images = ""
        if case["images"]["schematic"]:
            images += (
                f'<figure><img src="{case["images"]["schematic"]}" alt="schematic">'
                "<figcaption>原理图</figcaption></figure>"
            )
        if case["images"]["pcb"]:
            images += (
                f'<figure><img src="{case["images"]["pcb"]}" alt="pcb">'
                "<figcaption>PCB</figcaption></figure>"
            )
        cards.append(
            f"""
            <section class="card">
              <h3>{html.escape(case['title'])} <span class="chip">{html.escape(case['name'])}</span></h3>
              <p>{html.escape(case['description'])}</p>
              <p class="meta">器件 {case['parts']} · 网络 {case['nets']} · 校核 {case['checks']}{review_meta(case['review'])}</p>
              <div class="images">{images}</div>
              <p class="links">{links}</p>
            </section>
            """
        )

    matrix_rows = []
    for vendor, result in matrix.items():
        for case_name, info in result.items():
            status = info.get("status", "—")
            matrix_rows.append(
                f"<tr><td>{html.escape(vendor)}</td><td>{html.escape(case_name)}</td>"
                f"<td>{html.escape(str(status))}</td></tr>"
            )

    bench_rows = []
    for row in benchmark.get("cases", []):
        bench_rows.append(
            f"<tr><td>{html.escape(row['case'])}</td><td>{row['parts']}</td>"
            f"<td>{row['nets']}</td><td>{html.escape(str(row['checks']))}</td>"
            f"<td>{row['schematic_drc_errors']}</td>"
            f"<td>{'—' if row['pcb_drc_errors'] is None else row['pcb_drc_errors']}</td>"
            f"<td>{html.escape(str(row['net_membership']))}</td>"
            f"<td>{row['score']:.2f}</td></tr>"
        )
    bench_mean = benchmark.get("mean_score", 0)

    eco_rows = []
    eco_scenarios = [
        ("允许的 R2 改版", "eco-report.json"),
        ("锁定 U1 被替换", "violation-report.json"),
    ]
    for label, report_name in eco_scenarios:
        data = eco_reports.get(report_name)
        if not data:
            continue
        diff = data.get("diff", {})
        changed = ", ".join(diff.get("parts", {}).get("changed", [])) or "—"
        impacted = ", ".join(diff.get("impacted_parts", [])) or "—"
        recheck = ", ".join(diff.get("recheck", [])) or "—"
        violations = "；".join(data.get("violations", [])) or "无"
        status = "允许并复验" if data.get("ok") else "拒绝变更"
        eco_rows.append(
            f"<tr><td>{html.escape(label)}</td><td>{html.escape(changed)}</td>"
            f"<td>{html.escape(impacted)}</td><td>{html.escape(recheck)}</td>"
            f"<td>{html.escape(violations)}</td><td>{html.escape(status)}</td></tr>"
        )

    # Board advice is the only output that tells someone what to order, so it
    # gets its own table instead of hiding inside the case cards.
    advice_rows = []
    advice_paths = sorted((ROOT / "evidence" / "advice-check").glob("*.json"))
    advice_paths += sorted((ROOT / "evidence" / "advice-stability").glob("run-*/advice-check.json"))
    for path in advice_paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        advice = data.get("advice") or {}
        if not advice:
            continue
        reserve = advice.get("connector_reserve") or {}
        second = data.get("second") or {}
        current = f"{advice.get('current_width', '—')}×{advice.get('current_height', '—')}"
        advised = f"{advice.get('min_width', '—')}×{advice.get('min_height', '—')}"
        verified = data.get("verified") is True or data.get("status") == "verified"
        label = path.relative_to(ROOT / "evidence").as_posix()
        advice_rows.append(
            f"<tr><td>{html.escape(label)}</td><td>{html.escape(advice.get('spec') or path.stem)}</td>"
            f"<td>{html.escape(current)}</td><td>{html.escape(advised)}</td>"
            f"<td>{html.escape(str(advice.get('reason') or '—'))}</td>"
            f"<td>{html.escape(str(reserve.get('driver') or '—'))}</td>"
            f"<td>{'已按建议复跑 ' + str(second.get('passed')) + '/' + str(second.get('total')) if second else '—'}</td>"
            f"<td class={'ok' if verified else 'warn'}>{'已验证' if verified else '未验证'}</td></tr>"
        )

    # The footer used to hard-code "v0.4" and a fixed build date, which reads as
    # a stale artifact now that the package is on 0.40.x. Take the version from
    # the package, and leave the date out so a rebuild doesn't churn the file.
    try:
        from boardpilot import __version__ as report_version
    except Exception:
        report_version = "unknown"

    gated = [c for c in cases if c["pcb_gate"] is not None]
    gate_pass = sum(1 for c in gated if c["pcb_gate"])
    gate_total = len(gated)

    document = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BoardPilot · 嘉立创EDA AI 生态热身赛</title>
<style>
  :root {{ --bg:#0d1117; --panel:#161b22; --text:#e6edf3; --muted:#8b949e; --line:#30363d; --ok:#3fb950; --warn:#d29922; --accent:#58a6ff; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif; line-height:1.6; }}
  header {{ padding:56px 24px 32px; max-width:1200px; margin:0 auto; }}
  h1 {{ margin:0 0 8px; font-size:42px; letter-spacing:-1px; }}
  .tagline {{ color:var(--muted); font-size:18px; }}
  .hashtag {{ display:inline-block; margin-top:16px; color:var(--accent); border:1px solid var(--line); border-radius:999px; padding:4px 14px; font-size:14px; }}
  main {{ max-width:1200px; margin:0 auto; padding:0 24px 80px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:16px; margin:24px 0 40px; }}
  .kpi {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:18px; }}
  .kpi strong {{ display:block; font-size:32px; }}
  .kpi span {{ color:var(--muted); font-size:14px; }}
  table {{ width:100%; border-collapse:collapse; background:var(--panel); border:1px solid var(--line); border-radius:12px; overflow:hidden; }}
  th,td {{ padding:10px 12px; border-bottom:1px solid var(--line); text-align:left; }}
  th {{ color:var(--muted); font-weight:600; }}
  .ok {{ color:var(--ok); }} .warn {{ color:var(--warn); }}
  .cards {{ display:grid; gap:20px; margin-top:24px; }}
  .card {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:20px; }}
  .card h3 {{ margin:0 0 8px; }}
  .chip {{ font-size:12px; color:var(--muted); border:1px solid var(--line); border-radius:999px; padding:2px 10px; margin-left:8px; }}
  .meta {{ color:var(--muted); font-size:14px; }}
  .images {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:16px; margin:16px 0; }}
  figure {{ margin:0; background:#0b0f14; border:1px solid var(--line); border-radius:10px; padding:10px; }}
  figure img {{ width:100%; height:auto; display:block; border-radius:6px; }}
  figcaption {{ color:var(--muted); font-size:13px; margin-top:8px; }}
  .links a {{ color:var(--accent); margin-right:14px; font-size:14px; }}
  code {{ background:#0b0f14; border:1px solid var(--line); border-radius:6px; padding:2px 6px; }}
  pre {{ background:#0b0f14; border:1px solid var(--line); border-radius:10px; padding:16px; overflow:auto; }}
  footer {{ color:var(--muted); text-align:center; padding:32px; border-top:1px solid var(--line); }}
</style>
</head>
<body>
<header>
  <h1>BoardPilot（板舵手）</h1>
  <p class="tagline">约束锁定 + 增量改版 + 闭环复验的硬件设计 Agent</p>
  <span class="hashtag">#嘉立创EDA AI生态热身赛</span>
</header>
<main>
  <div class="kpis">
    <div class="kpi"><strong>{len(cases)}</strong><span>可运行案例</span></div>
    <div class="kpi"><strong>{sum(1 for c in cases if c['ok'])}</strong><span>全链路通过</span></div>
    <div class="kpi"><strong>{sum(c['sch_errors'] for c in cases)}</strong><span>原理图 DRC error（实计）</span></div>
    <div class="kpi"><strong>{gate_pass}/{gate_total}</strong><span>布线后 DRC 闸门通过</span></div>
  </div>

  <h2>案例总览</h2>
  <table>
    <thead><tr><th>案例</th><th>器件</th><th>网络</th><th>校核</th><th>状态</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>

  <h2>案例详情</h2>
  <div class="cards">{''.join(cards)}</div>

  <h2>BoardBench</h2>
  <table>
    <thead><tr><th>案例</th><th>器件</th><th>网络</th><th>校核</th><th>SCH DRC</th><th>PCB DRC</th><th>网表成员</th><th>分数</th></tr></thead>
    <tbody>{''.join(bench_rows) or '<tr><td colspan="8">尚未评分</td></tr>'}</tbody>
  </table>
  <p class="meta">平均分：{bench_mean:.2f}</p>

  <h2>多模型矩阵</h2>
  <table>
    <thead><tr><th>厂商</th><th>案例</th><th>状态</th></tr></thead>
    <tbody>{''.join(matrix_rows) or '<tr><td colspan="3">尚未运行</td></tr>'}</tbody>
  </table>

  <h2>约束锁与增量 ECO</h2>
  <table>
    <thead><tr><th>场景</th><th>变更器件</th><th>影响器件</th><th>复验项</th><th>约束冲突</th><th>结果</th></tr></thead>
    <tbody>{''.join(eco_rows) or '<tr><td colspan="6">尚未生成 ECO 证据</td></tr>'}</tbody>
  </table>
  <pre>python -m boardpilot lock cases/04_type_c_555/spec.json --mutable-part R1 --mutable-part R2 --mutable-net DISCH --mutable-net THR_TRIG
python -m boardpilot eco --base cases/04_type_c_555/spec.json --new cases/04_type_c_555/spec.eco.json --lock cases/04_type_c_555/constraints.lock.json
python scripts/run_eco_evidence.py</pre>

  <h2>板框建议（会花钱的数值）</h2>
  <table>
    <thead><tr><th>证据</th><th>spec</th><th>当前板框</th><th>建议板框</th><th>触发原因</th><th>余量来源</th><th>按建议复跑</th><th>状态</th></tr></thead>
    <tbody>{''.join(advice_rows) or '<tr><td colspan="8">尚未生成板框建议证据</td></tr>'}</tbody>
  </table>
  <p class="meta">建议值基于导入时刻的器件本体包围盒，并按封装给连接器留余量；它只说明“这个尺寸跑通了”，换器件/换外壳要重新跑 <code>scripts/verify_board_advice.py</code>。</p>

  <h2>复现</h2>
  <pre>python -m pip install -e .
python -m boardpilot run cases/02_555_astable/spec.json --evidence evidence/02_555_astable
python -m boardpilot verify evidence/02_555_astable</pre>
</main>
<footer>BoardPilot v{report_version} · 证据由流水线自动生成</footer>
</body>
</html>
"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(document, encoding="utf-8")
    print(f"[report] {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
