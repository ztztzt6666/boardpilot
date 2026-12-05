# BoardPilot（板舵手）

> 面向嘉立创EDA专业版的「约束锁定 + 增量改版 + 闭环复验」硬件设计 Agent。
>
> 参赛话题：`#嘉立创EDA AI生态热身赛`

BoardPilot 当前验证的是「受约束设计 spec → 可编辑嘉立创EDA工程」：模型规划器在矩阵中把案例说明转成受 schema 约束的 spec，确定性引擎完成引脚读取、网络连接、DRC 复验、PCB 导入和制造文件导出；需求变更则按约束锁、最小改版和受影响项复验处理。

**项目定位**：BoardPilot 是约束锁定、增量 ECO 和闭环复验的硬件设计 Agent 原型，重点演示“改版后哪些约束不能动、影响哪些器件和网络、需要复验什么”。它不是自研 PCB 布局布线器，也不处理显卡/主板级高速板卡所需的叠层、阻抗、差分对、长度匹配和 BGA 扇出。

当前仓库已完成 **v0.6**：4 个可运行案例，覆盖原理图、PCB、制造文件、原理图/PCB DRC、约束锁/增量 ECO；GLM-4-Flash 已实测通过 3 个案例，BoardBench 平均分 1.00。演示成片已随公开仓库和 v0.6.0 Release 保存：[Release 页面](https://github.com/ztztzt6666/boardpilot/releases/tag/v0.6.0)｜[MP4 下载](https://github.com/ztztzt6666/boardpilot/releases/download/v0.6.0/boardpilot-demo.mp4)｜[仓库文件页](https://github.com/ztztzt6666/boardpilot/blob/main/docs/boardpilot-demo.mp4)，片尾包含复现命令、当前限制和隐私说明。

![BoardPilot 555 PCB](evidence/02_555_astable/02_555_astable_pcb.png)

## 为什么是 BoardPilot

大多数「AI 画板」作品停在一次性生成。真实硬件设计的难点在改版：

- 需求变了，哪些网络、器件、布局不能动？
- 改完之后，电气规则、可制造性、成本、关键指标是否仍然成立？
- 换一个模型、换一个 Agent，结果还能复现吗？

BoardPilot 用 `constraints.lock.json` 记录设计意图，用确定性引擎生成几何，用嘉立创EDA自带能力做 ERC/DRC/DFM 复验，最终输出可打样的制造包。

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

- 嘉立创EDA专业版桌面客户端 **v4.1.70+**（本项目在 v4.1.123 验证）
- Python 3.11+
- Windows（CLI 桥接目前只在桌面客户端可用）

```powershell
# 1. 确认客户端与 CLI
lceda-pro --help
lceda-pro doctor

# 2. 安装本项目
python -m pip install -e .

# 3. 跑一个案例（会打开无头编辑器会话）
python -m boardpilot run cases/01_led_series/spec.json --evidence evidence/01_led_series

# 或一次跑完全部案例
powershell -ExecutionPolicy Bypass -File scripts/run_all.ps1

# 生成可展示的 HTML 报告
python scripts/build_report.py
```

详细步骤与排障见 [docs/reproduction.md](docs/reproduction.md)。

产物：

- `evidence/<case>/result.json`：每一步的 CLI 返回与校验结果
- `evidence/<case>/*_schematic.png`：原理图截图
- `evidence/<case>/*_pcb.pdf` / `*_pcb.png`：PCB 装配图
- `evidence/<case>/*.net` / `*_bom.csv`：网表与 BOM
- `evidence/<case>/*_gerber.zip` / `*_pnp.csv`：制造文件与坐标文件
- `evidence/<case>/*_3d.step`：3D 装配体（案例 02）
- 工程目录：`%USERPROFILE%\Documents\LCEDA-Pro\projects\<工程名>\`

## 测试案例

| 案例 | 目标 | 预期结果 | 状态 |
|---|---|---|---|
| `01_led_series` | VCC → 电阻 → LED → GND 最小链路 | 2 个器件；`LED_A` 网络；原理图 + PCB + Gerber/PnP；17/17 校核 | ✅ 已通过 |
| `02_555_astable` | NE555 无稳态多谐振荡器驱动 LED | 7 个器件；7 个网络；PCB 7/7 网络布通；DRC 0 error；34/34 校核 | ✅ 已通过 |
| `03_voltage_divider` | 电阻分压，验证多网络与电源符号 | 2 个器件；`MID` 网络；DRC 0 error；8/8 校核 | ✅ 已通过 |
| `04_type_c_555` | Type-C + TP4056 + 555 呼吸灯（官方练习题） | 15 个器件；11 个网络；PCB 11/11 布通；50/50 校核 | ✅ 已通过 |

> 赛事要求至少 3 个可运行案例，当前 4 个案例均完成「原理图 → PCB → 制造文件」链路，证据在 `evidence/`。

## 验收表

| 能力 | 验收标准 | 状态 | 证据 |
|---|---|---|---|
| CLI 会话管理 | `doctor` 连接、`open --headless`、`session close` 全链路 | ✅ | `evidence/` |
| 工程/原理图 | 新建 `.eprj3` 工程并创建、打开原理图 | ✅ | `result.json` |
| 器件选型 | 按立创 C 编号精确检索并放置 | ✅ | `result.json` |
| 引脚几何 | 读取真实引脚坐标，不手算坐标 | ✅ | `result.json` |
| 导线与网络 | 生成正交导线并写入网络名 | ✅ | 案例 01/03 |
| 网络标签 | 多网络场景用标签连接，避免画面杂乱 | ✅ | 案例 02/04 |
| 原理图 DRC | 0 error；warning 可解释 | ✅ | `steps.drc` |
| PCB 创建/导入 | 原理图变更导入 PCB，板框生成 | ✅ | `steps.pcb_create` |
| PCB 自动布局布线 | 自动布局 + 自动布线 + DRC 0 error | ✅ | 案例 01/02/04 |
| 制造文件 | Gerber / Pick&Place / PCB PDF | ✅ | `evidence/` |
| 程序化校核 | 位号/网络/产物/DRC 逐项断言 | ✅ | `checks` |
| 约束锁 | `constraints.lock.json` 锁定器件/网络/板框 | ✅ | `constraints.lock.json` |
| 增量 ECO | 差异分析、影响面、约束冲突检测、允许改版与违规改版证据 | ✅ | `boardpilot eco`、`evidence/eco/` |
| 多模型矩阵 | 至少 1 家真实厂商可复现运行记录 | ✅ GLM-4-Flash（3/3） | `evidence/matrix/glm/` |

### 当前限制

- 案例 04 的 PCB 板框较大，元件集中在局部区域，布局紧凑度还可优化；
- DFM 检查在公开版客户端不可用，流水线会探测 `getDfmAvailability()` 并记录；
- 多模型矩阵已实测 GLM-4-Flash，DeepSeek / Qwen / Doubao 待配置 API Key；
- 演示视频已随公开仓库提供 GitHub Release 附件和 MP4 下载链接，未额外注册第三方视频平台；最终赛事表单链接待立项审核通过后回填；
- 实物打样与上电验证尚未完成；
- 坐标和旋转来自 spec 字段，当前没有自由空间自动布局器；模型输出的是受 schema 约束的坐标建议，不是成熟布局规划结果；
- 当前四个案例均使用网络标签；导线总线 Router 只是小规模 fallback，尚无障碍物避让和总线碰撞检测；
- PCB 布局与布线委托嘉立创EDA官方 `autoLayout` / `autoRouting`，本项目尚未自研 PCB 布局布线算法；
- 验证案例都是低频、小型电路，未覆盖高速信号、多电源域、BGA/STM32 等复杂硬件场景；
- EDA 桥接执行本地固定 JS 片段，业务参数通过 JSON 传入，模型不直接生成 JS；但 CLI 桥接仍继承桌面客户端在本机的相应权限。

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

## BoardBench

内部可复现基准：校核通过率、网表逐引脚一致性、原理图/PCB DRC、制造产物完整性。当前四个案例平均分 **1.00**。

```powershell
python scripts/benchmark.py
```

方法与局限见 [docs/boardbench.md](docs/boardbench.md)。

## 多模型兼容

模型矩阵支持三种记录方式：`reference` 确定性基线、OpenAI 兼容云端 API、以及 `host` Agent 宿主记录。同一作品版本 + 同一测试集，记录运行命令、请求模型、返回模型、时间戳、用量（若可得）与结果。GLM-4-Flash 已通过云端 API 实测 3 个案例；早期 GLM 记录未捕获 API 返回模型和 token 用量，已在矩阵证据中标注 `legacy_run`，不虚构用量。

| 接入方式 | 模型/版本 | 案例 1 | 案例 2 | 案例 3 | 证据 |
|---|---|---|---|---|---|
| reference | 确定性基线 | ✅ | ✅ | ✅ | `evidence/` |
| glm（智谱云端 API） | glm-4-flash | ✅ | ✅ | ✅ | `evidence/matrix/glm/` |
| deepseek / qwen / doubao（云端 API） | 待配置 API Key | — | — | — | `evidence/matrix/` |
| Agent 宿主记录 | 待人工保存宿主显示版本 | — | — | — | `evidence/matrix-host/` |

Agent 宿主记录方式不需要 API Key：把固定 prompt 发给 Doubao Work 等宿主，再把原始回复和宿主/版本/时间保存到本地证据，矩阵回放并执行确定性校核。运行方法见 [docs/model-matrix.md](docs/model-matrix.md)。未配置 Key 或缺少宿主记录的模型会记录 `skipped`，不会伪造通过。

## 目录结构

```text
boardpilot/
  boardpilot/          # Python 包：CLI 封装、管线、布局布线
  cases/               # 可运行测试案例
  evidence/            # 运行证据（JSON/PNG/网表/BOM/Gerber）
  configs/             # 多模型配置示例
  report/              # 自动生成的 HTML 报告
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
- [x] v0.7 演示视频随公开仓库保存并回填 README；最终作品提交待立项审核通过后在赛事表单填写
- [ ] v1.0 打样验证与上电视频

## 参赛材料

- GitHub 仓库：https://github.com/ztztzt6666/boardpilot
- 演示视频：[Release 页面](https://github.com/ztztzt6666/boardpilot/releases/tag/v0.6.0)｜[MP4 下载](https://github.com/ztztzt6666/boardpilot/releases/download/v0.6.0/boardpilot-demo.mp4)（公开仓库附件；片尾含参赛话题、复现命令与限制说明）
- 提交步骤与待办见 [docs/submission-checklist.md](docs/submission-checklist.md)，赛事要求逐项对照见 [docs/contest-mapping.md](docs/contest-mapping.md)，阶段性成果见 [docs/morning-report.md](docs/morning-report.md)。

## 许可

MIT
