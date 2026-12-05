# Agent 宿主记录式模型评测（无需 API Key）

赛事规则允许通过云端 API、Agent 宿主或本地模型接入。本目录用于保存“在 Agent 宿主中运行 BoardPilot 固定 prompt”后的人工记录，再由 `boardpilot matrix` 回放并通过确定性管线校核。

## 使用方式

1. 先生成固定 prompt：

```powershell
python -m boardpilot matrix `
  --models configs/models.host.example.json `
  --cases cases/01_led_series/spec.json cases/02_555_astable/spec.json cases/03_voltage_divider/spec.json `
  --out evidence/matrix-host/work `
  --dry-run
```

2. 把每个案例 `work/<vendor>/<case>/prompt.md` 的内容复制到 Agent 宿主（例如 Doubao Work、Trae、Claude Code 等）。

3. 在宿主模型回复目录下保存：

```text
evidence/matrix-host/<vendor>/<case>/
  response.txt          # 模型原始回复，不要手工改写 JSON
  response.meta.json    # 宿主、模型显示版本、时间、预期结果、用量（若可见）
```

4. 回放记录并执行 BoardPilot 确定性校核：

```powershell
python -m boardpilot matrix `
  --models configs/models.host.example.json `
  --cases cases/01_led_series/spec.json cases/02_555_astable/spec.json cases/03_voltage_divider/spec.json `
  --out evidence/matrix-host
```

## response.meta.json 示例

```json
{
  "model": {
    "provider": "doubao-host",
    "kind": "host",
    "requested_model": "Doubao（宿主界面显示的模型名称）",
    "returned_model": "宿主界面显示的模型版本；若界面不显示版本，如实写 unknown",
    "source": "Doubao Work，本机 Agent 宿主"
  },
  "usage": null,
  "timing": {
    "started_at": "2026-12-05T00:00:00+08:00",
    "finished_at": "2026-12-05T00:01:00+08:00"
  },
  "expected": "模型输出符合 BoardPilot schema；BoardPilot 校验 spec 并编译到可复现工程证据",
  "notes": "Agent 宿主未暴露精确后端版本或 token 用量时，字段留 null，不要补写推测值。"
}
```

## 诚实边界

- `host` 记录式评测不计为云端 API 集成；提交材料中必须写明宿主、模型显示版本和记录方式。
- 如果宿主界面没有显示模型版本或 token 用量，应记录 `unknown` / `null`，不能虚构。
- 矩阵只统计实际通过确定性校核的厂商或宿主记录；缺少 `response.txt` 时状态为 `skipped`，不会伪造成通过。
