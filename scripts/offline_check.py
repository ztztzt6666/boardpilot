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


def ensure_clean_git_path(label: str, path: str, env: dict[str, str], suffix: str | None = None) -> None:
    if not (ROOT / ".git").exists():
        return
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    target = Path(path)
    offending: list[str] = []
    for line in status:
        if len(line) < 4:
            continue
        changed = Path(line[3:].split(" -> ")[-1].strip('"'))
        in_target = changed == target or changed.is_relative_to(target)
        matches_suffix = suffix is None or changed.name.endswith(suffix)
        if in_target and matches_suffix:
            offending.append(line)
    if offending:
        raise SystemExit(f"[offline-check] ERROR: {label} contains uncommitted changes:\n" + "\n".join(offending))
    print(f"\n[offline-check] {label}: committed state is clean")


def main() -> int:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    cases = sorted(path.parent.name for path in ROOT.glob("cases/*/spec.json"))

    run("validate case specs", [PYTHON, "scripts/validate_specs.py"], env)
    for case in cases:
        run(
            f"design audit: {case}",
            [PYTHON, "-m", "boardpilot", "audit", f"cases/{case}/spec.json"],
            env,
        )
    run("regenerate local ECO evidence", [PYTHON, "scripts/run_eco_evidence.py"], env)
    ensure_clean_git_path("committed ECO evidence", "evidence/eco", env)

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
                "--out",
                f"evidence/{case}/review.json",
            ],
            env,
        )

    ensure_clean_git_path("committed review scorecards", "evidence", env, suffix="review.json")
    ensure_clean_git_path("committed artifact manifests", "evidence", env, suffix="manifest.json")
    for case in cases:
        run(
            f"independent acceptance: {case}",
            [
                PYTHON,
                "-m",
                "boardpilot",
                "accept",
                f"evidence/{case}",
                "--out",
                f"evidence/{case}/acceptance.json",
            ],
            env,
        )
    ensure_clean_git_path("committed acceptance reports", "evidence", env, suffix="acceptance.json")
    run("repair cycle audit", [PYTHON, "scripts/check_repair_cycle.py"], env)
    run("board advice audit", [PYTHON, "scripts/check_advice_cycle.py"], env)
    run("repeat audit", [PYTHON, "scripts/check_repeat.py"], env)
    run("adversarial audit", [PYTHON, "scripts/polish_audit.py"], env)
    run("submission compliance", [PYTHON, "scripts/check_compliance.py"], env)
    run("unit tests", [PYTHON, "-m", "unittest", "discover", "-s", "tests", "-v"], env)
    run("BoardBench", [PYTHON, "scripts/benchmark.py"], env)
    ensure_clean_git_path("committed benchmark baseline", "report/benchmark.json", env)
    run("build HTML report", [PYTHON, "scripts/build_report.py"], env)

    print("\n[offline-check] PASS: offline verification completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
