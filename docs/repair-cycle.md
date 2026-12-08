# 修复闭环：从真实 DRC 失败到第二轮复验

这份文档记录 `evidence/repair/` 里跑通过的一轮修复闭环。它不是流程图，而是两次真实 EDA 运行 + 一次计划拒绝冒充修复的可审计记录。

## 场景

`demo/repair/round1_spec.json` 把 555 无稳态案例的器件按原理图坐标直接导入 PCB，显式设置 `pcb_placement: "none"`，即不做布局就布线。这是 AI Agent 很常见的漏步，后果可复现：

- `Pick&Place 器件超出板框`：7 个器件全部落在板框外；
- `No Connection`：18 处 SMD 焊盘 + 2 处 TH 焊盘未连通；
- 管线退出码 1，`pcb_route_drc_gate` 与 `pcb_drc_no_error` 两项校核失败。

`demo/repair/candidate_spec.json` 只做一件事：把布局策略改为确定性货架摆放（`shelf`，`board_margin: 150`），板框、器件、网络、位号全部保持原样。

## 三轮证据

| 阶段 | 命令 | 结果 |
|---|---|---|
| 第 1 轮失败 | `boardpilot run demo/repair/round1_spec.json --evidence evidence/repair/round1` | 35/37，真实 DRC 失败 |
| 诊断回灌 | `boardpilot feedback ... --lock demo/repair/constraints.lock.json` | `blocked`，3 条 error 诊断 |
| 修复计划 | `boardpilot repair ... --second-round evidence/repair/round2` | `needs-revalidation`，锁定项 0 冲突 |
| 第 2 轮复验 | `boardpilot run demo/repair/candidate_spec.json --evidence evidence/repair/round2` | 38/38，布线后 DRC 首轮通过 |
| 验收 | `verify` / `feedback` / `review` | 38/38、无 error、记分卡 100 |

`evidence/repair/repair-plan.json` 明确记录候选 spec 的哈希、布局变化（`none → shelf`、margin `100 → 150`）、要求复验 ERC/DRC/DFM，并把第二轮指向独立目录；它不会把候选 spec 写成“已修复”。

`evidence/repair/cycle.json` 把两轮的 spec 哈希、DRC 状态、诊断数量、校核数、记分卡得分和 CLI 版本绑在一起，供离线审计。

## 离线审计

`scripts/check_repair_cycle.py` 不打开 EDA，只读已提交证据，检查：

- 第 1 轮 `ok=false`、DRC 失败、存在 error 诊断；
- 计划状态为 `needs-revalidation`、候选哈希与文件一致、要求重跑 DRC；
- 第 2 轮 `ok=true`、运行哈希等于候选 spec、DRC 闸门通过、无器件被布局跳过、全部校核通过、记分卡 pass；
- `cycle.json` 与两轮 `result.json` 的哈希和得分一致。

该脚本已接入 `scripts/offline_check.py`，CI 与本地同一入口。

## 这轮闭环顺带修掉的问题

- 布局器以前会在板子放不下时静默跳过器件，只报 `skipped`，然后布线得到一堆 `No Connection`。现在货架布局按 `margin/gap → 更紧 → 10mil → 官方自动布局` 逐级收缩，并且 `pcb_placement_complete` 校核要求“没有被跳过的器件”。
- DRC 诊断以前会把 `errorType/obj1Type` 丢掉，退化成 `pcb-drc issue`。现在保留 `No Connection SMD Pad` 这类规则名并按“规则 + 对象类型 + 影响位号”聚合计数，规划器能直接读懂问题规模。
- `eco_report` 以前只比较器件/网络，布局策略变化不会触发 DRC/DFM 复验项；现在布局变化被视为整板变更，影响面覆盖全部器件并要求重跑 DRC/DFM。

## 局限

- 第 1 轮的失败是“漏布局”这一类确定性错误，不是复杂信号完整性/EMC 问题。
- 修复动作是布局策略级别，不是逐个器件重排；更细的“约束内局部重排”尚未实现。
- DFM 在当前非私有工程下不可用，闭环里以 warning 记录，不伪造通过。
