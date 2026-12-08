# 几何自愈布局（`pcb_placement: "autocorrect"`）

## 解决什么问题

从外部导入 PCB、或上游只给了网表没给坐标时，器件常常叠在一起、甚至落在板框外。此时直接布线，得到的是一板 `No Connection`，看不出真正的设计问题。

`autocorrect` 不依赖官方自动布局，用确定性规则先把几何收拾干净，再交给布线引擎：

1. 逐个器件读焊盘坐标，得到真实包围盒；
2. 超出板框的拉回板框内，留 `contain_margin`；
3. 两两重叠的沿代价更小的轴分开，留 `overlap_clearance`；
4. 最多迭代 `autocorrect_iterations` 轮，收敛即停；
5. 压实：分离只会把器件越推越开，因此再按面积从大到小、朝板中心小步回拉，只接受不重叠且不出框的移动（`autocorrect_compact`、`compact_step`、`compact_rounds`）；
6. 布线前先跑一次 DRC，把 `Safe Spacing` 违规反查回焊盘所属器件：压板框的按边法线推回，焊盘对焊盘的按中心连线推开；同一封装内部的焊盘/孔位冲突跳过，因为移动器件解决不了（`drc_repair_passes`）；
7. 收尾后再读一次真实焊盘坐标，用回读值而不是记账值报告重叠/越界，避免“日志里干净、DRC 里压边”。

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
| 校核 | 40/40 通过 |
| 几何修复 | 57 次移动，9 轮收敛，0 重叠，0 越界 |
| 压实 | 21 次回拉，包围盒跨度 776 × 461 → 656 × 461（宽度收窄 15%） |
| 布线前 DRC | 初始 0 处间距违规，无需引导修复（`drc_passes=0`） |
| 布线后 DRC | 0 违规（`drcAfterRoute=true`） |
| 验收记分卡 | 100 分，32 pass / 2 warn / 0 fail |

两条 warning 是 PCB 案例未记录 DFM 可用性、以及本次 review 未挂模型矩阵，不是设计失败。

案例 04（Type-C + 电池座，压力场景）实测：45 次压实、1 次就近搬迁，布线前间距 6 → 0，布线后首轮未过、重试后 DRC 0 违规，56/56 校核通过。

生成源码变长后会撞上 Windows 约 32 KB 的命令行上限；`boardpilot/eda.py` 现在统一把 JS 源码写临时文件，用 `--code-file` 传给 EDA CLI，不再依赖 `--code` 内联。

## 边界

- 它保证“在框内、互不重叠、尽量收拢、能布通”，但**不做线长或信号完整性优化**。压实只是局部回拉，不是全局最优排版；需要短线的板子仍应优先用 `shelf`（按连通性排序）或官方自动布局。
- 压实按面积排序、只朝板中心回拉，遇到阻挡就换轴或停手，因此不会为了收面积牺牲合法性；板框太小时仍可能挤在边缘，`contain_margin` 低于 60 会触发 `SMALL_CONTAIN_MARGIN` 警告。
- 器件比板框还宽（如电池座、长连接器）时不会硬推，而是列进 `placement.oversize`，让校核项 `pcb_placement_no_oversize` 失败，提示先改板框。
- 只按焊盘中心建模，**看不到连接器的槽区、屏蔽壳和孔位**。所以最后的兜底不是“精确避开槽区”，而是让布线前 DRC 指认实际违规，再由单步推开、邻居让位、就近搬迁三级手段消化。案例 04（Type-C + 电池座，3400 × 2200）实测：布线前 6 处间距违规 → 0，其中 1 次搬迁；布线后首轮 DRC 仍有问题，保布通率重试后归档 DRC 0 违规、56/56 校核通过。代价是可能把器件搬到较远处，线长会变差，这一点不掩饰。
- PCB Source API 仍属 alpha；坐标轴校准是对当前客户端行为的实测兜底，客户端升级后应重跑本案例确认 `axis_sign` 仍为 `1/1`。
- 不替代 DRC。它降低的是“几何脏数据导致的假失败”，真实间距、载流、层叠问题仍由 DRC/DFM 判定。

