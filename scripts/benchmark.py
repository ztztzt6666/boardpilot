"""BoardBench: score the reproducible cases from their evidence."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "benchmark.json"


def score_case(spec_path: Path) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    result_path = ROOT / "evidence" / spec_path.parent.name / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    checks = result.get("checks", {})
    steps = result.get("steps", {})
    pcb = bool(spec.get("pcb"))

    checks_ratio = (
        sum(1 for value in checks.values() if value) / len(checks) if checks else 0.0
    )
    net_checks = {name: value for name, value in checks.items() if name.startswith("net_membership:")}
    net_ratio = sum(1 for value in net_checks.values() if value) / len(net_checks) if net_checks else 0.0

    schematic_drc = int((steps.get("drc") or {}).get("errorCount", 1))
    pcb_drc = None
    if pcb:
        pcb_drc = int(((steps.get("pcb_export") or {}).get("drc") or {}).get("totalCount", 1))
    drc_score = (1.0 if schematic_drc == 0 else 0.0) + (1.0 if (not pcb or pcb_drc == 0) else 0.0)
    drc_ratio = drc_score / 2.0

    expected_artifacts = ["netlist", "bom", "png"]
    if pcb:
        expected_artifacts += ["gerber", "pnp", "pcb_pdf"]
    artifacts = result.get("evidence", {})
    artifact_ratio = (
        sum(1 for name in expected_artifacts if artifacts.get(name)) / len(expected_artifacts)
        if expected_artifacts
        else 0.0
    )

    overall = 0.4 * checks_ratio + 0.2 * net_ratio + 0.2 * drc_ratio + 0.2 * artifact_ratio
    return {
        "case": spec_path.parent.name,
        "parts": len(spec.get("parts", [])),
        "nets": len(spec.get("nets", [])),
        "pcb": pcb,
        "checks": f"{sum(1 for value in checks.values() if value)}/{len(checks)}",
        "schematic_drc_errors": schematic_drc,
        "pcb_drc_errors": pcb_drc,
        "net_membership": f"{sum(1 for value in net_checks.values() if value)}/{len(net_checks)}",
        "artifacts": f"{sum(1 for name in expected_artifacts if artifacts.get(name))}/{len(expected_artifacts)}",
        "score": round(overall, 4),
    }


def main() -> int:
    rows = [score_case(path) for path in sorted((ROOT / "cases").glob("*/spec.json"))]
    total = round(sum(row["score"] for row in rows) / len(rows), 4) if rows else 0.0
    payload = {"cases": rows, "mean_score": total}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("| 案例 | 器件 | 网络 | 校核 | SCH DRC | PCB DRC | 网表成员 | 产物 | 分数 |")
    print("|---|---:|---:|---|---:|---:|---|---:|---:|")
    for row in rows:
        print(
            f"| {row['case']} | {row['parts']} | {row['nets']} | {row['checks']} | "
            f"{row['schematic_drc_errors']} | "
            f"{'—' if row['pcb_drc_errors'] is None else row['pcb_drc_errors']} | "
            f"{row['net_membership']} | {row['artifacts']} | {row['score']:.2f} |"
        )
    print(f"\nBoardBench mean score: {total:.2f}")
    print(f"[benchmark] {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
