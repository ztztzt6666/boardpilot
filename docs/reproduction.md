# 复现说明

本项目只依赖 **嘉立创EDA专业版桌面客户端** 与 Python，不需要云端服务或额外 SDK。

## 1. 环境

| 项 | 要求 |
|---|---|
| 操作系统 | Windows 10/11（CLI 桥接目前只在桌面客户端可用） |
| 嘉立创EDA专业版 | v4.1.70+；本仓库在 **v4.1.126** 验证 |
| Python | 3.11+（本仓库在 3.13 验证） |
| 网络 | 首次选型需要访问立创器件库 |

确认客户端：

```powershell
lceda-pro --help
lceda-pro doctor
```

`doctor` 返回 `connected:false` 表示当前没有打开的编辑器窗口；流水线会自行用 `open --headless true` 创建会话。

## 2. 安装与离线复验

```powershell
cd boardpilot
python -m pip install -e .
python scripts/offline_check.py
```

`offline_check.py` 不打开嘉立创EDA客户端，只复验仓库中已提交的 spec、ECO 证据、四个案例 review、独立验收、合规规则、单元测试、BoardBench 和 HTML 报告；在 Git 检出中还会比对重新生成的 ECO 报告、BoardBench 基线与已提交证据是否一致。CI 成功后会把 `report/` 作为 `boardpilot-offline-report` 制品上传。评委或新机器可以先用这一条命令确认作品可复现；重新生成工程证据才需要桌面客户端。

独立验收不读取主流程写入的 `checks`/`ok`，而是重新读取 spec 与网表、BOM、PnP、Gerber、`.eprj3` 归档：

```powershell
python -m boardpilot accept evidence/04_type_c_555
```

报告落在 `evidence/<case>/acceptance.json`；网表位号/连接、BOM 位号/料号、PnP 板框、Gerber 层、工程归档、spec 哈希或 `manifest.json` 中的任一产物字节被改动，验收都会失败。重新生成证据后，用 `python -m boardpilot manifest evidence/<case>` 重建产物清单。

如果 `lceda-pro` 不在 `PATH`，把环境变量指向本机实际安装路径：

```powershell
$env:LCEDA_PRO_EXE = "C:\Program Files\lceda-pro\lceda-pro.exe"
```

`result.json` 里的 `cli` 字段记录生成证据时的本机安装路径；离线复核不依赖该路径，换机器运行时按本机实际位置设置 `LCEDA_PRO_EXE` 即可。

## 3. 重新生成全部案例工程证据（需要 EDA 客户端）

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_all.ps1
```

或逐个运行：

```powershell
python -m boardpilot run cases/01_led_series/spec.json --evidence evidence/01_led_series
python -m boardpilot run cases/02_555_astable/spec.json --evidence evidence/02_555_astable
python -m boardpilot run cases/03_voltage_divider/spec.json --evidence evidence/03_voltage_divider
python -m boardpilot run cases/04_type_c_555/spec.json --evidence evidence/04_type_c_555
```

> 开启 `pcb_auto` 的案例会执行自动布局与自动布线，耗时明显更长；案例 02 约 4 秒完成 7 个网络布线，案例 04 约 26 秒完成 11 个网络布线（含 15 个器件布局）。

机械安装孔演示（4 个 M3 孔，非金属化自由焊盘）：

```powershell
python -m boardpilot run demo/mechanical/02_mounting_holes.json --evidence evidence/mechanical/02_mounting_holes
python -m boardpilot manifest evidence/mechanical/02_mounting_holes
python -m boardpilot accept evidence/mechanical/02_mounting_holes
```

预期 `43/43` 校核通过、`pcb_mounting_holes` 与 `pcb_mounting_holes_no_error` 为 true、导出 DRC 0，`acceptance.json` 23 项通过。

### 重复运行审计

同一个 spec 单次跑绿，不等于每次都能跑绿。用 `repeat` 连续跑 N 次，每次写独立证据目录：

```powershell
python -m boardpilot repeat cases/02_555_astable/spec.json --times 3 --slim --out evidence/repeat/02_canonical
```

报告 `repeat.json` 记录：

- `pass_rate` / `stable`：通过几次、是否全部通过；
- `artifact_policy`：`full` 保留全部产物，`slim` 只留 `result.json`、`*_placement.json` 和 PCB/原理图，删掉 Gerber/STEP/PDF/`.eprj3` 等重复大文件（这些在正式证据目录里各有一份），每个 run 的 `dropped_artifacts` 列出删了什么；
- 每次运行的 `checks`、`drc_after_route`、`drc_after_retry`、`drc_export_total`；
- `checks.min/max` 与 `drc_export_total.min/max`，直接看出运行间波动。

任何一次未通过时命令返回 1，但报告仍会落盘。仓库现在保留 6 份重复运行记录，每份 3 次：

| 目录 | spec | 结果 |
|---|---|---|
| `evidence/repeat/01_canonical` | `cases/01_led_series/spec.json` | 3/3，24/24，DRC 0 |
| `evidence/repeat/02_canonical` | `cases/02_555_astable/spec.json` | 3/3，41/41，DRC 0 |
| `evidence/repeat/03_canonical` | `cases/03_voltage_divider/spec.json` | 3/3，9/9（无 PCB） |
| `evidence/repeat/04_canonical` | `cases/04_type_c_555/spec.json` | 3/3，57/57，DRC 0 |
| `evidence/repeat/02_autocorrect` | `demo/autocorrect/02_autocorrect.json` | 3/3，41/41，DRC 0 |
| `evidence/repeat/04_autocorrect` | `demo/autocorrect/04_type_c_autocorrect.json` | 5/5，57/57，DRC 0（保留完整产物） |

`scripts/check_repeat.py` 会重新读取每个 `run-*/result.json`，核对 `passed/total/ok/drc_export_total`、`pass_rate`、`stable`，并检查 `slim` 目录里 `dropped_artifacts` 列出的文件确实不存在、`full` 目录没有谎报删除；已接入 `offline_check.py` 和 CI，手改摘要会被拦下。因此 `repeat` 的用途是量化稳定性，不是给单次结果背书。

04 这份记录不是装饰：加上第二个布线重试之前，同一份 04 autocorrect 连跑 3 次只有 2/3，第三次留下 2 个 `No Connection`。修复后才有 5/5。见 [docs/autocorrect.md](autocorrect.md#布线重试也要有第二口气)。

## 4. 预期结果

| 案例 | 校核 | 关键产物 |
|---|---|---|
| `01_led_series` | 24/24 | 2 个器件；`LED_A` 网络；原理图 + PCB + Gerber/PnP/PDF + `.eprj3` 归档 |
| `02_555_astable` | 41/41 | 7 个器件；7 个网络全部布通；PCB DRC 0 error；Gerber/PnP/PDF + `.eprj3` 归档 |
| `03_voltage_divider` | 9/9 | 2 个器件；`MID` 网络；原理图 DRC 0 error；`.eprj3` 归档 |
| `04_type_c_555` | 57/57 | 15 个器件；11 个网络；PCB 11/11 布通；DRC 0 error；Gerber/PnP/PDF + `.eprj3` 归档 |

每个案例的证据目录还会生成 `<case>_eprj3.zip`，归档文件夹化 `.eprj3` 工程；离线复核会检查归档可打开、包含工程描述文件、不含 `..` 或绝对路径，并核对 Gerber/PnP 离线检查与 `feedback.json` 诊断一致性。

运行 EDA 前可先做离线 spec 预检：

```powershell
python -m boardpilot speccheck cases/04_type_c_555/spec.json
```

预检会报告重复位号/网络、未知器件引脚、同一引脚接入多个网络、`no_connect` 与网络冲突、无效网络类型和 PCB 板框尺寸等确定性问题；错误会阻止管线继续打开 EDA 会话。

### 约束锁与 ECO

```powershell
python -m boardpilot lock cases/04_type_c_555/spec.json `
  --mutable-part R1 --mutable-part R2 `
  --mutable-net DISCH --mutable-net THR_TRIG

python -m boardpilot eco `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json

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

- `spec.eco.json`：把 R2 换成 4.7kΩ，应输出「约束全部保留」；
- `spec.violation.json`：把锁定的 U1 换掉，应以退出码 1 报「锁定器件被替换」；
- `revise` 会把原始改版需求、影响器件/网络、复验项和约束冲突写入 `evidence/eco/revision-plan.json`；
- `review` 离线复核运行记录、程序化校核、导出证据、`.eprj3` 归档完整性、Gerber/PnP 离线检查、feedback 一致性和模型矩阵记录；`--out` 可把 JSON 记分卡写入 `evidence/<case>/review.json`；未发现失败项时退出码为 0；
- `feedback` 把 DRC/DFM/制造检查问题、影响器件网络、锁定项保留要求和规划器修复提示写入 `feedback.json`；错误未解决时退出码为 1；
- `repair` 把原始诊断、候选修复 spec、候选 spec 预检结果、约束影响面和第二轮 `run/verify/feedback/review` 命令写入 `repair-plan.json`；候选方案必须在独立证据目录复验，不能覆盖原始案例证据。
- 修复闭环的完整实跑与离线审计见 [repair-cycle.md](repair-cycle.md)；已提交证据在 `evidence/repair/`，`python scripts/check_repair_cycle.py` 可在无 EDA 的机器上复核两轮结果。

### 单元测试与报告

上面的 `python scripts/offline_check.py` 已依次运行 spec 校验、ECO 证据、案例 review、合规检查、单元测试、BoardBench 和报告构建。单独排障时可分步执行：

```powershell
python -m unittest discover -s tests -v
python scripts/check_compliance.py
python scripts/run_eco_evidence.py
python scripts/build_report.py
```

报告输出到 `report/index.html`，内嵌原理图与 PCB 截图，可直接用浏览器打开。

每个案例的 `evidence/<case>/result.json` 记录了：

- CLI 可执行文件与版本；
- 工程 UUID、原理图名、图页名；
- 器件解析结果与引脚几何；
- 实际写入的导线/网络标签/电源符号；
- 导出文件是否落盘；
- 逐项校核结果；
- `review.json` 是离线验收记分卡，记录通过/警告/失败项、分数、影响分类和失败明细。

## 5. 查看工程

工程目录位于：

```text
%USERPROFILE%\Documents\LCEDA-Pro\projects\<friendly name>\
```

用嘉立创EDA专业版打开其中的 `.eprj3` 即可查看原理图。`evidence/` 中的 PNG 是同一页的导出快照。

## 6. 常见问题

| 现象 | 处理 |
|---|---|
| `createProject failed` | 工程友好名必须唯一；流水线已自动追加时间戳。若手动调用，请确保不重名。 |
| `项目名不合法` | 工程名仅支持字母、数字、中划线；流水线会自动加 `bp-` 前缀并替换下划线。 |
| `DOCUMENT_NOT_READY` | 客户端刚启动时器件库尚未就绪，等待 2 秒后重试。 |
| 网表缺少 VCC/GND | Protel 网表只列出 ≥2 个器件引脚的网络；单引脚电源网络由网络符号表示，属正常现象。 |
| 路径写入失败 | `SYS_FileSystem` 只能写工程目录；流水线把产物写到工程根目录后再复制到 `evidence/`。 |
