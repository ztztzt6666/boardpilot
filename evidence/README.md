# BoardPilot 证据目录说明

本目录保存可离线复核的证据，不要求评委重新打开嘉立创EDA桌面客户端。完整复验入口是仓库根目录的：

```powershell
python scripts/offline_check.py
```

## 案例证据：`evidence/<case>/`

| 文件 | 作用 |
|---|---|
| `result.json` | 管线运行记录：spec 路径、CLI/版本、工程 UUID、器件与网络、逐项校核、产物路径、spec 预检与 SHA-256、运行错误（如有）。 |
| `review.json` | 离线验收记分卡：按分类列出通过、警告、失败项、分数和失败明细；合规检查要求该记分卡为 `pass`。 |
| `feedback.json` | DRC/DFM/制造检查问题的结构化回灌：诊断明细、影响器件/网络、summary 计数、锁定项保留要求和规划器修复提示。 |
| `*.net` | Protel 网表，供离线核对网络成员与连接关系。 |
| `*_bom.csv` | BOM 位号、器件型号和封装记录。 |
| `*_pnp.csv` | Pick&Place 坐标文件；离线复核会检查位号和板框内坐标。 |
| `*_placement.json` | 最终布局的器件本体盒原始几何；`accept` 会独立复算重叠、出界、零尺寸盒和位号完整性，不读取管线自报的 overlap 计数。旧证据没有该文件时记为 `not_checked`。 |
| `*_gerber.zip` | Gerber 制造层文件；离线复核会检查必备层是否齐全。 |
| `*_eprj3.zip` | 嘉立创EDA Pro `.eprj3` 工程归档；复核会确认归档可打开、不含绝对路径或 `..`，且工程描述 JSON 可解析。 |
| `*_schematic.png` / `*_pcb.png` / `*_pcb.pdf` | 原理图、PCB 截图和 PDF 快照，便于不打开工程时浏览。`*_pcb.pdf` 是真正的多页 PDF（位号图、BOM、装配图、钻孔图），不是“每层一个 PDF 的压缩包”。 |
| `*_3d.step` | 整板 3D 装配体导出（`Export_3D=true` 的案例才有；06 用 3D 预览 PNG 代替，避免 20 MB STEP 进仓库）。 |
| `*_pcb3d.png` | 从 EDA 的 PCB 3D 预览页轮询到非空渲染帧后截下的预览图，和 STEP 不是同一份数据。 |
| `*_order_url.txt` | 元件下单页 URL（`getComponentsOrderUrl`）。半离线模式没有实时 BOM/库存，接口返回空时该文件不存在，`result.json` 记 `orderUrlUnavailable`。 |
| `manifest.json` | 产物 SHA-256 清单，由 `run` 在 `result.json` 落盘后自动封存；`accept` 会重算并核对。 |
| `freehand/freehand.json` | 薄 harness 的计量器：计划文件的仓库相对路径与 SHA-256、每次工具调用的序号/参数摘要/状态/耗时、声明的器件与网络数、导出文件名、DRC 记录。只在跑过 `freehand run` 的案例下出现（03、06），与 `result.json` 是两条独立的路；旁边的 `*.net`/`*_bom.csv`/`*_schematic.png`/`_gerber.zip`/`_pnp.csv`/`_pcb.pdf`/`_pcb3d.png` 是同一次运行的产物，哈希记在 `freehand.json` 的 `artifacts` 里。 |

## 五个主案例

| 目录 | 器件 / 网络 | 校核 | 单次耗时 | 备注 |
|---|---|---|---|---|
| `01_led_series` | 2 / 1 | 24/24 | 35–40 s | 最小链路，用来验证整条管线 |
| `02_555_astable` | 7 / 7 | 41/41 | 36–40 s | 555 无稳态，含 PCB 布线 |
| `03_voltage_divider` | 2 / 2 | 9/9 | 18–19 s | 只到原理图，验证多网络与电源符号 |
| `04_type_c_555` | 15 / 11 | 57/57 | 45–68 s | 官方练习题，Type-C + TP4056 + 555 |
| `05_mcu_min_system` | 22 / 17 | 77/77 | 45–52 s | STM32F103C8T6 最小系统；`labels` 模式 + 25 单位标签短导线，35 个未连接引脚；不导出 STEP（18 MB 会让仓库膨胀） |

`04_compact` 是同一份 04 设计在更小输入板（`spec.compact.json`）下的复跑，57/57，用来证明“板框卡紧时也能收敛”。`autocorrect` / `autocorrect-04` 是自动修正路径的证据（分别 41/41、57/57）。

`review.json` 由 `boardpilot review --out evidence/<case>/review.json` 生成；它只复核已提交证据的完整性、一致性和校核记录，不把旧证据补写成新的 EDA 运行结果。

> Protel 网表不列出只有 1 个器件引脚的电源网络；这类网络由网络符号表示，属正常现象。

## ECO 与修复复验：`evidence/eco/`

| 文件 | 作用 |
|---|---|
| `eco-report.json` | 允许的 R2 改版示例：约束锁检查通过，记录影响器件、网络和复验项。 |
| `violation-report.json` | 锁定器件被替换的违规示例：约束锁拒绝变更，并记录冲突原因。 |
| `revision-plan.json` | 改版计划：原始需求、批准/阻断状态、影响面、复验项和后续 `verify`/`review` 命令。 |
| `repair-plan.json` | 基于 `feedback.json` 的修复复验计划：原始诊断、候选修复 spec、候选 spec 预检结果、约束影响面和第二轮独立证据目录要求。 |

`repair-plan.json` 不代表候选方案已经修复成功；第二轮必须通过独立证据目录重新运行 `run`、`verify`、`feedback` 和 `review`。

## 模型矩阵：`evidence/matrix/`

模型矩阵记录同一 spec、同一测试集下的运行命令、模型名称/版本、时间戳、用量和结果。`reference` 是确定性基线，不计入商业模型厂商；未运行或未实测的模型不会被记录为通过。

## 重复运行：`evidence/repeat/`

每个子目录是一次 `boardpilot repeat`：`repeat.json` 汇总通过率、`stable`、校核与导出 DRC 的 min/max，`run-N/` 是每轮独立证据。

| 目录 | 次数 | 结果 |
|---|---|---|
| `01_canonical` / `02_canonical` / `03_canonical` / `04_canonical` | 3 | 3/3，24/24、41/41、9/9、57/57 |
| `02_autocorrect` | 3 | 3/3，41/41，DRC 0 |
| `04_autocorrect` | 5 | 5/5，57/57，DRC 0（完整产物） |
`repeat.json` 的 `artifact_policy` 说明该目录是否精简：`full` 保留全部产物，`slim` 只留 `result.json`、`*_placement.json` 和 PCB/原理图，Gerber/STEP/PDF/`.eprj3` 在正式案例证据里各有一份。slim 的每轮用 `dropped_artifacts` 列出删掉的文件，`scripts/check_repeat.py` 会核对它们确实不存在——避免“说精简了、其实还留着一份大文件”或反过来。

## 板框建议稳定性：`evidence/advice-stability/`

同一份 `04_type_c_autocorrect.json`、同一块 2000×1500 输入板，连续两次跑 `verify_board_advice.py`：两轮首跑都是 53/57、都建议 **3600×2600**、按建议建板复跑都是 57/57 且 DRC 0。建议值取了导入时刻的本体盒（`advice.basis = as_imported_body_box`），所以不会随优化后的摆放漂移。细节与“这不证明什么”见该目录的 `README.md`。

## 边界

这些证据支持离线审计、规格一致性、产物完整性、ECO 影响面和闭环复验流程演示；它们不替代实物打样、上电测试或高速板卡信号完整性验证。

关于完整性，需要说清它证明什么、不证明什么：

- 每个目录的 `manifest.json` 记录产物的 SHA-256，`python -m boardpilot accept <dir>` 会重算并核对，同时用 `placement.json` 的原始盒子独立复算重叠/出界（不信 `remaining_overlaps` 这类计数）。`tests/test_acceptance_tamper.py` 用真实的 02 证据改坏 8 种方式，证明这一步真的会报红——包括“只改一个数字、字节数不变”。
- 但它**抓不了“改完再重跑 `write_manifest()`”**：清单是流水线自签的，没有外部锚点。因此这些哈希只证明“这些字节自某次运行后没被动过”，不证明“某次运行真的发生过”。要再强一档需要把清单哈希锚进仓库历史或外部时间戳服务，当前没有做。
