"""Run the full offline verification path without opening the EDA client.

This mirrors the GitHub Actions checks and lets a reviewer validate committed
evidence, spec rules, constraint ECO, review scorecards, compliance rules, unit
tests, BoardBench and the HTML report on a machine that does not have the
JLCEDA Pro desktop CLI installed.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def run(label: str, command: list[str], env: dict[str, str]) -> None:
    print(f"\n[offline-check] {label}")
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def main() -> int:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    cases = sorted(path.parent.name for path in ROOT.glob("cases/*/spec.json"))

    run("validate case specs", [PYTHON, "scripts/validate_specs.py"], env)
    run("regenerate local ECO evidence", [PYTHON, "scripts/run_eco_evidence.py"], env)
    if (ROOT / ".git").exists():
        run("verify committed ECO evidence matches generator", ["git", "diff", "--exit-code", "--", "evidence/eco"], env)

    for case in cases:
        run(
            f"review evidence: {case}",
            [
                PYTHON,
                "-m",
                "boardpilot",
                "review",
                f"evidence/{case}",
                "--matrix",
                "evidence/matrix",
            ],
            env,
        )

    run("submission compliance", [PYTHON, "scripts/check_compliance.py"], env)
    run("unit tests", [PYTHON, "-m", "unittest", "discover", "-s", "tests", "-v"], env)
    run("BoardBench", [PYTHON, "scripts/benchmark.py"], env)
    if (ROOT / ".git").exists():
        run("verify committed benchmark baseline matches current evidence", ["git", "diff", "--exit-code", "--", "report/benchmark.json"], env)
    run("build HTML report", [PYTHON, "scripts/build_report.py"], env)

    print("\n[offline-check] PASS: offline verification completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
