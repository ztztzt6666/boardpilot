# 货架布局（shelf）演示

`04_type_c_555_shelf.json` 是案例 04 的 shelf 变体：15 个器件（含 Type-C 连接器和电池座）按完整本体 + 焊盘包围盒确定性排布，连接器额外预留 400mil 环空，板边留 200mil。

```powershell
python -m boardpilot run demo/shelf/04_type_c_555_shelf.json --evidence evidence/_local/shelf04
python -m boardpilot review evidence/_local/shelf04 --matrix evidence/matrix
```

预期：53/53 校核通过，PCB DRC 0。Type-C（J1）的槽区位于连接器焊盘之间，极速布线引擎不建模槽区，首轮多半会压到 `Track/Via vs Slot Region`；闸门会清线并换保布通率引擎重试，`drcAfterRoute=false`、`drcAfterRetry=true` 两个结果都写进 `result.json`。

这不是摆放留白不足的问题：把 J1 挪到板边也一样，只要走线从焊盘穿出就仍要过槽区。可复现的收敛手段是“布线后 DRC 闸门 + 保布通率重试”，shelf 只负责把器件排成可预期、可审计的几何，而不是替布线器建模禁区。

## 摆放顺序不是拍脑袋

shelf 会在“连通性 BFS 顺序”和“高度优先顺序”之间按预估线长（各网络 HPWL 之和）择优，并记录 `placement.order`、`estimated_length` 和 `alternatives`。案例 04 上连通性顺序预估 30,023、实际布线 30,471；高度顺序预估 24,565、实际 27,665，所以最终选高度顺序。没有这个选择逻辑时按连通性硬排会把线长拉长 10% 以上。预估只用于排序比较，不替代真实布线日志。
