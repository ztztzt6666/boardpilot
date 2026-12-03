# 架构与设计决策

## 1. 分层

```text
spec.json                 设计意图（器件、网络、连接方式）
    │
    ▼
DesignSpec / Router       确定性几何：引脚查询、正交布线、网络标签
    │
    ▼
lceda-pro CLI             open / invoke / session
    │
    ▼
EasyEDA Pro Source API    sch_SourcePrimitiveComponent / Wire / Attribute
    │
    ▼
.eprj3 + 网表 + BOM + PNG 可编辑工程与证据
```

## 2. 为什么用 Source API 而不是画布 API

嘉立创EDA的扩展 API 有两类：

- **画布 API**（`SCH_PrimitiveComponent.create` 等）：依赖当前打开的图页，适合交互式插件；
- **Source API**（`SCH_SourcePrimitiveComponent.add` 等）：直接操作工程源数据，不依赖画布，推荐 CLI 使用。

BoardPilot 全部使用 Source API：

- 器件放置：`sch_SourcePrimitiveComponent.add`
- 引脚几何：`sch_SourcePin.getGeometry`
- 导线：`sch_SourcePrimitiveWire.add`
- 网络标签：`sch_SourcePrimitiveAttribute.addNetLabel`
- 电源/地符号：`sch_SourcePrimitiveComponent.addNetFlag`

写入后必须等待两条独立链路：

- `sch_SourceDocument.waitForPersistReady`：磁盘文件最新；
- `sch_Document.waitForAllDocsConsistent`：画布重建完成，网表/DRC 才能读到新数据。

## 3. 确定性几何，模型只做意图

BoardPilot 不让模型直接输出坐标或导线段。模型只负责：

- 需求拆解与器件选型；
- 网络连接关系（谁连谁）；
- 约束（板框、接口、成本、禁布区）。

几何由确定性路由器生成：

1. 用 `getGeometry` 读取真实引脚坐标、所在边、引脚长度；
2. 按引脚所在边生成引出线（lane），避免相邻引脚重叠；
3. 每个网络一条水平 trunk，分支垂直接入；
4. 电源/地网络放置网络符号；信号网络可用网络标签（`connectivity: "labels"`）或导线。

这样同一份 spec 在不同模型、不同运行下都能得到可复现的几何。

## 4. 两种连接方式

| 方式 | 适用 | 优点 | 缺点 |
|---|---|---|---|
| `wires` | 小规模、需要直观连线的案例 | 一眼看懂 | 网络多时容易杂乱 |
| `labels` | 多网络、多页、复杂芯片 | 干净、可扩展 | 依赖网络名一致 |

案例 01/03 使用 `wires`，案例 02 使用 `labels`，两条路径都有真实产物。

## 5. 证据链

每个案例输出：

- `result.json`：每一步的 CLI 返回值、引脚几何、路由结果、校核项；
- `.net`：Protel 网表，可独立检查网络与引脚；
- `_bom.csv`：立创 C 编号、封装、位号；
- `.png`：原理图渲染快照。

校核项是程序化断言，不依赖人工目测：

- 每个位号出现在网表中；
- 每个 ≥2 引脚的网络出现在网表中；
- 网表/BOM/PNG 均已落盘。

## 6. 约束锁与增量 ECO

`constraints.lock.json` 记录：

- 板框尺寸；
- 锁定器件（位号 → 立创 C 编号）；
- 锁定网络（网络名 → 引脚集合）；
- 外部接口（默认所有 `J*` 连接器）；
- 允许变更的器件/网络白名单。

`boardpilot eco` 比较两份 spec：

1. 计算器件/网络的新增、删除、修改；
2. 求影响面：受影响器件、网络、需要复验的 ERC/DRC/DFM；
3. 检查是否触碰锁定项；
4. 有冲突时退出码 1，可直接接入 CI。

这让「改一个电阻」不再是一次重新生成，而是一次可审计的工程变更。

## 7. 下一阶段

- **ERC/DRC**：调用 `SCH_Drc` / `PCB_Drc`，把错误结构化后回灌给 Agent 修复；
- **PCB**：`DMT_Pcb` + `PCB_Document.autoLayout/autoRouting`，输出 Gerber/坐标文件；
- **约束锁**：`constraints.lock.json` 记录板框、接口、关键网络、成本上限；
- **增量 ECO**：需求 diff → 影响面分析 → 最小改版 → 只复验受影响项；
- **多模型矩阵**：同一 spec、同一测试集，验证不同厂商模型并记录证据。
