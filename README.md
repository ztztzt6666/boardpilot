# BoardPilot（板舵手）

![CI](https://github.com/ztztzt6666/boardpilot/actions/workflows/ci.yml/badge.svg)

> 面向嘉立创EDA专业版的「约束锁定 + 增量改版 + 闭环复验」硬件设计 Agent。
>
> 参赛话题：`#嘉立创EDA AI生态热身赛`

BoardPilot 当前验证的是「受约束设计 spec → 可编辑嘉立创EDA工程」：模型规划器在矩阵中把案例说明转成受 schema 约束的 spec，确定性引擎完成引脚读取、网络连接、DRC 复验、PCB 导入和制造文件导出；需求变更则按约束锁、最小改版和受影响项复验处理。

**项目定位**：BoardPilot 聚焦约束锁定、增量 ECO 和闭环复验，重点演示改版后如何保留设计意图、分析影响面并留下可复验证据；当前案例覆盖低频小型电路、嘉立创 EDA 工程生成和制造文件导出。

当前仓库已完成 **v0.44.0**：8 个可运行案例（最大一个是 55 器件 / 42 网络的 12 路指示灯 + 4 键控制面板，另有一个 4 层板案例），覆盖原理图、PCB、制造文件、原理图/PCB DRC、**铜层数设置与 4 层叠层导出**、约束锁/增量 ECO、DRC/DFM feedback 回灌、repair 真实第二轮复验闭环、单命令离线复验、作业模型布线 + 布线后 DRC 闸门、几何自愈布局（本体包围盒、整簇居中，含经过实跑校准、可用脚本二次验证的板框建议，以及不依赖经验系数的器件包围盒物理下界）、同一 spec 连续多次运行并记录通过率/DRC 波动的重复运行审计、机械安装孔实际落板与数量校核、独立验收与 SHA-256 产物清单、打开 EDA 前的外壳/安装孔/连接器禁布区机械适配预检和“建议板框 vs 外壳内腔”判定，以及 labels 模式下的**标签坐标预检**（器件挨太近时后端会把两个标签并成一个网络，现在在打开 EDA 之后、写工程之前就报出来）、PCB 3D 预览截图与**写入事务日志/失败回滚**（写工程前快照整个 `.eprj3`，失败后按哈希校验回滚）；板框建议复验报告已纳入离线审计；GLM-4-Flash 已实测通过 3 个案例，BoardBench 平均分 **0.99**（07 计入 1 项已声明 DRC 违规，其余 7 例 1.00）。另有一条与流水线并行的**薄 harness**：`boardpilot freehand` 只暴露 18 个工具、不给任何默认参数，由调用方自己写计划（坐标、板框、布线预算、连通方式、导出名），harness 只保留执行、DRC、审计与事务回滚，`freehand compare` 可直接与 `run` 同案对照。已知边界写在 [docs/drc-slots.md](docs/drc-slots.md)：连接器定位槽这一 DRC 类别目前无法自动清零，07 案例如实保留 1 项。演示成片（v0.44.0 剪法，约 70 秒，含配音）随仓库保存：[仓库文件页](https://github.com/ztztzt6666/boardpilot/blob/main/docs/boardpilot-demo.mp4)｜[Raw 直链](https://raw.githubusercontent.com/ztztzt6666/boardpilot/main/docs/boardpilot-demo.mp4)；v0.6.0 [Release](https://github.com/ztztzt6666/boardpilot/releases/tag/v0.6.0) 里是较早的剪辑。片尾包含复现命令、适用边界和隐私说明。

![BoardPilot 555 PCB](evidence/02_555_astable/02_555_astable_pcb.png)

**60 秒速览（不装嘉立创EDA也能验证这三件事）**

| 想确认什么 | 一条命令 | 期望看到 |
|---|---|---|
| 证据、产物清单、报告能对上 | `python scripts/offline_check.py` | `PASS`，并生成 `report/index.html` |
| 板框建议不是拍脑袋（会让人下单的数值） | `python -m unittest tests.test_js_geometry -v` | 建议数学的固定断言全绿 |
| 同一份 spec 重复跑是否稳定 | `python scripts/check_repeat.py` | 6 份记录与各自 `result.json` 一致 |

需要真实出板的部分（布局、布线、DRC、Gerber）要本机装嘉立创EDA专业版，见下方「快速开始」。

## 为什么是 BoardPilot

大多数「AI 画板」作品停在一次性生成。真实硬件设计的难点在改版：

- 需求变了，哪些网络、器件、布局不能动？
- 改完之后，电气规则、可制造性、成本、关键指标是否仍然成立？
- 换一个模型、换一个 Agent，结果还能复现吗？

BoardPilot 用 `constraints.lock.json` 记录设计意图，用确定性引擎生成几何，用嘉立创EDA自带能力做 ERC/DRC/DFM 复验，最终输出制造文件包。

## 架构

```text
自然语言 / 结构化需求
        │
        ▼
┌─────────────────────┐
│ Planner（模型无关）  │  规格拆解 · 选型 · 约束提取
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ Constraint Lock      │  板框 / 接口 / 关键网络 / 成本 / 禁布区
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ Deterministic Engine │  布局 · 布线 · 网表 · BOM
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ lceda-pro CLI / API  │  .eprj3 · ERC/DRC/DFM · Gerber
└─────────┬───────────┘
          ▼
     证据与制造包
```

## 快速开始

环境要求：

- 离线复验已提交证据：只需 Python 3.11+，不需要安装或打开嘉立创EDA客户端
- 重新生成工程证据：需要嘉立创EDA专业版桌面客户端 **v4.1.70+**（本项目在 v4.1.123 验证）和 Windows（CLI 桥接目前只在桌面客户端可用）

```powershell
# 1. 安装本项目
python -m pip install -e .

# 2. 离线复验已提交证据：不需要打开嘉立创EDA客户端
#    包含 spec 校验、ECO 证据、八个案例 review、合规检查、单元测试、BoardBench 和 HTML 报告
python scripts/offline_check.py

# 3. 如需重新生成工程证据，再确认客户端并跑案例（会打开无头编辑器会话）
lceda-pro --help
lceda-pro doctor
python -m boardpilot run cases/01_led_series/spec.json --evidence evidence/01_led_series

# 或一次跑完全部案例
powershell -ExecutionPolicy Bypass -File scripts/run_all.ps1

# 4. 薄 harness 对照：计划由调用方自己写，harness 只给工具和验收
python -m boardpilot freehand tools
python -m boardpilot freehand run examples/freehand/03_voltage_divider.plan.json
python -m boardpilot freehand compare evidence/03_voltage_divider evidence/03_voltage_divider/freehand
```

详细步骤与排障见 [docs/reproduction.md](docs/reproduction.md)。

## 打磨循环

不想靠“感觉更好了”来宣布完成，所以有一层外部视角的挑刺审计：死链、证据里的本机绝对路径、spec 改了却没重跑导致的过期证据、文档里不存在的子命令、版本号不一致、修复闭环摘要漂移。每轮修完必须全量离线复验，并把结论记账。

```powershell
python scripts/polish_audit.py
python scripts/polish_round.py --label "这一轮修了什么"
```

轮次历史见 [report/polish-log.json](report/polish-log.json)，规则与局限见 [docs/polish-loop.md](docs/polish-loop.md)。2026-12-09 另做了一次从 spec 到验收的逐模块代码审查，修复记录、独立几何复算和剩余校准风险见 [docs/code-review.md](docs/code-review.md)。

产物：

- `evidence/<case>/result.json`：每一步的 CLI 返回与校验结果；`review.json` 为离线验收记分卡，`feedback.json` 为 DRC/DFM 回灌记录。字段说明见 [evidence/README.md](evidence/README.md)
- `evidence/<case>/*_schematic.png`：原理图截图
- `evidence/<case>/*_pcb.pdf` / `*_pcb.png`：PCB 装配图
- `evidence/<case>/*.net` / `*_bom.csv`：网表与 BOM
- `evidence/<case>/*_gerber.zip` / `*_pnp.csv`：制造文件与坐标文件
- `evidence/<case>/*_3d.step`：3D 装配体（案例 02）
- `evidence/<case>/*_pcb3d.png`：直接取自 EDA 的 PCB 3D 预览渲染帧（不是装配图翻版）
- `evidence/<case>/*_order_url.txt`：元件下单页 URL；半离线模式下 `getComponentsOrderUrl` 按接口约定返回空，这时 `result.json` 会记 `orderUrlUnavailable`，不会拿本地链接冒充
- `evidence/<case>/*_eprj3.zip`：文件夹化 `.eprj3` 工程归档，可用 EasyEDA Pro 打开，或通过官方 [easyeda-viewer](https://github.com/easyeda/easyeda-viewer) 预览

## 测试案例

| 案例 | 目标 | 预期结果 | 状态 |
|---|---|---|---|
| `01_led_series` | VCC → 电阻 → LED → GND 最小链路 | 2 个器件；`LED_A` 网络；原理图 + PCB + Gerber/PnP + `.eprj3` 归档；24/24 校核 | ✅ 已通过 |
| `02_555_astable` | NE555 无稳态多谐振荡器驱动 LED | 8 个器件；7 个网络；PCB 7/7 网络布通；DRC 0 error；42/42 校核 | ✅ 已通过 |
| `03_voltage_divider` | 电阻分压，验证多网络与电源符号 | 2 个器件；`MID` 网络；DRC 0 error；9/9 校核 | ✅ 已通过 |
| `04_type_c_555` | Type-C + TP4056 + 555 呼吸灯（官方练习题） | 15 个器件；11 个网络；PCB 11/11 布通；57/57 校核 | ✅ 已通过 |
| `05_mcu_min_system` | STM32F103C8T6 最小系统：Type-C 供 5V、AMS1117-3.3、8MHz 晶振、复位/BOOT、SWD + UART 排针、去耦组 | 22 个器件；17 个网络；PCB 22/22 摆件、17/17 网络布通；DRC 0 error；77/77 校核；单次端到端 45 秒左右 | ✅ 已通过 |
| `06_sensor_node` | STM32F103C8T6 + AHT20 温湿度传感器（I2C）节点：Type-C 供电、AMS1117-3.3、晶振/复位/BOOT、SWD/UART/I2C/GPIO 排针、电源指示与去耦组 | 35 个器件；24 个网络；PCB 全部摆件、24/24 网络布通；DRC 0 error；104/104 校核；35 个器件里 8 个是电源去耦/上拉 | ✅ 已通过 |
| `07_control_panel` | Type-C 供电 + AMS1117-3.3 + STM32F103C8T6 的 12 路指示灯 / 4 键控制面板（112×76 mm） | 55 个器件；42 个网络；26 个 NC；55/55 摆件、42/42 网络布通；158/160 校核；PCB DRC **剩 1 项** Type-C 定位槽间距（0.54 mm < 1.18 mm，见 `docs/drc-slots.md`） | ⚠️ 部分通过 |
| `08_mcu_four_layer` | 与 05 同一套电路的 4 层板版本，验证铜层数设置与内层导出 | 22 个器件；17 个网络；4 铜层（`setTheNumberOfCopperLayers` 实做、`getTheNumberOfCopperLayers` 回读 4）；Gerber 含 `InnerLayer1.G1`/`InnerLayer2.G2`；DRC 0 error；77/77 校核；验收 27 pass | ✅ 已通过 |

> 赛事要求至少 3 个可运行案例，当前 8 个案例均完成「原理图 → PCB → 制造文件」链路，证据在 `evidence/`。`07` 是当前最大的案例（器件数是 `05` 的 2.5 倍、`06` 的 1.57 倍），`08` 是唯一的 4 层板案例。`07` 的残余 DRC 项没有隐藏、也没有调低规则，验收报告里就是 fail。

## 验收表

| 能力 | 验收标准 | 状态 | 证据 |
|---|---|---|---|
| CLI 会话管理 | `doctor` 连接、`open --headless`、`session close` 全链路 | ✅ | `evidence/` |
| 工程/原理图 | 新建 `.eprj3` 工程并创建、打开原理图，工程归档随证据保存 | ✅ | `*_eprj3.zip`、`result.json` |
| 器件选型 | 按立创 C 编号精确检索并放置 | ✅ | `result.json` |
| 引脚几何 | 读取真实引脚坐标，不手算坐标 | ✅ | `result.json` |
| 导线与网络 | 生成正交导线并写入网络名 | ✅ | 案例 01/03 |
| 网络标签 | 多网络场景用标签连接，避免画面杂乱 | ✅ | 案例 02/04 |
| 原理图 DRC | 0 error；warning 可解释 | ✅ | `steps.drc` |
| PCB 创建/导入 | 原理图变更导入 PCB，板框生成 | ✅ | `steps.pcb_create` |
| 铜层数 | spec 里写 `layers: 4` 就在 PCB 文档打开后真的切到 4 铜层、回读层数，并在 Gerber 里核对内层文件（`.G1`/`.G2`）；声明与实际不一致判 fail | ✅ 08 实跑（`layersSet=true`、`copperLayers=4`、`InnerLayer1.G1`/`InnerLayer2.G2`） | `steps.pcb_create`、`acceptance.json` 的 `copper_layers` |
| PCB 自动布局布线 | 布局作业 + 极速布线作业 + 布线后 DRC 闸门（失败自动清线重试） | ✅ | 案例 01/02/04 |
| 制造文件 | Gerber / Pick&Place / PCB PDF | ✅ | `evidence/` |
| PCB 3D 预览 | 打开真实 PCB 3D 预览页、轮询到非空渲染帧后按会话内截图落盘，和 STEP 同批产出 | ✅ 01/05 实跑 | `*_pcb3d.png`、`steps.pcb_export.pcb3dTab` |
| 元件下单 URL | 调 `getComponentsOrderUrl` 取下单页；半离线模式无实时 BOM/库存，接口按约定返回空，仅记录 `orderUrlUnavailable`，不伪造链接 | ⚠️ 半离线不可用 | `steps.pcb_export.orderUrl*` |
| 写入事务日志 | 写工程前快照整个 `.eprj3` 目录并逐文件哈希；成功提交时记录新增/修改/删除清单，失败按快照回滚并校验哈希一致；日志留在 `.boardpilot-txn/<id>/journal.json` | ✅ 3 例单测 + 03 实跑提交 | `boardpilot/txn.py`、`tests/test_txn.py`、`result.txn` |
| 程序化校核 | 位号/网络/产物/DRC 逐项断言 | ✅ | `checks` |
| spec 离线预检 | 重复位号/网络、未知引脚、引脚短接、no-connect 冲突、板框尺寸等一致性检查 | ✅ | `boardpilot speccheck`、`result.spec_check` |
| 网表级设计审计 | 离线检查“新手最容易漏”的电学项：电源网络去耦电容数量、晶振两端负载电容、NRST 上拉、BOOT0 下拉、Type-C CC 下拉、VBUS 储能、USB 差分引脚数；错误阻塞离线复验，警告如实列出 | ✅ | `boardpilot audit <spec>`、[docs/design-audit.md](docs/design-audit.md) |
| 证据完整性 | `.eprj3` 归档可打开、无不安全路径且项目描述 JSON 可解析；Gerber/PnP 离线检查；feedback 与 result 诊断一致 | ✅ | `boardpilot review` |
| 约束锁 | `constraints.lock.json` 锁定器件/网络/板框 | ✅ | `constraints.lock.json` |
| 增量 ECO | 差异分析、影响面、约束冲突检测、允许改版与违规改版证据 | ✅ | `boardpilot eco`、`evidence/eco/` |
| 改版计划 | 记录原始改版需求、影响器件/网络、复验项和约束冲突，生成可复核计划 | ✅ | `boardpilot revise`、`evidence/eco/revision-plan.json` |
| 验收记分卡 | 离线汇总运行记录、程序化校核、导出证据和模型矩阵记录，并固化为 `review.json` | ✅ | `boardpilot review --out evidence/<case>/review.json` |
| 独立验收 | 不读取主流程的 `checks`/`ok`，独立重读 spec、网表、BOM、PnP、Gerber、`placement.json` 本体盒和 `.eprj3` 归档重新取证，并核对 `manifest.json` 的产物字节哈希；报告写入 `acceptance.json` | ✅ | `boardpilot accept evidence/<case>`、`evidence/<case>/acceptance.json` |
| 机械适配预检 | 离线核对板框是否放得进外壳内腔、安装孔是否越界/重叠、连接器禁布区是否合法；错误并入 `speccheck` | ✅ | `boardpilot fit <spec>`、[docs/mechanical.md](docs/mechanical.md) |
| 安装孔落板 | 预检通过后把 `mechanical.mounting_holes` 写成非金属化自由焊盘，校核实际数量与 API 异常；02 演示 4 个 M3 孔、43/43、DRC 0 | ✅ | `demo/mechanical/02_mounting_holes.json`、`evidence/mechanical/02_mounting_holes/` |
| 离线复验 | 不打开 EDA 客户端即可复跑 spec 校验、案例 review、合规检查、单元测试、BoardBench 和报告 | ✅ | `python scripts/offline_check.py` |
| 布线作业与 DRC 闸门 | 极速引擎布线失败时自动清线重试，两次状态和日志都留痕 | ✅ | `steps.pcb_auto` |
| 薄 harness（freehand） | 只暴露 18 个工具、不预设顺序、无默认参数：坐标/板框/摆件与布线预算/连通方式/标签长度/**引擎序列**/导出名都由调用方给；每次调用记参数摘要与耗时，失败可中止回滚或继续收错；产物 `accept` 仍能独立重算哈希、网表与本体盒几何 | ✅ 01 实跑 17/17、01 手动摆件 17/17、03 实跑 11/11、06 实跑 17/17、06 手写坐标 18/18（35 器件，PCB DRC 0，验收 27 pass / 0 fail） | `boardpilot/freehand.py`、`docs/freehand.md`、`examples/freehand/`、`evidence/03_voltage_divider/freehand/`、`evidence/06_sensor_node/freehand/` |
| 问题回灌 | DRC/DFM 问题结构化、影响器件/网络、锁定项保留要求和规划器修复提示 | ✅ | `boardpilot feedback`、`evidence/<case>/feedback.json` |
| 修复复验计划 | 关联原始诊断与候选修复 spec，预检候选 spec 并检查约束影响面，要求第二轮独立证据复验 | ✅ | `boardpilot repair`、`evidence/repair/repair-plan.json` |
| 修复闭环实跑 | 第 1 轮真实失败（PNP 超板框 + 20 处 No Connection）→ 计划拒绝冒充修复 → 第 2 轮真实 EDA 复验 38/38、记分卡 100 | ✅ | `evidence/repair/cycle.json`、`scripts/run_repair_cycle.py` |
| 自审与打磨 | 外部视角规则审计（死链、绝对路径、过期证据、假命令、版本不一致、闭环摘要漂移），每轮全量离线复验并记账 | ✅ | `report/polish-log.json`、`docs/polish-loop.md` |
| 几何自愈布局 | `pcb_placement:"autocorrect"`：不做布局直接导入后，把器件拉回板框内、按间距分离重叠、朝板中心压实，再用布线前 DRC 反查违规器件，经单步推开、邻居让位、就近搬迁三级处理，并回读真实**本体 + 焊盘**包围盒复核；比板框还宽的器件直接点名 `oversize`，并按“器件本体包围盒 + 面积余量 + 连接器槽区余量”给出经过实跑验证的建议板框（余量按封装分类：槽区件 700、排针/按键 100、认不出封装的连接器维持 700，可用 `mechanical.connector_kinds` 覆盖；每件的判定依据写进 `connector_labels`），含 density 路径独立证据，同时用 `packing_floor` 记录不依赖经验系数的器件包围盒物理下界并防止建议值低于该下界。02 与 04 双案例实测：02 跨度收窄 8.5%、HPWL −14.6%、DRC 0 违规；04 带 Type-C/电池座，1 次搬迁（移电池座、Type-C 留板边）后重试 DRC 0 违规、57/57 通过、HPWL −7.3%，连续 5 次稳定通过 | ✅ | `demo/autocorrect/`、`evidence/autocorrect/`、`evidence/autocorrect-04/`、`evidence/advice-check/`、`docs/autocorrect.md` |
| 重复运行审计 | 同一 spec 连续跑 N 次，每次独立证据目录，汇总通过率、校核波动和导出 DRC 波动，区分“单次通过”与“稳定通过”；`--slim` 只留可复核的 result/placement/PCB 图，避免把 6 MB STEP 存三份；摘要由 `check_repeat.py` 对每份 `result.json` 复核，并核对 slim 目录确实删了所列文件 | ✅ 6 份记录、全部 3 次通过（04 autocorrect 5 次） | `boardpilot repeat <spec> --times 3 --slim`、`evidence/repeat/` |
| 多模型矩阵 | 至少 1 家真实厂商可复现运行记录 | ✅ GLM-4-Flash（3/3） | `evidence/matrix/glm/` |

### 适用边界

- 当前验证对象是低频、小型原型电路；更复杂的硬件场景留待后续扩展。
- 板框建议是**启发式**：连接器槽区高度余量、宽度余量、非连接器面积放大系数都来自本仓库真实复验记录（04 宽超框、04 高超框、04 小板 oversize、02 density），只保证在对应证据上跑通，不保证换封装/换连接器位置后仍成立；`no_growth` 时明确不给建议。`packing_floor` 只说明“物理上不可能小于这个尺寸”，不代表该尺寸能布通；二者不要混为一谈。板框建议的高度按**导入时刻的本体盒**（含位号标注）计算，所以同一份 spec 的数值只取决于“这份 spec 进了 EDA 时长什么样”，不再随优化器的摆放/旋转漂移（v0.40.4 起；此前同一 spec 曾出现 base 1900 与 2500 两种高度）；04 的 2600 是在“Type-C + 电池座按槽区算 700”且初始 2000×1500 时测得，不是普适常数。标注仍算在盒子里，要再准一档需要从 primitive 里剔掉位号文本。
- PCB 布局布线走官方 CLI 的作业模型（`startAutoRouting` + `getAutoJobStatus`），案例 04 首轮极速布线会压到 Type-C 槽区，程序会自动清线换保布通率引擎重试，两次结果都留在 `result.json`；官方 CLI 指引的对齐细节见 [docs/eda-cli-alignment.md](docs/eda-cli-alignment.md)。
- 模型矩阵目前仅 GLM-4-Flash 有可复现实测记录。
- 实物打样与上电验证尚未完成。

## 约束锁与增量 ECO

```powershell
# 生成约束锁（R1/R2 与振荡网络允许变更，其余全部锁定）
python -m boardpilot lock cases/04_type_c_555/spec.json `
  --mutable-part R1 --mutable-part R2 `
  --mutable-net DISCH --mutable-net THR_TRIG

# 比较改版，输出影响面与约束冲突
python -m boardpilot eco `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json
```

输出示例：

```text
器件: +[] -[] ~['R2']
网络: +[] -[] ~[]
影响器件: ['R2']
需要复验: ERC, DRC, DFM
[BoardPilot] 约束全部保留
```

如果把锁定的 `U1` 换掉，ECO 会以退出码 1 拒绝：

```text
约束冲突:
  - 锁定器件被替换: U1 (C504549 -> C2859604)
```

### 改版计划与验收记分卡

`revise` 不把自由文本直接编译成 PCB；模型规划器或 Agent 负责把需求转成结构化 spec，BoardPilot 负责记录改版需求、比较新旧 spec、列出影响面和复验项，并在约束被破坏时阻断：

```powershell
python -m boardpilot revise `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json `
  --request "把 R2 由 100kΩ 改为 4.7kΩ，提高 555 闪烁频率" `
  --out evidence/eco

python -m boardpilot review evidence/04_type_c_555 --matrix evidence/matrix
```

`review` 离线检查 `result.json` 中的运行记录、校核项、网表/BOM/`.eprj3` 归档、PCB 制造文件和可选模型矩阵记录；它不要求重新打开嘉立创EDA桌面客户端。

### DRC/DFM 问题回灌规划器

`feedback` 把原理图 DRC、PCB DRC、DFM 和制造检查问题整理成结构化修复提示：影响器件/网络、必须保留的锁定项、复验 ERC/DRC/DFM，以及给规划器的 spec 修复要求。BoardPilot 不直接改板；规划器或 Agent 输出修复后的完整 spec，再由管线重新校核：

```powershell
python -m boardpilot feedback evidence/04_type_c_555 `
  --lock cases/04_type_c_555/constraints.lock.json
```

输出的 `feedback.json` 可作为模型规划器输入；修复后的 spec 仍需通过 `run`、`verify` 和 `review` 复验。

`repair` 把原始 `feedback.json` 诊断、候选修复 spec、约束锁影响面和第二轮复验命令绑定成一份计划；它不会把候选 spec 当成已修复，第二轮必须写入独立证据目录：

```powershell
python -m boardpilot repair `
  --evidence evidence/04_type_c_555 `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json `
  --request "根据 feedback 形成候选改版；候选 spec 必须经过第二轮管线复验。" `
  --out evidence/eco
```

真实跑通过的一轮闭环在 `evidence/repair/`：`demo/repair/round1_spec.json` 故意不做布局直接布线，记录真实的 PNP 超板框与 20 处 No Connection；候选 spec 只切换为确定性货架布局，计划标记 `needs-revalidation`，第二轮在独立证据目录重跑并 38/38 通过。复跑入口：

```powershell
python scripts/run_repair_cycle.py
python scripts/check_repair_cycle.py   # 离线审计已提交证据
```

```powershell
# 也可手工逐步执行（与脚本相同的命令）
python -m boardpilot run demo/repair/round1_spec.json --evidence evidence/repair/round1
python -m boardpilot feedback evidence/repair/round1 --lock demo/repair/constraints.lock.json
python -m boardpilot repair --evidence evidence/repair/round1 `
  --base demo/repair/round1_spec.json --new demo/repair/candidate_spec.json `
  --lock demo/repair/constraints.lock.json --out evidence/repair `
  --second-round evidence/repair/round2
python -m boardpilot run demo/repair/candidate_spec.json --evidence evidence/repair/round2
python -m boardpilot verify evidence/repair/round2
python -m boardpilot review evidence/repair/round2 --matrix evidence/matrix `
  --out evidence/repair/round2/review.json
```

## BoardBench

内部可复现基准：校核通过率、网表逐引脚一致性、原理图/PCB DRC、制造产物完整性。当前八个案例平均分 **0.99**（07 的 1 项已声明 DRC 违规计 0.90）。

```powershell
python scripts/benchmark.py
```

方法与局限见 [docs/boardbench.md](docs/boardbench.md)。

## 多模型兼容

模型矩阵支持确定性基线、OpenAI 兼容云端 API 和 Agent 宿主记录；同一作品版本与测试集会记录运行命令、模型名称/版本、时间戳和校核结果。GLM-4-Flash 已通过云端 API 实测 3 个案例，记录格式与复现方法见 [docs/model-matrix.md](docs/model-matrix.md)。

| 接入方式 | 模型/版本 | 案例 1 | 案例 2 | 案例 3 | 证据 |
|---|---|---|---|---|---|
| reference | 确定性基线 | ✅ | ✅ | ✅ | `evidence/` |
| glm（智谱云端 API） | glm-4-flash | ✅ | ✅ | ✅ | `evidence/matrix/glm/` |

## 目录结构

```text
boardpilot/
  boardpilot/          # Python 包：CLI 封装、管线、布局布线
  cases/               # 可运行测试案例
  evidence/            # 运行证据（JSON/PNG/网表/BOM/Gerber/.eprj3 工程归档）
  configs/             # 多模型配置示例
  report/              # 自动生成的查看报告（非源码主体）
  docs/                # 架构、验收、复现说明
  scripts/             # 一键运行、合规检查、报告生成
```

## 复现说明

见 [docs/reproduction.md](docs/reproduction.md)。所有案例都只依赖嘉立创EDA专业版客户端与本仓库，不需要云端服务。遇到问题先看 [docs/troubleshooting.md](docs/troubleshooting.md)。

## 路线图

- [x] v0.1 CLI 垂直切片：建工程 → 放器件 → 连线 → 导出
- [x] v0.2 原理图 DSL 与 555 案例
- [x] v0.3 PCB 布局/布线 + ERC/DRC 闭环（案例 01/02）
- [x] v0.4 约束锁与增量 ECO（原型 + 单元测试）
- [x] v0.5 多模型矩阵（GLM-4-Flash 3/3）与 BoardBench
- [x] v0.6 Type-C + TP4056 案例 PCB
- [x] v0.7 演示视频随公开仓库保存并回填 README；官方作品表单已于 2026-12-07 提交
- [x] v0.8 离线 spec 预检、失败运行证据、spec SHA-256 复核、`.eprj3`/Gerber/PnP/feedback 完整性检查
- [x] v0.9 DRC/DFM feedback 回灌与 repair 第二轮独立复验计划
- [x] v0.10 单命令离线复验入口，CI 与本地使用同一套检查流程
- [x] v0.11 作业模型布线 + 布线后 DRC 闸门；shelf 布局与官方 CLI 指引对齐
- [x] v0.12 修复闭环真实跑通：失败证据 → 计划 → 第二轮 EDA 复验 → 离线审计
- [x] v0.13 外部视角挑刺审计 + 打磨轮次日志（死链、绝对路径、过期证据、假命令、版本漂移）
- [x] v0.14 几何自愈布局：无布局导入后自动收进板框、分离重叠，并回读真实坐标复核
- [x] v0.15 朝向板中心压实：分离后按面积回拉，案例 02 跨度宽度收窄 15%，DRC 仍为 0
- [x] v0.16 超板框器件识别：比板框还宽的电池座/长连接器不再硬推，校核直接点名 `oversize`
- [x] v0.17 布线前 DRC 引导修复：按违规焊盘反查器件定向推开，案例 04 间距违规 6 → 3，仍未通过，边界已记录
- [x] v0.18 邻居让位 + 就近搬迁：旧焊盘盒度量下 04 间距 6 → 0，重试后 DRC 0 违规、56/56；生成源码改走 `--code-file`，不再撞命令行长度上限
- [x] v0.19 搬迁代价核算：记录 HPWL 三段值与真实布线线长，02 −16.5%、04 −0.4%，并给出 +25% 的接受阈值
- [x] v0.20 证据瘦身：`export_3d:false` 让反复重跑的演示证据不再携带 6 MB STEP，两份合计 1.1 MB，记分卡仍 100
- [x] v0.21 板框建议：装不下时给出建议尺寸（旧焊盘盒度量下 2000×1500 → 3400×2200），并标明需要试跑
- [x] v0.22 建议值实跑校准：连接器槽区高度余量 +700，建议从理论下界改为已验证起点
- [x] v0.23 建议二次验证：`scripts/verify_board_advice.py` 按建议尺寸独立重跑并写 `advice-check.json`
- [x] v0.24 建议报告离线审计：CI 核对两轮摘要、哈希、候选尺寸与 verified 状态
- [x] v0.25 措辞收紧：3400×1350/700 也能通过，建议值改为“保守起点”而非“至少”
- [x] v0.26 density 路径：旧焊盘盒度量下 3400×550 → 3400×1300 复验通过；density 不再无条件加宽
- [x] v0.27 建议审计收紧：reason 与余量必须匹配，density 不许加宽/列超框件
- [x] v0.28 无解场景诚实化：建议值等于当前板框时报 `no_growth`，不再冒充已验证
- [x] v0.29 非连接器 density：按面积缺口等比放大并加 10% 余量，02 800×600 → 1100×800 实测通过
- [x] v0.30 逐级放大重试：`--max-attempts 3` 每轮 +10%，记录每级摘要，任一通过即停
- [x] v0.31 宽度余量条件化：只有连接器宽度超框才加宽，旧焊盘盒度量下 04 高超框 3400×450 → 3400×1300 通过
- [x] v0.32 独立验收：不信任主流程 checks，重读 spec 与导出产物做第二遍取证；篡改网表/BOM/PnP/Gerber/spec 均会被拦截
- [x] v0.33 产物封存：manifest.json 记录每个产物的 SHA-256，PNG/PDF/STEP 等非结构化文件被替换也会被验收拦下
- [x] v0.34 机械适配预检：板框/外壳内腔/边距/安装孔/连接器禁布区在打开 EDA 前先做几何检查
- [x] v0.35 建议板框联动外壳：建议尺寸附带 required_inner_* 与 shortfall，放不下时明确告诉外壳还差多少
- [x] v0.36 板框物理下界：从真实器件包围盒算 `packing_floor`，建议值不得低于下界，并记录面积/最大件/边距来源
- [x] v0.37 重复运行审计：同一 spec 连续跑 N 次，记录通过率与 DRC 波动，避免把单次通过说成稳定通过
- [x] v0.38 安装孔落板：`mechanical.mounting_holes` 写成非金属化自由焊盘，校核数量/异常；02 演示 4 孔、43/43、DRC 0
- [x] v0.39 本体包围盒修正：布局/重叠/物理下界改用“本体 + 焊盘”完整盒，零高度假绿不再通过；02 簇居中、04 回归 57/57；旧 3400×1300 建议低于新下界 1400，四份板框建议证据已重跑
- [x] v0.40 `auto`/`shelf` 摆放后回读完整本体盒，校核 `pcb_placement_body_box`、`pcb_placement_no_body_overlap`、缺件和出界；01/02/04 官方自动布局均 0 本体重叠，证据计数 24/41/57
- [x] v0.40.1 回读残差回灌：04 autocorrect 从 56/57 恢复到 57/57；连接器优先不搬、电池座让位，J1 留在板边；回读仍有重叠就补修两轮，修不动如实报失败；布线 DRC 失败后再多试两次，04 连续 5 次 5/5、57/57、DRC 0
- [x] v0.40.2 稳定性矩阵：4 个案例 + 2 个 autocorrect 各连续跑 3 次全部通过；`repeat --slim` 只留可复核证据，6 份记录从 63 MB 降到 7.8 MB；审计同时核对 slim 目录确实删了所列文件
- [x] v0.40.3 连接器按封装分类：Type-C/USB/DC 座/电池座/卡座 700、排针/轻触按键 100、认不出封装的连接器维持 700；`connector_labels` 记录判定依据，`mechanical.connector_kinds` 可显式覆盖并做 spec 校验；04 建议仍 3600×2600，02/04 实跑 41/41、57/57 不变
- [x] v0.43.0 薄 harness（freehand）：`run` 那条固定六步、12 个写死参数的流水线现在有对照实现——`boardpilot freehand` 只暴露 18 个工具，坐标/板框/布线预算/连通方式/标签长度/导出名全部必填，harness 不给默认值；每次调用都记参数摘要、状态与耗时，工程仍受事务快照保护，`abort` 失败即回滚、`continue` 一次收齐错误；计划可用 `{"$ref": "create_pcb.pcbUuid"}` 引用前序结果；产物落盘时同步记 SHA-256，`accept` 认 `freehand.json`，03 验收 17 pass、06（35 器件）27 pass / 0 fail / 0 not_checked（含按本体盒独立复算重叠与出界、PnP 贴装点回对本体盒、Gerber 板框尺寸与声明比对）；`freehand compare` 把同一案例的两条路放在一张表里对照（含从布局报告现算的板面利用率：包围盒跨度与本体面积各占多少）。限制如实写在 `docs/freehand.md`：摆件作业内部的压实与间距算法还没拆成更细的工具，`engine_plan` 之外没有别的隐含顺序
- [x] v0.42.0 第六个案例 + 3D 预览 + 写入事务：AHT20 传感器节点 35 器件 / 24 网络，104/104、DRC 0；PCB 导出同批产出 3D 预览截图（轮询到非空渲染帧才落盘）；`getComponentsOrderUrl` 半离线返回空时只记 `orderUrlUnavailable`；新增目录级写入事务（快照 + 逐文件哈希 + 提交 diff + 失败回滚校验），并把路由重试改成“等 DRC 稳定 + 重试失败就恢复上一次可用的快线路由”
- [x] v0.41.0 第五个案例 + 标签坐标预检：STM32F103C8T6 最小系统 22 器件 / 17 网络，77/77、DRC 0、单次约 45 秒；`labels` 模式在写任何图元之前先按引脚朝向算标签锚点（标签↔标签 45、标签↔未连接叉 25），冲突直接报错而不是写到一半被后端拒绝；每条标签配 25 单位短导线，解决“相邻引脚标签被并成一个网络”；`run` 自己写 `feedback.json` 并封 `manifest.json`，跑完即可 `accept`；PCB PDF 从“每层一个 PDF 的压缩包”改为真多页 PDF；五个案例重新实跑 24/42/9/57/77
- [x] v0.40.5 验收可篡改测试：新增 `tests/test_acceptance_tamper.py`，拿真实 02 证据用 8 种方式改坏（缩盒、等字节改数字、注入 result 字段、删/换 PNG、改 spec、伪造 `remaining_overlaps=0`），要求独立验收全部报红；同时把“清单自签、重签即失效”的信任边界写进 `evidence/README.md` 和 code-review
- [x] v0.40.4 建议值可复验：板框建议抽成纯函数 `bpPlanAdvice`，改用**导入时刻**的器件包围盒计算，不再随优化后的摆放漂移（此前同一 spec 出现过 base 1900 / 2500 两种高度）；同一 2000×1500 输入连续两次实跑都给出 3600×2600，按建议尺寸再跑一次 57/57、DRC 0；建议数学补 Node 断言（含变异验证：改 1.1 系数、100 取整、宽度余量条件、默认值都会被用例抓到）；修掉“边距吃掉整块板”时 `usable` 被夹到 1、建议爆到 53 万 mil 的退化分支；改完四个案例全部重跑：01 24/24、02 41/41、03 9/9、04 57/57，04 autocorrect 57/57 且 `remaining_overlaps=0`
- [ ] v1.0 打样验证与上电视频

## 参赛材料

- GitHub 仓库：https://github.com/ztztzt6666/boardpilot
- 演示视频：[仓库文件](https://github.com/ztztzt6666/boardpilot/blob/main/docs/boardpilot-demo.mp4)｜[Raw 直链](https://raw.githubusercontent.com/ztztzt6666/boardpilot/main/docs/boardpilot-demo.mp4)（约 70 秒；片尾含复现命令与限制说明）；v0.6.0 Release 内为较早剪辑
- 验收范围与证据边界直接写在 README 的「验收表」和 `evidence/README.md` 里，复现步骤见 `docs/reproduction.md`。

## 许可

MIT

















