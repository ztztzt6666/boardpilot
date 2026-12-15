# 连接器槽区：一次可复现的 DRC 死角

这份记录写的是一次**没有修好**的问题，以及把每种失败都跑过之后得到的边界结论。写下来的目的是让下一个人不必再把同样的实验重做一遍。

## 现象

`07_control_panel`（55 器件，Type-C 供电）在 U1/U2 都已摆好、网络全部布通的情况下，原生 PCB DRC 稳定剩 1 项：

```
ruleName   copperThickness1oz
errorType  Safe Spacing
obj1Type   Track
obj2Type   Slot Region
minDistance 0.49 – 1.15 mm      (规则要求 1.1811 mm)
layerIds   [1, 12]              (Type-C 定位槽，贯穿顶底)
```

板框从 5200×3200 换到 5600×3400、6200×3800、4400×3000，换一次只改违规坐标，不改违规类型。三种布线路径（`ultra-fast`、`completion-first`、内置 `autoRouting`）也都试过。

对比：`04_type_c_555` 板上有 Type-C，但首轮极速布线压到槽区后，清线换保布通率引擎重试即可清零；07 的器件密度和走线数量超过了那条路能救回来的范围。

## 试过且无效的三条路

1. **禁止布线区域（keep-out region）**。API 侧是 `eda.pcb_PrimitiveRegion.create(12, polygon, [5], name, 0, false)`（`12` = MULTI 层，`[5]` = `NO_WIRES`），创建成功、`getAll()` 计数 +1，说明区域真的落在板上。但极速布线引擎**不遵守它**：把区域正好盖在违规点上重新布线，违规间距从 0.586 mm 到 0.586 mm，一点没动。
2. **内置布线器**。`pcb_Document.autoRouting()` 在无头 CLI 里不返回：一次 `invoke` 等满 900 s 超时，画布里的作业还在跑但结果被丢弃。它不能作为自动修复路径。
3. **轨道局部改线（track surgery）**。思路是读回违规轨道、垂直外推需要的距离、再把它接回原端点。`pcb_PrimitiveLine.get(id)` 对 DRC 报出的 `Track` 返回空 `null`，说明这类轨道不是 `Line` 图元。要往下走得换 `pcb_PrimitivePolyline` + `getState_Polygon()`，尚未实现。

## 三条必须记住的单位/坐标坑

| 坑 | 事实 | 后果 |
|---|---|---|
| 长度单位 | PCB 图元坐标是 **mil**：板宽 6200 导出成 157.48 mm | 按 mm 写几何逻辑，算出来的框只有 0.02 mm |
| DRC 距离单位 | `clearance` / `minDistance` 是 **mm** | 和坐标直接相加会差 39 倍 |
| 多边形坐标系 | 多边形源数组用 **SVG 坐标（Y 向下）**，图元坐标是 **Y 向上** | 不镜像 Y，区域会落在板的镜像位置，看起来“创建成功但毫无作用” |

## 当前处理

- 07 案例如实保留这 1 项违规：`python -m boardpilot accept evidence/07_control_panel` 的结果是 `pass=26 fail=1`，fail 项就是 `PCB DRC: totalCount=1`，不隐藏、不降级规则。
- 验收链路本身没有妥协：网表、BOM、Gerber、PnP、板框、销钉对齐、铜层数等 26 项全部通过。
- 下一步两种走法（按性价比排序）：
  1. **Polyline 级局部改线**：`pcb_PrimitivePolyline.get(id)` 拿到点列，把靠近槽的那一段整体外推、两端补斜段接回，再复跑 DRC。这是通用能力，不只服务这一块板。
  2. **换不带定位槽的 Type-C 封装**：直接消掉几何前提，代价是采购编号要重挑，`no_connect` 表要跟着改。