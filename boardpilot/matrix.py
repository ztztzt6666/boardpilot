"""Model-agnostic matrix runner.

Each vendor/model is asked to turn a case README into a BoardPilot spec.
The generated spec is validated, then compiled through the normal pipeline.
A deterministic ``reference`` adapter uses the canonical spec and needs no API.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .pipeline import DesignSpec, Pipeline


@dataclass
class ModelConfig:
    name: str
    kind: str = "reference"  # reference | openai
    base_url: str = ""
    model: str = ""
    api_key_env: str = ""


def load_models(path: Path) -> list[ModelConfig]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [ModelConfig(**item) for item in data]


def build_prompt(case_path: Path) -> str:
    case_dir = case_path.parent
    readme = (case_dir / "README.md").read_text(encoding="utf-8")
    canonical = json.loads(case_path.read_text(encoding="utf-8"))
    parts = [
        {"ref": part["ref"], "lcsc": part["lcsc"]}
        for part in canonical.get("parts", [])
    ]
    schema = {
        "name": "case_name",
        "friendly_name": "BoardPilot case",
        "description": "one line",
        "connectivity": "labels",
        "pcb": False,
        "pcb_auto": False,
        "board_width": 1200,
        "board_height": 900,
        "parts": [{"ref": "R1", "lcsc": "C17408", "x": 300, "y": 300}],
        "nets": [
            {
                "name": "VCC",
                "kind": "power",
                "pins": ["R1.1"],
                "trunk": "above",
            }
        ],
    }
    return (
        "你是 BoardPilot 的硬件设计规划器。根据任务说明，输出唯一一个 JSON 设计 spec，"
        "不要输出 Markdown、解释或代码块。\n\n"
        f"任务说明：\n{readme}\n\n"
        f"可用器件（必须使用这些立创编号）：\n{json.dumps(parts, ensure_ascii=False)}\n\n"
        "spec 字段示例：\n"
        f"{json.dumps(schema, ensure_ascii=False, indent=2)}\n\n"
        "坐标范围 0..1100（X）与 0..750（Y），器件之间至少间隔 80。\n"
        "网络引脚格式为 位号.引脚号或位号.引脚名。只输出 JSON。"
    )


def call_openai(config: ModelConfig, prompt: str, timeout: float = 120.0) -> str:
    api_key = os.environ.get(config.api_key_env)
    if not api_key:
        raise RuntimeError(f"缺少环境变量 {config.api_key_env}")
    url = config.base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": config.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail[:500]}") from exc
    return payload["choices"][0]["message"]["content"]


def extract_json(text: str) -> dict[str, Any] | None:
    start = text.find("{")
    if start < 0:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def run_matrix(
    models_path: Path,
    case_paths: list[Path],
    out_root: Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    models = load_models(models_path)
    report: dict[str, Any] = {"models": {}, "cases": [str(p) for p in case_paths]}

    for model in models:
        model_out = out_root / model.name
        model_out.mkdir(parents=True, exist_ok=True)
        model_report: dict[str, Any] = {}
        for case_path in case_paths:
            case_dir = case_path.parent
            out = model_out / case_dir.name
            out.mkdir(parents=True, exist_ok=True)
            prompt = build_prompt(case_path)
            (out / "prompt.md").write_text(prompt, encoding="utf-8")

            if dry_run:
                model_report[case_dir.name] = {"status": "dry-run"}
                continue

            if model.kind == "reference":
                spec_data = json.loads(case_path.read_text(encoding="utf-8"))
                (out / "response.txt").write_text(
                    json.dumps(spec_data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            elif model.kind == "openai":
                try:
                    response = call_openai(model, prompt)
                except Exception as exc:
                    model_report[case_dir.name] = {"status": "skipped", "error": str(exc)}
                    continue
                (out / "response.txt").write_text(response, encoding="utf-8")
                spec_data = extract_json(response)
                if not spec_data:
                    model_report[case_dir.name] = {"status": "invalid-json"}
                    continue
            else:
                model_report[case_dir.name] = {"status": "unknown-kind"}
                continue

            spec_path = out / "spec.json"
            spec_path.write_text(
                json.dumps(spec_data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            try:
                DesignSpec.load(spec_path)
            except Exception as exc:
                model_report[case_dir.name] = {"status": "invalid-spec", "error": str(exc)}
                continue

            try:
                result = Pipeline().run(spec_path, out / "evidence")
                model_report[case_dir.name] = {
                    "status": "passed" if result.get("ok") else "failed",
                    "checks": result.get("checks", {}),
                    "evidence": (out / "evidence" / "result.json").as_posix(),
                }
            except Exception as exc:
                model_report[case_dir.name] = {"status": "run-error", "error": str(exc)}

        report["models"][model.name] = model_report
        (out_root / "matrix.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return report
