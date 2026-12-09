# 大赛要求对照表

> 赛事：嘉立创EDA AI 生态热身赛
> 话题：`#嘉立创EDA AI生态热身赛`

| 赛事要求 | 本仓库对应内容 | 证据 |
|---|---|---|
| 赛事期间新立项、新 GitHub 公开仓库 | 2026-12-03 初始化本地仓库，按功能拆分多次提交 | `git log --oneline` |
| 真实、连续的开发记录 | 公开提交覆盖脚手架、管线、PCB/DRC、ECO、报告；本地离线改进在推送前保留在工作树和测试中 | `git log`、`git status` |
| 中文 README | 项目介绍、架构、快速开始、验收表 | `README.md` |
| 目标验收表 | 12 项能力及证据位置 | `README.md` 验收表 |
| ≥3 个可运行测试案例 | 4 个案例：LED、555、分压、Type-C 充电 + 555 | `cases/`、`evidence/` |
| 安装步骤 | Python 3.11+、客户端 v4.1.70+、`pip install -e .` | `docs/reproduction.md` |
| 运行命令 | `python -m boardpilot run ...` | `README.md`、`docs/reproduction.md` |
| 各案例预期结果 | 每个案例的器件、网络、校核数 | `cases/*/README.md` |
| 可复现的测试记录 | `result.json`、`feedback.json`、`repair-plan.json`、`cycle.json`、`*_eprj3.zip`、`.net`、`_bom.csv`、PNG、Gerber、PnP、PDF、STEP | `evidence/`、`evidence/eco/`、`evidence/repair/` |
| 统一参赛话题 | README 顶部与本文 | `README.md` |
| 演示视频 | 成片已保存为 `docs/boardpilot-demo.mp4`，并随 v0.6.0 GitHub Release 公开提供下载链接 | `docs/demo-script.md`、Release 附件 |
| 多模型兼容 | `boardpilot matrix` 支持云端 API、Agent 宿主记录和本地模型回放；GLM-4-Flash 已通过云端 API 实测 3 个案例；记录模型配置、命令、请求模型、时间戳与用量字段；其余厂商待配 Key 或人工保存宿主记录 | `docs/model-matrix.md`、`evidence/matrix/glm/`、`evidence/matrix/matrix.json`、`evidence/matrix-host/README.md` |
| 实际功能与可验证价值 | spec 离线预检、原理图 DRC、PCB DRC、Gerber/PnP/PDF、增量 ECO、约束冲突拦截、DRC/DFM feedback 回灌、repair 真实第二轮复验闭环、证据完整性复核、独立验收（重读产物而非信任主流程结论）、外壳/安装孔/连接器禁布区机械适配预检、安装孔实际落板与数量校核、板框建议的器件包围盒物理下界、同 spec 多次运行的通过率/DRC 波动审计 | `evidence/`、`evidence/eco/`、`evidence/repair/`、`evidence/*/acceptance.json`、`evidence/mechanical/`、`docs/mechanical.md`、`docs/autocorrect.md`、`docs/reproduction.md` |
| 原创性 | 代码 MIT；仅调用嘉立创EDA公开 API 与官方 CLI | `LICENSE` |

## 评委 3 分钟验证路径

```powershell
python -m pip install -e .
python scripts/offline_check.py
```

`offline_check.py` 不依赖 EDA 客户端，会依次运行 spec 校验、ECO 证据、四个案例 review、独立验收、合规检查、单元测试、BoardBench 和 HTML 报告构建。

打开 `report/index.html` 可看到四个案例的原理图、PCB、制造文件链接与 BoardBench 评分。

## 尚未完成（需人工）

- 官方作品表单已由用户提交；本地新增离线改进尚未推送 GitHub，远程历史以仓库 `git log` 为准；
- 补充第二家真实模型实测记录（云端 API 或 Agent 宿主回放；GLM-4-Flash 已完成云端 API 实测）；
- 实物打样与上电测试；
- 后续可扩展更复杂芯片、高速场景验证和更多模型实测记录。
