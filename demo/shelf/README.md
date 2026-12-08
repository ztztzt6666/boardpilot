# 货架布局（shelf）演示

`04_type_c_555_shelf.json` 是案例 04 的 shelf 变体：15 个器件（含 Type-C 连接器和电池座）按焊盘包围盒确定性排布，连接器额外预留 400mil 环空，板边留 200mil。

```powershell
python -m boardpilot run demo/shelf/04_type_c_555_shelf.json --evidence evidence/_local/shelf04
python -m boardpilot review evidence/_local/shelf04 --matrix evidence/matrix
```

预期：53/53 校核通过，PCB DRC 0。Type-C（J1）的槽区位于连接器焊盘之间，极速布线引擎不建模槽区，首轮多半会压到 `Track/Via vs Slot Region`；闸门会清线并换保布通率引擎重试，`drcAfterRoute=false`、`drcAfterRetry=true` 两个结果都写进 `result.json`。

这不是摆放留白不足的问题：把 J1 挪到板边也一样，只要走线从焊盘穿出就仍要过槽区。可复现的收敛手段是“布线后 DRC 闸门 + 保布通率重试”，shelf 只负责把器件排成可预期、可审计的几何，而不是替布线器建模禁区。
