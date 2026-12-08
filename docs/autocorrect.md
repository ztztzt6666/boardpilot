# 几何自愈布局（`pcb_placement: "autocorrect"`）

## 解决什么问题

从外部导入 PCB、或上游只给了网表没给坐标时，器件常常叠在一起、甚至落在板框外。此时直接布线，得到的是一板 `No Connection`，看不出真正的设计问题。

`autocorrect` 不依赖官方自动布局，用确定性规则先把几何收拾干净，再交给布线引擎：

1. 逐个器件读焊盘坐标，得到真实包围盒；
2. 超出板框的拉回板框内，留 `contain_margin`；
3. 两两重叠的沿代价更小的轴分开，留 `overlap_clearance`；
4. 最多迭代 `autocorrect_iterations` 轮，收敛即停；
5. 收尾后再读一次真实焊盘坐标，用回读值而不是记账值报告重叠/越界，避免“日志里干净、DRC 里压边”。

## 为什么需要“坐标轴校准”

`PCB_PrimitiveComponent.modify` 在不同工程/导入来源下，y 轴方向可能相反。方向搞反时，代码以为自己把器件往里推，实际推到了板框边线上，DRC 会报一串 `Board Outline vs SMD Pad`，而自检指标却全绿。

现在 `autocorrect` 启动时先在一个器件上试探 100 单位，读回焊盘位移，判断 x/y 的实际方向，再按真实方向落位移；同时把校准结果写进 `placement.axis_sign`，方便复核。

## 复现

```bash
python -m boardpilot run demo/autocorrect/02_autocorrect.json --evidence evidence/autocorrect
python -m boardpilot review evidence/autocorrect --out evidence/autocorrect/review.json
```

实测（JLCEDA Pro 4.1.126，案例 02 的 555 电路，板框 1600 × 1200，`contain_margin: 150`、`overlap_clearance: 40`）：

| 指标 | 结果 |
|---|---|
| 校核 | 39/39 通过 |
| 几何修复 | 57 次移动，9 轮收敛，0 重叠，0 越界 |
| 布线后 DRC | 0 违规（`drcAfterRoute=true`） |
| 验收记分卡 | 100 分，32 pass / 2 warn / 0 fail |

两条 warning 是 PCB 案例未记录 DFM 可用性、以及本次 review 未挂模型矩阵，不是设计失败。

## 边界

- 它只保证“在框内、互不重叠、能布通”，**不做线长/信号完整性优化**。需要短线的板子仍应优先用 `shelf`（按连通性排序）或官方自动布局。
- 采用“推开”而非“紧凑重排”，板框太小时会把器件挤到边缘；`contain_margin` 低于 60 会触发 `SMALL_CONTAIN_MARGIN` 警告，因为 1.18 mm 的板框间距规则仍可能被压到。
- PCB Source API 仍属 alpha；坐标轴校准是对当前客户端行为的实测兜底，客户端升级后应重跑本案例确认 `axis_sign` 仍为 `1/1`。
- 不替代 DRC。它降低的是“几何脏数据导致的假失败”，真实间距、载流、层叠问题仍由 DRC/DFM 判定。
