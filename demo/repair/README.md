# 修复闭环演示（repair demo）

这一组 spec 用于复现“真实 DRC/制造失败 → 诊断回灌 → 候选修复 spec → 第二轮独立复验”的闭环，不参与 4 个 canonical 案例的基准计分。

- `round1_spec.json`：555 案例 + `pcb_placement: "none"`。器件按原理图坐标直接导入，不做布局就布线，产生真实的 PNP 超板框与 No Connection 诊断。
- `candidate_spec.json`：只把布局策略改为 `shelf`、`board_margin` 调到 150，其余设计意图不变。
- `constraints.lock.json`：由 `boardpilot lock round1_spec.json` 生成，锁定 7 个器件、7 条网络和 1200×900 板框。

复跑：

```powershell
python scripts/run_repair_cycle.py     # 需要 JLCEDA Pro 桌面 CLI
python scripts/check_repair_cycle.py   # 只读已提交证据
```

证据在 `evidence/repair/`，说明见 `docs/repair-cycle.md`。
