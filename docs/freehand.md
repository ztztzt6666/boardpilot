# Freehand 模式：薄 harness，硬验收

`boardpilot run` 是一条固定流水线：六步顺序、坐标写在 spec 里、`route_budget_s` 写死、连通方式默认 `wires`、布线先 `ultra-fast` 再 `completion-first` 重试两次。这对离线复现是优点，对强模型是天花板——它在模型看到任务之前就把能做的决定做完了。

参考 *Freehand: The Bitter Lesson Comes to Agent Harnesses*（[arXiv:2612.02442](https://arxiv.org/abs/2612.02442)）的结论：模型越强，最好的 harness 决定得越少。`boardpilot freehand` 是这条线的实现，`run` 保留为可选基线，两者用同一套验收口径比较。

## 它是什么

只暴露 18 个工具，不规定顺序、不给默认值：

```text
python -m boardpilot freehand tools                                  # 打印工具目录
python -m boardpilot freehand run examples/freehand/03_voltage_divider.plan.json
python -m boardpilot freehand compare evidence/03_voltage_divider evidence/03_voltage_divider/freehand
```

计划文件由调用方（人或模型）自己写：

```json
{"case": "03_voltage_divider", "spec": "cases/03_voltage_divider/spec.json",
 "ops": [{"op": "place_parts",
  "args": {"parts": [{"ref": "R1", "lcsc": "C25804", "x": 300, "y": 300}]}}]}
```

`spec` 是可选的：写了就记录来源 spec 的仓库相对路径与 SHA-256，验收时能证明“这份计划对应哪版规格”；不写就只记计划自身的哈希，验收会要求 `--spec` 显式指一份。

三条硬规则：

- **必填参数不能被省略。**`board_width`、`layout_budget_ms`、`route_budget_ms`、`label_stub`、`connectivity`、**`engine_plan`**、导出文件名、每颗器件的坐标，全部来自调用方。harness 没有默认值可补，也不会替你从布线预算里推算摆件预算，更不会替你决定“先试哪台引擎、失败换哪台”。`engine_plan` 是一个有序数组：`{"engine": "ultra-fast", "optimization": 2}`，需要先清线就加 `"clear_before": true`，配合 `stop_on_pass` 决定 DRC 一过就停还是把计划跑完。
- **要靠 DRC，就自己叫它。**`layout_and_route` 只回报 `drcAfterRoute` 与每步的 `drcPassed`，不会替你中止；计划里想要“布不过就不许导出”，就在导出前加一步 `check_drc({"scope": "pcb"})`——它不通过就抛错，`abort` 模式下整份工程回滚。01 / 06 的示例计划都加了这一步（实测代价 1.1–3.6 s）。
- **顺序不预设。**先布线后摆件、导出两次、跳过 PCB，工具只回答“能不能”和“为什么不能”。
- **每次调用都进计量器。**`freehand.json` 记录序号、工具名、参数摘要（SHA-256 前 12 位）、状态、耗时，以及失败原因。

harness 唯一保留的是**验收**：真实 EDA 执行、原理图/PCB DRC、14 条网表审计、写入事务（快照 + 回滚）、产物哈希。这些是模型自己编不出来的事实。

## 产物照样能被独立验收

freehand 的证据目录里没有 `result.json`（那是流水线的记录格式），但 `accept` 认得 `freehand.json`：它只从中取产物文件名、DRC 记录和引脚别名表这些**簿记字段**，然后照旧重读字节、重算哈希、重解网表。

```text
python -m boardpilot accept evidence/03_voltage_divider/freehand
python -m boardpilot accept evidence/06_sensor_node/freehand --spec cases/06_sensor_node/spec.json
```

- 03：`pass`，17 项通过、0 失败、5 项不适用（该案例不做 PCB）。
- 01 手动摆件（`examples/freehand/01_led_series_manual.plan.json`）：`pass`，27 项通过、0 失败、0 未检查。计划自己用 `place_on_pcb` 把 R1 放到 (300, 400)、D1 放到 (700, 400)，再让 `layout_and_route` 只布线（`placement: "none"`）：回读的本体中心与要求偏差 0，布线 4.5 s，PCB DRC passed。
- 06：`pass`，27 项通过、0 失败、0 未检查。计划里多了一步 `export_placement`，把布局作业回读的真实本体盒写成 `boardpilot-placement-v1`；验收据此独立复算 35 个本体盒是否重叠、是否出板（按 150 单位边缘余量），再把 PnP 的 35 个贴装点逐个对回自己的本体盒——两份位置记录由不同导出器写，谁也不是从谁推出来的。另外从 Gerber 的板框层量出实际外形（106.68×66.04 mm），与声明板框按 0.5 mm 容差比对。

也就是说，“模型自己定参数”和“产物仍可被第三方重算验证”这两件事并不冲突：台账由 harness 出，决定权在调用方。

## 与 `run` 的对照

### 小案例：`03_voltage_divider`（2 器件 / 3 网络）

两边导出网表逐脚一致（`MID=R1-2,R2-1`、`VCC=R1-1`、`GND=R2-2`），`compare` 输出：

| 指标 | 基线 `run` | `freehand` |
| --- | --- | --- |
| 器件 / 网络 | 2 / 3（spec 给定） | 2 / 3（计划给定） |
| 校核 | 9/9 | 10/10 次工具调用成功 |
| PCB DRC | 未做 PCB | 未做 PCB |
| harness 替调用方决定的参数 | 12 | 0 |
| 耗时 | 18.13 s | 15.84 s（前一次 20.1 s） |
| 失败处理 | 固定六步，失败即抛 | 按计划顺序，可中止回滚，也可继续收集错误 |

### 最小 PCB 案例：`01_led_series`（2 器件 / 3 网络，1000×800）

03 的 spec 本身就只到原理图（没有板框），所以“布线对照”要靠 01 和 06 一前一后：01 是能在几秒内跑完的完整链路，06 是 35 器件的大板。

| 指标 | 基线 `run` | `freehand` |
| --- | --- | --- |
| 器件 / 网络 | 2 / 3（spec 给定） | 2 / 3（计划给定） |
| 校核 | 24/24 | 17/17 次工具调用成功 |
| PCB DRC | passed | passed（`check_drc(scope=pcb)` 单独一步，不通过就抛错） |
| 布线路径 | ultra-fast 一次通过 | 同一份 `engine_plan`，`stop_on_pass` 在第一步行就停 |
| harness 替调用方决定的参数 | 12 | 0 |
| 耗时 | 34.53 s | 59.08 s |
| 验收 | 26 pass / 0 fail / 0 not_checked | 26 pass / 0 fail / 0 not_checked |

### 大案例：`06_sensor_node`（35 器件 / 24 网络 / 29 no-connect）

同一份意图，freehand 走 17 个工具、17/17 成功、404.83 s（同计划另四次 373.13 s、791.01 s、379.07 s、871.04 s），PCB DRC `passed`（`totalCount 0`，单独一步 `check_drc(scope=pcb)` 花 6.47 s），原理图 DRC `errorCount 0`（2 条 warn，与基线记录同一条规则、同样两条）：

| 指标 | 基线 `run` | `freehand` |
| --- | --- | --- |
| 器件 / 网络 / NC | 35 / 24 / 29（spec 给定） | 35 / 24 / 29（计划给定） |
| 校核 | 104/104 | 17/17 次工具调用成功 |
| 原理图 DRC | errorCount 0 | errorCount 0 |
| PCB DRC | passed，`totalCount 0` | passed，`totalCount 0` |
| 导出网表 | — | 24 个网络、35 个位号，与基线逐网络成员一致 |
| 产物 | Gerber/PnP/PDF/PNG/3D/网表/BOM | 同上 7 件，加 `placement.json` 与 `.eprj3.zip`，全部落在 `evidence/06_sensor_node/freehand/` 并记 SHA-256 |
| 耗时 | 331.87 s | 404.83 s（同平台另四次 373.13 s、791.01 s、379.07 s、871.04 s） |
| 布线路径 | ultra-fast 失败 → completion-first 通过（代码内写死） | 同一顺序，但写在计划的 `engine_plan` 里；本次两步过，另一跑三步全用上 |

### 同一块板，坐标由调用方给：`06_sensor_node_hand`（35 器件）

换一份计划，摆件不再交给 EDA：坐标由写计划的一侧算好（`examples/freehand/06_sensor_node_hand.plan.json`），逐颗交给 `place_on_pcb`，`layout_and_route` 只负责布线（`placement: "none"`）。

| 指标 | shelf 版（EDA 摆件） | hand 版（调用方给坐标） |
| --- | --- | --- |
| 工具调用 | 17/17 | 18/18（多一步 `place_on_pcb`，3.94 s） |
| 摆件偏差 | — | 35 颗全部 0（回读本体中心 vs 要求坐标） |
| PCB DRC | passed，0 violation | passed，0 violation |
| 布线 | 337 s（两步引擎） | 479 s（同三步计划） |
| 器件包围盒覆盖率 | 59.4%（y 808–2502） | **78.5%（y 150–2450）** |
| 本体面积占比 | 10.2% | 10.2%（同一批器件） |
| 验收 | 27 pass / 0 fail / 0 not_checked | 27 pass / 0 fail / 0 not_checked |

两版用的是同一块 4200×2600 板、同一批器件，布线都过 DRC，验收都是 27 项全过；差别在板面利用——shelf 把器件压在画布下半区（y 808–2502），hand 版铺满 150–2450，包围盒覆盖率从 59.4% 提到 78.5%。本体面积占比两版一样（10.2%），说明这块板本来就偏空，摆件只决定“空在哪里”。

这两个数不进 `placement.json`，是 `compare` 从两边的布局报告现算的：包围盒取所有本体盒的 `minX/maxX/minY/maxY` 跨度比板面积，本体占比取各盒面积和比板面积。哪边没有布局报告就不出这一行——03 只有原理图，所以那张表里没有。

```bash
python -m boardpilot freehand compare evidence/06_sensor_node evidence/06_sensor_node/freehand-hand
```

```
板面利用率   包围 59.4%｜本体 10.2%（y 808–2502）   包围 78.5%｜本体 10.2%（y 150–2450）
```

**耗时这一项不做结论。**03 上两次 freehand 是 20.1 s 和 15.84 s、基线 18.13 s；01 上 freehand 59.08 s、基线 34.53 s；01 手动摆件 51.82 s；06 的 shelf 版同一份计划跑了五次；06 的 hand 版 548.21 s（其中布线 479 s），373.13 s、791.01 s、379.07 s、871.04 s、404.83 s，基线 331.87 s。差距的主要来源是布线引擎试了几轮（两步 vs 三步）和每次导出制造文件的固定开销，不是参数变了——所以这里只记账，不做“更快/更慢”的结论。基线固定参数清单见 `boardpilot/freehand.py` 的 `BASELINE_FIXED_KNOBS`，共 12 条。

**计划里的 `$ref`。**板框尺寸、布线预算这些参数在写计划时就知道，但 PCB uuid 要等 `create_pcb` 跑完才有。计划里写 `{"$ref": "create_pcb.pcbUuid"}`，运行时按前序结果解析；引用不到就报错，而不是由 harness 猜一个板子。

## 现在还不能声称的部分

- **引擎阶梯现在写在计划里，不再藏在片段里。**`layout_and_route` 把调用方给的 `engine_plan` 原样交给 EDA：06 的计划是 `ultra-fast(2)` → `completion-first(1)`（先清线）→ `completion-first(0)`（先清线），`stop_on_pass: true`。这条顺序曾经是 `PCB_AUTO` 内部的硬编码，现在基线与 freehand 的差别被摆到明面上：基线跑的是代码里的那一串，freehand 跑的是计划里的这一串。
- **摆件不再是黑盒。**`place_on_pcb` 按调用方给的 `(ref, x, y, rotation)` 逐颗摆放，回来时带每颗的本体中心与偏差（超过 5 单位直接抛错），`export_placement` 会把这批本体盒写成 `strategy: "manual"` 的布局报告；配合 `layout_and_route(placement: "none")` 就得到"人/模型摆件 + 机器只布线"的组合。01 的示例计划就是这么跑的（偏差 0，27 项验收全过）。`shelf` / `auto` / `autocorrect` 三种策略仍然保留，因为不是每个调用方都想自己算坐标；这三种策略内部的压实与间距算法仍然是一步调用，没有拆成更细的步骤。
- **布局几何是独立复算的，而且两份位置记录互相咬合。**`export_placement` 要求调用方给出文件名、板宽、板高与边缘余量，它只把 EDA 回读的本体盒按 `boardpilot-placement-v1` 落盘并记哈希；验收端拿这份文件重算重叠与出界，再把 PnP 的贴装点逐个对回本体盒（画布单位按 1 mil 换算，容差 0.1 mm）。摆件之后如果器件被挪动或镜像错了，这里会立刻报“贴装点跑出本体盒”。
- **板框不是越小越好，这一点是实测出来的。**06 的示例计划用 4200×2600，3D 预览里下半块板是空的；想压紧就试了两个更小的板框：3200×2000 时 DRC 仍然 `passed`，但布线从 291 s 涨到 802 s、引擎多跑一轮；3600×2200 这次直接失败——三步引擎全不过（第三步报“自动布线作业启动失败”），PCB DRC 122 项违规，耗时 670 s。两次试验都没入库，只为量清“压板框”的代价。所以现在保留 4200×2600：空出来的面积是有意的布线余量，不是没人管。尺寸在调用方手里，改一行 JSON 就能再试。
- **因此计划里必须自己加 DRC 闸门。**3600×2200 那次还暴露出一个真问题：当时计划没查 PCB DRC，违规的板照样导了 Gerber。现在示例计划在导出前都有 `check_drc(scope=pcb)`（不通过就抛错、`abort` 回滚），这类“跑通了但板子是坏的”情况会被挡住。
- **审计对象是“计划里声明的网络表”**，不是 EDA 内部拓扑；计划写错了，审计也会跟着错。真正的独立口径是导出网表后跑 `accept`。
- **器件只能按已知 C 编号解析。**headless 下 `lib_Device.search()` 恒空，这一步没有捷径。

## 失败时发生什么

`--on-error abort`（默认）在第一个失败的工具处停下，按事务快照回滚工程，并把回滚结果写进计量器；`--on-error continue` 继续把后面的工具跑完，一次性暴露所有错误，工程留在现场供检查。第一次真实跑通之前，`_eda()` 把 `timeout_ms` 传成了 `None`，在 `None / 1000` 处抛 `TypeError`——事务按预期回滚，证据里留下 `[fail] resolve_parts` 与 `[ok] rollback` 两条记录，这也是回滚路径的第一次真实用例。