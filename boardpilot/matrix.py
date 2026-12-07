"""Model-agnostic matrix runner.

Each vendor/model is asked to turn a case README into a BoardPilot spec.
The generated spec is validated, then compiled through the normal pipeline.
A deterministic ``reference`` adapter uses the canonical spec and needs no API.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .jsonio import extract_json_object
from .pipeline import DesignSpec, Pipeline
from .speccheck import check_spec_data, has_error

ROOT = Path(__file__).resolve().parents[1]


def repo_posix(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


@dataclass
class ModelConfig:
    name: str
    kind: str = "reference"  # reference | openai | host
    base_url: str = ""
    model: str = ""
    api_key_env: str = ""
    response_root: str = ""
    source: str = ""
    notes: str = ""


def load_models(path: Path) -> list[ModelConfig]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [ModelConfig(**item) for item in data]


def recorded_input_dir(model: ModelConfig) -> Path:
    """Resolve the directory containing a host-recorded model response."""
    root = model.response_root or f"evidence/matrix-host/{model.name}"
    path = Path(root)
    return path if path.is_absolute() else ROOT / path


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


def call_openai(
    config: ModelConfig, prompt: str, timeout: float = 120.0
) -> tuple[str, dict[str, Any]]:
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
    started = datetime.now(timezone.utc).isoformat()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail[:500]}") from exc
    finished = datetime.now(timezone.utc).isoformat()
    meta: dict[str, Any] = {
        "started_at": started,
        "finished_at": finished,
        "returned_model": payload.get("model"),
        "usage": payload.get("usage"),
        "finish_reason": (payload.get("choices", [{}])[0].get("finish_reason")),
    }
    return payload["choices"][0]["message"]["content"], meta


def extract_json(text: str) -> dict[str, Any] | None:
    return extract_json_object(text)


def run_matrix(
    models_path: Path,
    case_paths: list[Path],
    out_root: Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    models = load_models(models_path)
    report: dict[str, Any] = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "command": sys.argv,
            "repository_root": repo_posix(ROOT),
        },
        "models": {},
        "model_registry": {model.name: asdict(model) for model in models},
        "cases": [repo_posix(Path(p).resolve()) if Path(p).is_absolute() else str(p) for p in case_paths],
    }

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
            case_meta: dict[str, Any] = {}

            if dry_run:
                model_report[case_dir.name] = {"status": "dry-run"}
                continue

            if model.kind == "reference":
                spec_data = json.loads(case_path.read_text(encoding="utf-8"))
                (out / "response.txt").write_text(
                    json.dumps(spec_data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                case_meta = {
                    "model": {
                        "provider": model.name,
                        "kind": model.kind,
                        "returned_model": "reference",
                    },
                    "usage": None,
                }
                (out / "response.meta.json").write_text(
                    json.dumps(case_meta, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            elif model.kind == "openai":
                try:
                    response, response_meta = call_openai(model, prompt)
                except Exception as exc:
                    model_report[case_dir.name] = {"status": "skipped", "error": str(exc)}
                    continue
                (out / "response.txt").write_text(response, encoding="utf-8")
                meta_payload = {**asdict(model), **response_meta}
                (out / "response.meta.json").write_text(
                    json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                case_meta = {
                    "model": {
                        "provider": model.name,
                        "kind": model.kind,
                        "requested_model": model.model,
                        "returned_model": response_meta.get("returned_model"),
                        "base_url": model.base_url,
                        "api_key_env": model.api_key_env,
                    },
                    "usage": response_meta.get("usage"),
                    "timing": {
                        "started_at": response_meta.get("started_at"),
                        "finished_at": response_meta.get("finished_at"),
                    },
                }
                spec_data = extract_json(response)
                if not spec_data:
                    model_report[case_dir.name] = {"status": "invalid-json", **case_meta}
                    continue
            elif model.kind == "host":
                input_dir = recorded_input_dir(model) / case_dir.name
                response_file = input_dir / "response.txt"
                if not response_file.exists():
                    model_report[case_dir.name] = {
                        "status": "skipped",
                        "error": f"缺少 Agent 宿主记录: {repo_posix(response_file)}",
                        "model": {
                            "provider": model.name,
                            "kind": model.kind,
                            "requested_model": model.model,
                            "source": model.source,
                            "recorded": True,
                        },
                        "usage": None,
                        "notes": model.notes,
                    }
                    continue

                response = response_file.read_text(encoding="utf-8")
                meta_file = input_dir / "response.meta.json"
                supplied_meta = (
                    json.loads(meta_file.read_text(encoding="utf-8"))
                    if meta_file.exists()
                    else {}
                )
                (out / "response.txt").write_text(response, encoding="utf-8")
                meta_payload = {**asdict(model), **supplied_meta, "recorded": True}
                (out / "response.meta.json").write_text(
                    json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                case_meta = {
                    "model": {
                        "provider": model.name,
                        "kind": model.kind,
                        "requested_model": model.model
                        or supplied_meta.get("model", {}).get("requested_model"),
                        "returned_model": supplied_meta.get("model", {}).get("returned_model")
                        or model.model,
                        "source": model.source or supplied_meta.get("model", {}).get("source"),
                        "api_key_env": None,
                    },
                    "usage": supplied_meta.get("usage"),
                    "timing": supplied_meta.get("timing") or {},
                    "recorded": True,
                    "notes": model.notes or supplied_meta.get("notes"),
                }
                spec_data = extract_json(response)
                if not spec_data:
                    model_report[case_dir.name] = {"status": "invalid-json", **case_meta}
                    continue
            else:
                model_report[case_dir.name] = {"status": "unknown-kind"}
                continue

            spec_issues = check_spec_data(spec_data)
            if has_error(spec_issues):
                model_report[case_dir.name] = {
                    "status": "invalid-spec",
                    "issues": spec_issues,
                    **case_meta,
                }
                continue

            spec_path = out / "spec.json"
            spec_path.write_text(
                json.dumps(spec_data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            try:
                DesignSpec.load(spec_path)
            except Exception as exc:
                model_report[case_dir.name] = {
                    "status": "invalid-spec",
                    "error": str(exc),
                    **case_meta,
                }
                continue

            try:
                result = Pipeline().run(spec_path, out / "evidence")
                evidence_path = out / "evidence" / "result.json"
                model_report[case_dir.name] = {
                    "status": "passed" if result.get("ok") else "failed",
                    "checks": result.get("checks", {}),
                    "evidence": repo_posix(evidence_path),
                    **case_meta,
                }
            except Exception as exc:
                model_report[case_dir.name] = {
                    "status": "run-error",
                    "error": str(exc),
                    **case_meta,
                }

        report["models"][model.name] = model_report
        (out_root / "matrix.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return report
