# 大赛要求对照表

> 赛事：嘉立创EDA AI 生态热身赛
> 话题：`#嘉立创EDA AI生态热身赛`

| 赛事要求 | 本仓库对应内容 | 证据 |
|---|---|---|
| 赛事期间新立项、新 GitHub 公开仓库 | 2026-12-03 初始化本地仓库，按功能拆分多次提交 | `git log --oneline` |
| 真实、连续的开发记录 | 十余个提交，覆盖脚手架、管线、PCB/DRC、ECO、报告 | `git log` |
| 中文 README | 项目介绍、架构、快速开始、验收表 | `README.md` |
| 目标验收表 | 12 项能力及证据位置 | `README.md` 验收表 |
| ≥3 个可运行测试案例 | 4 个案例：LED、555、分压、Type-C 充电 + 555 | `cases/`、`evidence/` |
| 安装步骤 | Python 3.11+、客户端 v4.1.70+、`pip install -e .` | `docs/reproduction.md` |
| 运行命令 | `python -m boardpilot run ...` | `README.md`、`docs/reproduction.md` |
| 各案例预期结果 | 每个案例的器件、网络、校核数 | `cases/*/README.md` |
| 可复现的测试记录 | `result.json`、`.net`、`_bom.csv`、PNG、Gerber、PnP、PDF、STEP | `evidence/` |
| 统一参赛话题 | README 顶部与本文 | `README.md` |
| 演示视频 | 成片已保存为 `docs/boardpilot-demo.mp4`，并随 v0.6.0 GitHub Release 公开提供下载链接 | `docs/demo-script.md`、Release 附件 |
| 多模型兼容 | `boardpilot matrix` 支持云端 API、Agent 宿主记录和本地模型回放；GLM-4-Flash 已通过云端 API 实测 3 个案例；记录模型配置、命令、请求模型、时间戳与用量字段；其余厂商待配 Key 或人工保存宿主记录 | `docs/model-matrix.md`、`evidence/matrix/glm/`、`evidence/matrix/matrix.json`、`evidence/matrix-host/README.md` |
| 实际功能与可验证价值 | 原理图 DRC、PCB DRC、Gerber/PnP/PDF、增量 ECO、约束冲突拦截 | `evidence/`、`evidence/eco/`、`docs/boardbench.md` |
| 原创性 | 代码 MIT；仅调用嘉立创EDA公开 API 与官方 CLI | `LICENSE` |

## 评委 3 分钟验证路径

```powershell
python -m unittest discover -s tests -v
python scripts/check_compliance.py
python -m boardpilot verify evidence/04_type_c_555
python scripts/benchmark.py
python scripts/build_report.py
```

打开 `report/index.html` 可看到四个案例的原理图、PCB、制造文件链接与 BoardBench 评分。

## 尚未完成（需人工）

- 赛事报名审核通过后，提交官方作品表单（GitHub 地址、Release 视频链接、完成情况、模型厂商已在 `docs/final-submission-draft.md` 准备）；
- 其余厂商云端 API Key 与第二家真实模型实测；或在 Agent 宿主中人工保存第二家模型的固定 prompt、原始回复、宿主/版本/时间和回放证据（GLM-4-Flash 已完成云端 API 实测）；
- 实物打样与上电测试；
- 后续可补自研原理图碰撞避让、PCB 布局布线和复杂芯片/高速案例。
