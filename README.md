# BoardPilot（板舵手）

> 面向嘉立创EDA专业版的「约束锁定 + 增量改版 + 闭环复验」硬件设计 Agent。
>
> 参赛话题：`#嘉立创EDA AI生态热身赛`

BoardPilot 把自然语言产品构想编译成可编辑的嘉立创EDA工程：选型、原理图、PCB、BOM 与制造文件，并把每次需求变更当成一次可验证的工程设计提交——锁定约束、最小改版、只复验受影响项。

当前仓库是 **v0.1 垂直切片**：先打通「CLI 驱动 → 建工程 → 放器件 → 连线 → 导出网表/BOM/截图」的真实链路，再逐步补齐 PCB、ERC/DRC、增量 ECO 与多模型矩阵。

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

# 或一次跑完三个案例
powershell -ExecutionPolicy Bypass -File scripts/run_all.ps1
```

详细步骤与排障见 [docs/reproduction.md](docs/reproduction.md)。

产物：

- `evidence/<case>/result.json`：每一步的 CLI 返回与校验结果
- `evidence/<case>/*.png`：原理图截图
- `evidence/<case>/*.net` / `*_bom.csv`：网表与 BOM
- 工程目录：`%USERPROFILE%\Documents\LCEDA-Pro\projects\<工程名>\`

## 测试案例

| 案例 | 目标 | 预期结果 | 状态 |
|---|---|---|---|
| `01_led_series` | VCC → 电阻 → LED → GND 最小链路 | 2 个器件；`LED_A` 网络；网表/BOM/PNG 落盘；校核 6/6 | ✅ 已通过 |
| `02_555_astable` | NE555 无稳态多谐振荡器驱动 LED（网络标签连接） | 7 个器件；7 个网络；校核 17/17 | ✅ 已通过 |
| `03_voltage_divider` | 电阻分压，验证多网络与电源符号 | 2 个器件；`MID` 网络；校核 6/6 | ✅ 已通过 |
| `04_type_c_555` | Type-C + TP4056 + 555 呼吸灯（官方练习题） | 待实现 | ⏳ 计划中 |

> 赛事要求至少 3 个可运行案例，当前 3 个案例均已真实跑通，证据在 `evidence/`。

## 验收表

| 能力 | 验收标准 | 状态 | 证据 |
|---|---|---|---|
| CLI 会话管理 | `doctor` 连接、`open --headless`、`session close` 全链路 | ✅ | `evidence/` |
| 工程/原理图 | 新建 `.eprj3` 工程并创建、打开原理图 | ✅ | `result.json` |
| 器件选型 | 按立创 C 编号精确检索并放置 | ✅ | `result.json` |
| 引脚几何 | 读取真实引脚坐标，不手算坐标 | ✅ | `result.json` |
| 导线与网络 | 生成正交导线并写入网络名 | ✅ | 案例 01/03 |
| 网络标签 | 多网络场景用标签连接，避免画面杂乱 | ✅ | 案例 02 |
| 导出 | 网表 / BOM / PNG 落盘且文件存在 | ✅ | `evidence/` |
| 程序化校核 | 位号/网络/产物逐项断言 | ✅ | `checks` |
| ERC/DRC | 0 error 或列出可解释的 warning | ⏳ | — |
| PCB 布局/布线 | 自动布局 + 自动布线 + DRC 通过 | ⏳ | — |
| 增量 ECO | 约束锁定、影响面分析、最小改版 | ⏳ | — |
| 多模型矩阵 | ≥3 家厂商可复现运行记录 | ⏳ | — |

### 当前限制

- 尚未接入 ERC/DRC、PCB 自动布局布线与 Gerber 导出；
- 555 案例使用网络标签连接，尚未做美观的走线优化；
- 尚未实现 Type-C + TP4056 充电部分（案例 04）；
- 多模型矩阵尚未开始，示例命令与矩阵模板见 `docs/model-matrix.md`。

## 多模型兼容

规划中的适配层：同一作品版本 + 同一测试集，分别验证模型厂商，记录运行命令、模型版本与结果。每家厂商只计一次。

| 厂商 | 模型/版本 | 案例 1 | 案例 2 | 案例 3 | 证据 |
|---|---|---|---|---|---|
| （待填） | — | — | — | — | — |

## 目录结构

```text
boardpilot/
  boardpilot/          # Python 包：CLI 封装、管线、布局布线
  cases/               # 可运行测试案例
  evidence/            # 运行证据（JSON/PNG/网表/BOM）
  docs/                # 架构、验收、复现说明
  scripts/             # 一键运行脚本
```

## 复现说明

见 [docs/reproduction.md](docs/reproduction.md)。所有案例都只依赖嘉立创EDA专业版客户端与本仓库，不需要云端服务。

## 路线图

- [x] v0.1 CLI 垂直切片：建工程 → 放器件 → 连线 → 导出
- [ ] v0.2 原理图 DSL 与 555 案例
- [ ] v0.3 PCB 布局/布线 + ERC/DRC 闭环
- [ ] v0.4 约束锁与增量 ECO
- [ ] v0.5 多模型矩阵与 BoardBench
- [ ] v1.0 打样验证与演示视频

## 参赛材料

提交步骤与待办见 [docs/submission-checklist.md](docs/submission-checklist.md)。

## 许可

MIT
