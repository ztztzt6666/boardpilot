# 排障记录

这些是本次开发中真实踩过的坑与最终处理方式，按「现象 → 原因 → 处理」记录。

## 1. `createProject` 返回 `undefined`

**现象**：`命令返回 ok:true`，但工程 UUID 为空。

**原因**：

- 工程友好名重复（客户端要求唯一）；
- 工程名以数字开头或包含下划线（只允许字母、数字、中划线）。

**处理**：流水线自动追加时间戳，并把工程名规范为 `bp-<case>-<timestamp>`。

## 2. `waitForReady` 立即返回 false

**现象**：创建工程后马上调用 `waitForReady` 失败。

**原因**：`createProject` 只创建工程，不会自动打开；工程树也是异步刷新。

**处理**：

```js
await eda.dmt_Project.openProject(projectId);
await eda.dmt_Project.waitForReady(projectId, 60000);
```

## 3. Source 写入成功但网表/DRC 读不到

**原因**：Source API 是异步落盘，画布重建是另一条链路。

**处理**：

- 需要磁盘最新：`sch_SourceDocument.waitForPersistReady`；
- 需要网表/DRC 最新：`sch_Document.waitForAllDocsConsistent`。

## 4. 原理图名称不唯一

**现象**：`原理图名称不唯一: Schematic1`。

**原因**：工程里存在多个同名 `Schematic1` / `Board1`，Source API 按名称寻址时无法区分。

**处理**：

- 用 `createBoard()` 前先确认工程树；
- 或创建后按 UUID 重命名，确保名称唯一；
- 本项目每个工程只创建一个原理图，并在同一个会话内完成写入。

## 5. 电源符号直接压在引脚上导致 OVERLAPPIN

**现象**：DRC 报 `OVERLAPPIN`，同时 `CHECKFLOATPIN` 说引脚悬空。

**原因**：把 `addNetFlag` 的锚点直接放在器件引脚坐标上，符号引脚与器件引脚重叠，但并未形成可靠连接。

**处理**：改用**网络标签**（`addNetLabel`）连接引脚；电源/地只在多引脚网络的 trunk 端点放一个符号。

## 6. 网络标签重叠导致网络串线

**现象**：`PROG` 网络里多出 `R6-2`；`VBAT` 里多出 `C4-2`。

**原因**：两个器件放置过近，标签文本框重叠，标签锚点被错误吸附到相邻引脚。

**处理**：

- 器件之间至少留 80–100 mil；
- 新增**网表成员校验**：逐引脚比对 spec 与 Protel 网表，不再只查网络名；
- 案例 04 中把 R1 从 x=680 移到 x=780、R4 与 R6 拉开后修复。

## 7. PCB 自动布线 0/11 或 49 个 No Connection

**现象**：案例 04 用 1600×1200 mil 板框，自动布局/布线失败。

**原因**：18650 电池盒 + Type-C + 15 个器件放不下 40×30mm 的板；自动布局没有足够空间。

**处理**：

- 4000×3000 mil 通过（15/15 布局，11/11 布线，DRC 0）；
- 3200×2400 mil 也通过（`spec.compact.json`）；
- 2400×1800 mil 失败，说明已接近自动布线边界。

## 8. DFM 无法执行

**现象**：`pcb_Dfm.getDfmAvailability()` 返回：

```json
{ "available": false, "reason": "NOT_PRIVATE", "buildType": "unknown" }
```

**原因**：DFM 只在私有化构建可用，公开版客户端不支持。

**处理**：流水线记录 `dfmAvailability`，不伪造通过；用 Gerber 层检查 + PnP 位号/坐标检查补位。

## 9. 交互式 BOM 太大

**现象**：`getInteractiveBomFile` 生成 50 MB HTML，无法方便地放进 Git 仓库。

**处理**：不纳入仓库；只保留轻量的 BOM CSV、Gerber、PnP、PDF 与 STEP。

## 10. STEP 文件较大

**现象**：555 板 STEP 约 6 MB，充电板约 11 MB。

**处理**：作为可选产物保留；GitHub 单文件限制远高于此，可正常提交。

## 11. 多次运行留下大量测试工程

**现象**：`Documents/LCEDA-Pro/projects` 下出现很多 `BoardPilot ...` 工程。

**处理**：每次运行使用唯一友好名；证据已复制到仓库 `evidence/`，测试工程可按需在客户端删除。

## 12. PowerShell 无法捕获 `lceda-pro` stdout

**现象**：`$x = & lceda-pro --help` 为空。

**处理**：用 `| Out-String`，或改用 Python `subprocess`（本项目采用后者）。
