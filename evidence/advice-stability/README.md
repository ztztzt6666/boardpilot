# 板框建议的稳定性证据（v0.40.4）

同一份 spec、同一块输入板，连续跑两次 `verify_board_advice.py`，比较建议值是否一致。

```
python scripts/verify_board_advice.py \
  --spec demo/autocorrect/04_type_c_autocorrect.json \
  --set-board 2000 1500 --max-attempts 1 --out <dir>
```

| 轮次 | 目录 | 2000×1500 首跑通过 | 建议尺寸 | driver | 按建议建板复跑 |
|---|---|---|---|---|---|
| 1 | `run-1/advice-check.json` | 53/57（`pcb_placement_no_oversize`、`pcb_placement_inside_board`、`pcb_route_drc_gate`、`pcb_drc_no_error` 失败） | **3600×2600**（base 3400×1900 + 槽区余量 200/700） | slot | 57/57、DRC 0 |
| 2 | `run-2/advice-check.json` | 53/57（同上四项） | **3600×2600**（同值） | slot | 57/57、DRC 0 |

两轮的首跑失败项完全相同、建议值完全相同，说明建议不再随“优化器这次把器件拖到哪”漂移。
`advice.basis = as_imported_body_box` 标明计算基准是导入时刻的本体盒。

## 改基准之前封存的证据还能复现吗

能，至少抽查的这一份能。`evidence/advice-check/02_density.json` 是 v0.40.3 之前存下的（当时按优化后的盒计算），用它同一份 spec、同一块 800×600 输入板重跑：

| 目录 | 首跑 | 建议尺寸 | 按建议复跑 |
|---|---|---|---|
| `legacy-02/advice-check.json` | 38/41 | **1400×1100**（与旧证据同值） | 41/41 |

也就是说换基准没有把已封存的建议值改掉，只是去掉了它的抖动来源。这条只抽查了 02 一个案例；04 的两个“故意给小板”场景（`04_oversize_height`、`04_type_c_density`）没有重跑，它们仍以旧结构存放。

历史对照：v0.40.3 及以前，同一份 spec 在不同轮次里出现过 base 1900 与 base 2500 两种高度，
原因是建议取的是推挤/搬迁之后的实测盒，器件旋转会改变“焊盘 + 位号标注”的并集。

## 这不证明什么

- 不证明 3600×2600 是这类板的通用尺寸。它只对“这份 spec + 2000×1500 输入 + 槽区件按 700 留”成立；
  换器件、换外壳、换连接器分类，数字都会变。
- 不证明布线质量。57/57 是连通性与 DRC 闸门，不是电气性能或 EMC。
- 建议值的面积项含 1.25 系数与 60 mil 的单件余量，都是保守拟合，不是推导值。
