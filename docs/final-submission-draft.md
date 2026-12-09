# 赛事作品表单草稿

> 用途：立项审核通过后，复制以下内容到官方作品提交表单。这里只是本地草稿，不替代官方提交。

## 表单字段

| 字段 | 建议填写 |
|---|---|
| 赛道 | AI Agent 赛道（Agent / Skill / Workflow） |
| 项目名称 | BoardPilot（板舵手） |
| GitHub 公开仓库地址 | https://github.com/ztztzt6666/boardpilot |
| 项目演示视频 | https://github.com/ztztzt6666/boardpilot/releases/download/v0.6.0/boardpilot-demo.mp4 |
| 模型厂商 | 智谱 GLM-4-Flash（`glm-4-flash`，实测通过 3 个案例；早期运行记录已在证据中标注 `legacy_run`） |

## 立项目标完成情况简述

BoardPilot 是约束锁定、增量 ECO 和闭环复验的硬件设计 Agent 原型：模型规划器在矩阵中把案例说明转成受 schema 约束的 spec，确定性管线生成可编辑嘉立创 EDA 工程，覆盖器件选型、原理图、PCB、BOM、网表、Gerber、Pick&Place 和 PCB PDF。需求改版时，ECO 流程比较新旧 spec、分析影响器件和网络、提示复验 ERC/DRC/DFM，并拦截锁定器件、网络或板框变更。当前交付 4 个可运行案例：LED 串联最小链路、NE555 无稳态振荡器、电阻分压、Type-C + TP4056 + 555 呼吸灯；案例均保留结果 JSON、`.eprj3` 工程归档、原理图/PCB 截图、DRC 结果、网表、BOM 和制造文件等证据。允许改版与违规改版的 ECO 记录保存在 `evidence/eco/`。GLM-4-Flash 实测通过 3 个案例，确定性 reference 基线通过 4 个案例；BoardBench 平均分 1.00，CI 通过。

PCB 侧另有 `pcb_placement:"autocorrect"` 几何自愈：无坐标导入后把器件收进板框、分离重叠、按 DRC 反查推开或就近搬迁；板框不足时给出建议尺寸，并用独立第二轮 EDA 跑验证。宽超框、高超框、density、无连接器 density 四类场景均有 `evidence/advice-check/` 记录，报告由离线审计和 CI 复核。建议尺寸还会附一个只依赖器件包围盒的 `packing_floor` 物理下界；经验公式给出更小值时会被抬到下界并标记，避免把“下界”冒充成“可行尺寸”。

验收侧新增独立入口 `boardpilot accept`：不读取主流程写入的 `checks`/`ok`，重新读取 spec 与网表、BOM、PnP、Gerber、`.eprj3` 归档做第二遍取证，并核对 `manifest.json` 的 SHA-256 产物哈希；网表位号/连接、BOM 位号/料号、PnP 板框、Gerber 层、工程归档、spec 哈希或任一产物字节被改动，验收都会失败。四个案例的 `acceptance.json` 与 `manifest.json` 已随证据提交，并纳入 `offline_check.py` 与 CI。另有 `boardpilot repeat`：同一 spec 连续跑 N 次，记录每次校核、布线后 DRC 与导出 DRC，输出 `pass_rate/stable`，用于区分“单次通过”与“稳定通过”。

机械侧新增 `boardpilot fit`：打开 EDA 前核对板框加边距是否小于外壳内腔、安装孔是否越界或重叠、连接器禁布区方向与深度是否合法；错误同时并入 `speccheck`，避免板子画完才发现塞不进外壳。当 `autocorrect` 给出建议板框时，结果会附带 `required_inner_width_mm/height_mm` 和 `shortfall`，明确说明外壳还差多少，而不是把建议尺寸偷偷缩小。预检通过后，`mechanical.mounting_holes` 会被写成非金属化自由焊盘，并校核实际创建数量与 API 异常；`demo/mechanical/02_mounting_holes.json` 实测 4 个 M3 孔、43/43、DRC 0。

当前边界：项目聚焦低频小型原型与改版复验闭环，更复杂的硬件场景验证留待后续扩展。模型矩阵目前仅 GLM-4-Flash 有可复现实测记录；实物打样与上电验证尚未完成。复现命令、测试样例、预期结果和证据路径均见 README 与 `evidence/`。

## 参赛话题

```text
#嘉立创EDA AI生态热身赛
```

## 备注

- GitHub 仓库须在评审期间保持公开。
- 视频片尾和 README 均已保留参赛话题。
- Release 页面：https://github.com/ztztzt6666/boardpilot/releases/tag/v0.6.0
- 备用仓库文件页：https://github.com/ztztzt6666/boardpilot/blob/main/docs/boardpilot-demo.mp4
- 备用 Raw 直链：https://raw.githubusercontent.com/ztztzt6666/boardpilot/main/docs/boardpilot-demo.mp4
