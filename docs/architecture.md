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

## 3. 模型边界与确定性几何

当前模型负责把案例说明转成受 schema 约束的 spec，包括位号、立创编号、网络关系和初始坐标建议；导线段不由模型生成。坐标还不是自动布局优化结果，后续应把放置决策从 spec 字段迁移到确定性布局服务或 EDA 官方布局能力。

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

当前四个案例以 `labels` 为主；`wires` 路径作为小规模案例的备用连接方式。

## 5. 证据链

每个案例输出：

- `result.json`：每一步的 CLI 返回值、spec 预检结果、引脚几何、路由结果、校核项；管线失败时也会写入 `error`、`error_type` 和 `duration_s`，避免失败运行不留证据；
- `.net`：Protel 网表，可独立检查网络与引脚；
- `_bom.csv`：立创 C 编号、封装、位号；
- `.png`：原理图渲染快照；
- `feedback.json`：DRC/DFM 诊断、影响对象、锁定项保留要求和规划器提示；
- `review.json`：验收记分卡，按运行记录、程序化校核、导出证据、证据完整性和模型矩阵分类；
- `manifest.json`：产物 SHA-256 清单，封存网表、BOM、PnP、Gerber、PNG、PDF、STEP、`.eprj3` 和 `feedback.json` 的字节；
- `acceptance.json`：独立验收报告，不读取主流程的 `checks`/`ok`，重新读取 spec 与网表、BOM、PnP、Gerber、`.eprj3` 归档，并核对 `manifest.json` 的产物哈希；
- `evidence/repair/`：修复闭环两轮证据（失败轮、计划、复验轮、`cycle.json` 摘要）。

校核项是程序化断言，不依赖人工目测：

- 每个位号出现在网表中；
- 每个 ≥2 引脚的网络出现在网表中；
- 网表/BOM/PNG 均已落盘；
- `.eprj3` 归档可打开、包含工程描述文件且不含 `..` 或绝对路径；
- Gerber 层完整性、PnP 位号和板框内坐标有离线记录；
- `feedback.json` 的诊断明细、影响对象和计数与 `result.json` 一致。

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

`boardpilot revise` 在 ECO 报告之外补充原始改版需求、批准/阻断状态、影响器件/网络、复验项和后续 `verify`/`review` 命令；`boardpilot review` 离线汇总运行记录、程序化校核、导出证据和可选模型矩阵记录。`scripts/offline_check.py` 把这些离线复核、合规检查、单元测试、BoardBench 和报告构建串成同一命令，供评委不重新打开 EDA 桌面客户端也能复现。

## 7. 下一阶段

- **Agent 修复闭环**：`boardpilot feedback` 把 DRC/ERC/DFM 和制造问题结构化（规则名、对象类型、聚合计数、影响对象、锁定项保留要求）；`boardpilot repair` 记录候选修复 spec、约束影响面（含布局策略变化）和第二轮独立证据复验命令；`evidence/repair/` 已真实跑通一轮「失败 → 计划 → 第二轮 EDA 复验 → 离线审计」，下一步是把规划器输出自动接回管线、并支持约束内局部重排；
- **PCB**：通过 `DMT_Pcb` 建板、`PCB_Document.importChanges` 导入变更，再用 `startAutoLayout` 作业摆放器件、`startAutoRouting({optimization: 2})` 启动作业化布线并轮询作业状态；布完立即跑 `PCB_Drc.check`，未通过则清线换保布通率引擎重试一次，两次结果与日志尾都写进 `result.json`。可选 `pcb_placement: "shelf"` 走确定性货架摆放：板子放不下时按 `margin/gap` 逐级收紧，最后回退官方自动布局，`pcb_placement_complete` 校核要求没有被跳过的器件；摆放顺序在“连通性 BFS”和“高度优先”之间按预估 HPWL 线长择优并留痕，默认仍是自动布局；
- **成本与结构约束**：当前仅在 spec/锁文件中记录板框、接口和关键约束，尚未接入供应商价格、机械结构或装配公差校验；
- **多模型矩阵**：继续用同一 spec、同一测试集补充真实厂商模型实测，未运行记录不计为通过；
- **硬件验证**：实物打样与上电测试尚未完成。
