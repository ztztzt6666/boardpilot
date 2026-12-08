"""Record one polish round: adversarial audit + offline verification.

The loop is deliberately boring: audit finds concrete complaints, a round of
fixes lands, this script re-audits and re-runs the offline checks, and appends
the result to ``report/polish-log.json`` so the iteration history is visible
instead of being claimed in prose.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
LOG = ROOT / "report" / "polish-log.json"


def version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("version ="):
            return line.split('"')[1]
    return "unknown"


def run(command: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT)},
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def main() -> int:
    parser = argparse.ArgumentParser(description="记录一轮打磨")
    parser.add_argument("--label", required=True, help="这一轮改了什么")
    parser.add_argument("--skip-offline", action="store_true", help="跳过离线复验（只审计）")
    args = parser.parse_args()

    audit_code, audit_output = run([PYTHON, "scripts/polish_audit.py"])
    findings = json.loads((ROOT / "report" / "polish-findings.json").read_text(encoding="utf-8"))["findings"]
    counts = {level: sum(1 for item in findings if item["severity"] == level) for level in ("error", "warn", "info")}

    offline = "skipped"
    bench_mean = None
    if not args.skip_offline:
        started = time.time()
        offline_code, offline_output = run([PYTHON, "scripts/offline_check.py"])
        offline = "pass" if offline_code == 0 else "fail"
        benchmark = ROOT / "report" / "benchmark.json"
        if benchmark.exists():
            bench_mean = json.loads(benchmark.read_text(encoding="utf-8")).get("mean_score")
        if offline_code != 0:
            print(offline_output[-4000:])
    else:
        started = time.time()

    log: dict = {"rounds": []}
    if LOG.exists():
        log = json.loads(LOG.read_text(encoding="utf-8"))
    round_no = len(log.get("rounds", [])) + 1
    log.setdefault("rounds", []).append(
        {
            "round": round_no,
            "version": version(),
            "label": args.label,
            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "duration_s": round(time.time() - started, 1),
            "findings": counts,
            "rules": sorted({item["rule"] for item in findings}),
            "offline_check": offline,
            "bench_mean": bench_mean,
        }
    )
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[polish] 第 {round_no} 轮 · v{version()} · {args.label}")
    print(f"[polish] error={counts['error']} warn={counts['warn']} info={counts['info']} offline={offline}")
    return 0 if audit_code == 0 and offline != "fail" else 1


if __name__ == "__main__":
    raise SystemExit(main())
