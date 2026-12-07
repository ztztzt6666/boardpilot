# 演示视频脚本（3–4 分钟）

> 赛事要求：说明目标用户、使用场景、真实输入/操作/可核验结果、条件变化或异常处理、已实现功能与限制、复现方法。

## 0:00–0:30 问题

- 硬件设计不是「一次生成」，而是「不断改版」。
- 改一个器件，哪些网络、布局、成本约束不能动？改完怎么证明没改坏？
- BoardPilot：约束锁定 + 增量改版 + 闭环复验。

## 0:30–1:10 真实输入

画面：终端。

```powershell
python -m boardpilot doctor
python -m boardpilot speccheck cases/02_555_astable/spec.json
python -m boardpilot run cases/02_555_astable/spec.json --evidence evidence/02_555_astable
```

解说：

- 演示主线不是“AI 自动画复杂 PCB”，而是“受约束设计改版后如何保留意图并复验”；
- 基线输入是一份设计 spec：器件、网络、连接方式、板框和锁定约束；
- 器件全部来自立创库，按 C 编号精确检索；引脚几何从 `getGeometry` 读取。

## 1:10–2:00 可核验结果

画面：打开 `evidence/02_555_astable/result.json`，滚动展示：

- `projectId`、`schematicName`、`pageName`；
- `pins`：每个引脚的真实坐标与所在边；
- `checks`：25/25 通过（含原理图 DRC、PCB DRC、Gerber、坐标文件）。

画面：打开 `02_555_astable_schematic.png`，指出 NE555、R1/R2/C1（振荡）、R3/LED（输出）、VCC/GND。

画面：打开 `02_555_astable_pcb.png`，展示自动布局后的 PCB、板框与走线；再打开 `02_555_astable_gerber.zip` 与 `_pnp.csv`，说明已经是可送厂文件。

画面：打开 `02_555_astable.net`，展示 7 个网络与引脚对应关系。

## 2:00–2:40 增量 ECO 与约束锁

画面：终端执行：

```powershell
python -m boardpilot lock cases/04_type_c_555/spec.json `
  --mutable-part R1 --mutable-part R2 `
  --mutable-net DISCH --mutable-net THR_TRIG

python -m boardpilot eco `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json
```

解说：

- 只允许 R1/R2 与振荡网络变化，其余 15 个器件、11 个网络、板框全部锁定；
- 把 R2 从 100kΩ 改成 4.7kΩ，频率从 0.69Hz 提升到约 7.4Hz；
- ECO 输出只影响 R2，并提示需要复验 ERC/DRC/DFM；
- 允许改版和违规改版的 JSON 证据分别保存在 `evidence/eco/eco-report.json` 与 `evidence/eco/violation-report.json`。

再执行反例：

```powershell
python -m boardpilot eco `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.violation.json `
  --lock cases/04_type_c_555/constraints.lock.json
```

退出码 1，提示「锁定器件被替换: U1」。

再执行改版计划和离线验收记分卡：

```powershell
python -m boardpilot revise `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json `
  --request "把 R2 由 100kΩ 改为 4.7kΩ，提高 555 闪烁频率" `
  --out evidence/eco

python -m boardpilot review evidence/04_type_c_555 --matrix evidence/matrix

python -m boardpilot feedback evidence/04_type_c_555 `
  --lock cases/04_type_c_555/constraints.lock.json

python -m boardpilot repair `
  --evidence evidence/04_type_c_555 `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json `
  --request "根据 feedback 形成候选改版；候选 spec 必须经过第二轮管线复验。" `
  --out evidence/eco
```

画面：打开 `evidence/eco/revision-plan.json`，指出原始需求、影响器件 R2、需要复验的 ERC/DRC/DFM；再展示 review 记分卡中运行记录、校核项、导出证据、`.eprj3` 归档完整性、Gerber/PnP 离线检查和模型矩阵均无失败项；打开 `feedback.json`，说明 DRC/DFM 问题会被结构化并附上锁定项保留要求；最后打开 `repair-plan.json`，说明候选修复 spec 只生成复验计划，第二轮必须写入独立证据目录并重新跑管线。

异常处理：

- 若 spec 存在重复位号、未知引脚、引脚短接或 no-connect 冲突，`speccheck` 会在打开 EDA 前阻断；
- 若器件库冷启动返回 `DOCUMENT_NOT_READY` 或管线中途失败，错误会写入 `result.json`，记录错误类型、错误信息和耗时；
- 若工程重名，自动追加时间戳，避免覆盖。

## 2:40–3:20 实现与限制

- 架构：spec → 确定性路由器 → Source API → `.eprj3` + 网表/BOM/PNG；
- 已实现：spec 离线预检、建工程、选型、放置、引脚几何、导线/网络标签、原理图 DRC、PCB 自动布局/布线、PCB DRC、Gerber/PnP/PDF、约束锁、增量 ECO、feedback 回灌、repair 复验计划和证据完整性复核；
- 边界：当前聚焦低频小型原型与改版复验闭环，更复杂的硬件场景验证留待后续扩展；实物打样尚未完成。

## 3:20–3:40 复现

```powershell
python -m pip install -e .
powershell -ExecutionPolicy Bypass -File scripts/run_all.ps1
```

结尾字幕：`#嘉立创EDA AI生态热身赛` + GitHub 仓库地址。

## 录制提示

- 分辨率 1920×1080，终端字号 ≥16；
- 先跑一遍预热，避免器件库冷启动；
- 视频简介保留话题 `#嘉立创EDA AI生态热身赛`。
