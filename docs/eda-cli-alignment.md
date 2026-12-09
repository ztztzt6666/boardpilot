# 与嘉立创EDA 官方 CLI 指引的对齐说明

官方仓库 `easyeda/easyeda-cli-skill`（README、SKILL.md、cli-for-ai、cli-first）是给 AI Agent 的使用手册，不是赛事评分条款。BoardPilot 本来就走「CLI + 本地 `.eprj3` 工程」路线，本文记录哪些官方建议被采纳、哪些被有意规避，以及对应代码位置。

## 采纳的建议

| 官方建议 | BoardPilot 的做法 | 位置 |
| --- | --- | --- |
| 用内置 CLI 驱动桌面客户端，不要自己拼底层协议 | 全部操作经 `lceda-pro invoke` 执行 JS，统一 JSON 信封校验 `ok` | `boardpilot/eda.py` |
| 半离线 + 本地 `.eprj3` 工程 | 每个案例创建本地工程，运行结束导出 `.eprj3` 归档进证据目录 | `boardpilot/js.py`、`boardpilot/pipeline.py` |
| 不要直接改磁盘上的 `.eprj3`（编辑器双向同步会打架） | 所有写入都走编辑器 API，磁盘文件只读不写 | `boardpilot/pipeline.py` |
| 原理图优先 Source API，写入后按需等待屏障 | 器件、导线、网络标签、网络符号均用 `SCH_Source*`；落盘前 `waitForPersistReady` | `boardpilot/js.py` |
| PCB 布线用作业模型，不阻塞 | `startAutoRouting({optimization: 2})` + `getAutoJobStatus` 轮询 + `getAutoJobLog` 取日志 | `boardpilot/js.py` |
| 器件摆放自己算，不迷信自动布局 | 默认 `startAutoLayout` 作业；`pcb_placement: "shelf"` 提供确定性货架摆放（按**本体 + 焊盘**包围盒 + 连接器留白） | `boardpilot/js.py` |
| 每条关键命令验证并保留证据 | 每步返回写入 `result.json`，离线 review 再复核产物与一致性 | `boardpilot/pipeline.py`、`boardpilot/review.py` |
| 批量改动可回滚 | 大批量写入分批；PCB 布线失败先 `clearRouting` 再重试 | `boardpilot/js.py` |

## 有意规避的部分

- **PCB Source 类仍处 alpha**：官方明确说 `PCB_Source*` 没有公开签名，要用实际调用验证，必要时回退文档层。BoardPilot 不把 alpha 接口当稳定依赖，PCB 侧统一用文档层 `PCB_PrimitiveComponent` / `PCB_Document` / `PCB_Drc`。
- **不直接生成 `.eprj3` 文件**：官方工作流 B 允许「直接生成工程文件」，但前提是编辑器不持有该工程。BoardPilot 的定位是驱动编辑器产出可复验证据，因此不做绕开编辑器的文件写入。
- **不把阻塞式 `autoRouting()` 当主路径**：它没有作业句柄，超时即丢弃已算几何；只作为旧客户端缺少作业接口时的回退。

## 由此带来的实际加固

1. **布线作业化**：每次布线都能拿到 `jobId`、状态、进度和日志尾，写进 `result.json`，评审不需要靠猜。
2. **DRC 闸门 + 一次重试**：布完立即跑 `pcb_Drc.check`。极速引擎在案例 04（Type-C 连接器带槽区）会压到禁区，此时清线换保布通率引擎重跑，复检通过才继续导出；两次结果都留痕。
3. **确定性摆放（可选）**：连接器、电池座这类带槽/带屏蔽的器件预留额外安全区，其余器件按**本体 + 焊盘**包围盒做货架排布；默认仍用自动布局，避免未验证的摆放策略污染 canonical 证据。

## 版本前提

- 作业模型接口自客户端 v4.1.79 起提供，本机实测版本为 `JLCEDA Pro 4.1.126.e878aa07`。
- 缺少 `startAutoRouting` 的旧客户端会自动回退到阻塞式 `autoRouting()`，并在证据里标记 `routeFallback`。
