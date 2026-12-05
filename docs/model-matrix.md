# 多模型兼容矩阵

赛事规则：同一作品版本 + 同一组测试样例验证不同厂商；每家通过验证的厂商均须注明模型名称及版本，并附测试样例、预期结果和运行命令。官方允许云端 API、Agent 宿主或本地模型接入；实测通过的厂商或宿主记录越多，兼容性加分越多。

## 方法

1. 固定 BoardPilot 版本（git tag）与 spec 版本；
2. 每个厂商/宿主用其模型把案例 README 转换成 BoardPilot spec；
3. BoardPilot 校验 spec，再执行确定性几何与导出；
4. 记录模型配置、运行命令、请求模型、返回模型、时间戳、token 用量（若可得）、`result.json` 与通过项；
5. 只统计 `checks` 全部通过的厂商或宿主记录；缺少模型记录时标记 `skipped`，不伪造通过。

模型输出受 schema 约束的器件、网络和初始坐标建议；引脚几何读取、导线/标签、DRC 与制造文件由确定性引擎完成。当前坐标不是自动布局优化结果，矩阵比较的是同一约束接口下的 spec 生成与可复现编译结果。

## 运行

### 云端 API（需要 API Key）

```powershell
# 1. 复制配置并填入 API Key 环境变量
Copy-Item configs/models.example.json configs/models.json

$env:DEEPSEEK_API_KEY = "..."
$env:DASHSCOPE_API_KEY = "..."
$env:ZHIPU_API_KEY = "..."
$env:ARK_API_KEY = "..."

# 2. 跑矩阵（reference 不需要 Key，用于自检）
python -m boardpilot matrix `
  --models configs/models.json `
  --cases cases/01_led_series/spec.json cases/02_555_astable/spec.json cases/03_voltage_divider/spec.json `
  --out evidence/matrix
```

云端 API 配置格式：

```json
{
  "name": "deepseek",
  "kind": "openai",
  "base_url": "https://api.deepseek.com/v1",
  "model": "deepseek-chat",
  "api_key_env": "DEEPSEEK_API_KEY"
}
```

### Agent 宿主记录（不需要 API Key）

如果使用 Doubao Work、Trae、Claude Code 等 Agent 宿主生成模型回复，可以把固定 prompt 发给宿主，再把原始回复保存到 `evidence/matrix-host/<vendor>/<case>/response.txt`。矩阵回放该记录并执行确定性校核，配置格式：

```json
{
  "name": "doubao-host",
  "kind": "host",
  "model": "Doubao（以宿主界面显示的模型名称/版本为准）",
  "source": "Doubao Work 或其他 Agent 宿主",
  "response_root": "evidence/matrix-host/doubao-host",
  "notes": "宿主记录式评测；不调用云端 API，也不使用 API Key。"
}
```

操作步骤与 `response.meta.json` 模板见 [evidence/matrix-host/README.md](../evidence/matrix-host/README.md)。

## 当前矩阵

| 接入方式 | 模型/版本 | 案例 01 | 案例 02 | 案例 03 | 证据目录 |
|---|---|---|---|---|---|
| reference | 确定性基线 | ✅ 通过 | ✅ 通过 | ✅ 通过 | `evidence/matrix/reference/` |
| glm（云端 API） | glm-4-flash | ✅ 通过 | ✅ 通过 | ✅ 通过 | `evidence/matrix/glm/` |
| deepseek | 待配置 API Key | 未配置 Key | 未配置 Key | 未配置 Key | `evidence/matrix/deepseek/` |
| qwen | 待配置 API Key | 未配置 Key | 未配置 Key | 未配置 Key | `evidence/matrix/qwen/` |
| doubao（云端 API） | 待配置 API Key | 未配置 Key | 未配置 Key | 未配置 Key | `evidence/matrix/doubao/` |
| doubao-host（Agent 宿主记录） | 待人工保存宿主显示版本 | 待记录 | 待记录 | 待记录 | `evidence/matrix-host/doubao-host/` |

### GLM-4-Flash 实测记录（2026-12-04）

- 供应商：智谱（Zhipu / BigModel）
- 模型：`glm-4-flash`
- 环境变量：`ZHIPU_API_KEY`
- 运行命令：

```powershell
$env:ZHIPU_API_KEY = "<your-key>"
python -m boardpilot matrix --models configs/models.json `
  --cases cases/01_led_series/spec.json cases/02_555_astable/spec.json cases/03_voltage_divider/spec.json `
  --out evidence/matrix
```

结果：3/3 案例 `passed`。模型原始输出、解析后的 spec 与完整运行证据分别在
`evidence/matrix/glm/<case>/response.txt`、`spec.json`、`evidence/result.json`。

该批次为早期记录：当时未保存 API 返回模型字段和 token 用量，`matrix.json` 与
`response.meta.json` 中已将这些字段标为 `null` 并标注 `legacy_run: true`，没有虚构用量。
后续重新运行矩阵时，`boardpilot matrix` 会自动写入返回模型、用量和起止时间。

## 产物

```text
evidence/matrix/
  matrix.json                汇总结果
  <vendor>/<case>/
    prompt.md                发给模型的提示词
    response.txt             模型原始输出
    spec.json                解析后的 spec
    evidence/result.json     完整运行证据
```

## 说明

- 未配置 Key 或缺少宿主记录的模型会记录 `skipped`，不会伪造通过结果；
- 项目开发过程中使用的 AI 代码助手不计入模型矩阵；矩阵只统计收到固定测试 prompt、输出 BoardPilot spec、并通过确定性管线校核的模型记录；
- 同一厂商只计一次，换模型版本需更新配置并保留运行记录；
- Agent 宿主记录式评测必须写明宿主名称、界面显示的模型版本、捕获时间和回放命令；界面未暴露版本或用量时记录 `unknown` / `null`；
- 建议至少覆盖 DeepSeek、Qwen、GLM、Doubao、Kimi、MiniMax、Claude、GPT、Gemini 中的 3 家以上。
