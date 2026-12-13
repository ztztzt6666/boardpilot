# BoardPilot 代码审查：从产物反推实现

审查日期：2026-12-09  
审查基线：`437f5b5`（v0.40.0）  
审查方式：不先看结论，按“规格 -> 管线 -> EDA JS -> 装配检查 -> 证据封存 -> 独立验收 -> CLI”的顺序逐个模块读代码，再用 185 个离线单测和 `scripts/offline_check.py` 复核。

## 结论

这个项目的强项不是“功能多”，而是**证据链完整**：每个案例都留下 spec 哈希、网表、BOM、Gerber、PnP、PDF、`.eprj3`、manifest 和独立验收报告；DRC/DFM 回灌、约束锁、第二轮复验也不是口头描述，而是有命令和产物。

但这套体系有一个结构性弱点：**几何正确性仍然由 EDA 会话内的同一段 JS 自己度量、自己修复、自己报告。** 本轮已经把最终布局的本体盒导出为独立 `placement.json`，让 `accept` 脱离 EDA 重新计算重叠/出界/缺件；也把最容易算错的纯几何函数抽到 `js_geometry.py` 并用 Node 固定输入断言。EDA 调用层和轴方向校准仍只有 E2E 证据。

## 本轮已修

### 1. `contain_margin` 三处默认值互相矛盾

`DesignSpec` 的 dataclass 默认值是 `150`，但 `DesignSpec.load()` 在 spec 未写该字段时回落到 `20`，`js.py` 也回落到 `20`。同一个设计会因为“走 dataclass 还是走 JSON 加载”得到不同的板边余量。

已统一为 `150`，并新增回归测试，保证以后新增字段时不会再次出现“dataclass 一个默认、load 另一个默认”。

### 2. 网表位号检查使用子串匹配

`pipeline._checks()` 原来写的是 `part.ref in netlist`。网表里存在 `U10` 时，`U1` 会被误判为“已存在”；反过来，位号被截断也可能因为字符串包含而通过。

已改为先用 `parse_designator_list()` 解析出真实位号集合，再做集合成员判断。

### 3. `.eprj3` 归档按 basename 排除证据副本

`_package_project()` 原来用 `src.relative_to(project_dir).name` 判断是否排除。只要工程子目录里出现同名文件（例如 `sch/S1/demo.net`），也会被误排除，归档缺文件但 zip 仍然生成成功。

已改为按工程内相对路径判断，并新增“根目录证据被排除、子目录同名工程文件被保留”的回归测试。

### 4. 器件查询失败被当成成功

`RESOLVE_PARTS` 在搜索异常时返回 `{error: "..."}`。管线只判断 `if not meta`，这个字典是 truthy，随后 `meta["name"]` 触发 `KeyError`，最终错误信息变成不相关的键错误。

已显式检查 `meta.get("error")` 和 `meta.get("name")`，把真实原因写进 `EdaError`。

### 5. ECO 影响面漏掉“被删除的器件”

`diff_specs()` 的 `impacted_parts` 原来只包含 changed + added，removed 不进影响面；同时新增/删除器件也不一定触发 DRC 复验。

已把 removed 加入影响面，并让 added/removed 也触发 DRC 复验。新增测试覆盖“删掉 R2 后 R2 仍应出现在影响面”。

### 6. `repair` 的 `blocked_reasons` 混合字符串和对象，CLI 直接崩溃

`build_repair_plan()` 原来把 `report["violations"]`（字符串）和候选 spec 的 issue（对象）拼在同一个列表里。`cli._repair()` 对每一项执行 `item["code"]`，一旦有约束冲突就 `TypeError`。

已把约束冲突统一为 `{severity, code, message}` 对象；CLI 同时兼容旧的字符串格式，避免历史计划文件让命令崩掉。

### 7. `fit` 在无有效板框时崩溃

`mechanical_report()` 允许 `board_mm=None`，但 `cli._fit()` 直接访问 `board["width_mm"]`。非 PCB 或板框尺寸为 0 的 spec 会在这里抛异常。

已增加显式失败分支，返回 1 并打印“缺少有效板框尺寸”。

### 8. `advice_check` 在 advice 缺字段时崩溃

`verify()` 原来直接比较 `target[0] <= current[0]`。如果旧证据的 `board_advice` 没有 `current_width/current_height`，`current` 是 `(None, None)`，比较时 `TypeError`。

已回落到 spec 的板框尺寸；缺 `min_width/min_height` 时返回 `invalid_advice`，不再抛异常。

### 9. `repeat` 单次运行异常会丢掉整份报告

`repeat_case()` 原来让 runner 的异常直接冒泡，已经跑完的 run-1 也不会写入 `repeat.json`。

已把单次异常记录为 `run-error`，继续跑后续轮次，最终报告仍落盘，`stable=false`。

### 10. manifest 没有封存 `result.json`

manifest 原来只哈希证据产物和 `feedback.json`。`result.json` 里的 `checks`、`error`、`duration_s` 可以被改写而所有产物哈希仍然匹配。

已把 `result.json` 纳入新的 manifest，并新增“篡改 result.json 后 manifest 校验失败”的测试。旧 manifest 不会被追溯修改；从下一次 `boardpilot manifest` 起生效。

### 11. 独立验收的归档路径检查比 review 弱

`review._unsafe_archive_member()` 会拦 Windows 盘符路径，`acceptance._check_archive()` 只拦 `/` 和 `..`。同一个恶意归档可能在 review 失败、在 acceptance 通过。

已补齐 `C:`、`\` 开头和盘符路径检查。

### 12. 文档和注释仍停留在“焊盘包围盒”时代

`js.py` 的 `boardAdvice.note`、`demo/shelf/README.md`、`advice_check` 文档字符串仍写“焊盘包围盒”，实际度量早已是“完整本体盒 + 焊盘盒”的并集。

已同步为“器件本体 + 焊盘完整包围盒”，避免后来的人按旧假设改代码。

### 13. `auto`/`shelf` 的审计会漏掉“没量到的器件”和“出界器件”

`auditBodies()` 原来只返回 `{parts, overlaps}`：某个器件 `fullBBox()` 失败时，`parts` 少一项，`all()` 对剩下的项仍然成立；也没有统计器件是否在板框外；`shelf->auto` 回退时 `pcb_placement_complete` 直接判 true。

现已让 `auditBodies()` 返回 `missing` 和 `outside`；管线新增 `pcb_placement_body_count`、`pcb_placement_body_inside_board`，并要求 `shelf->auto` 的 `pcb_placement_complete` 以真实器件盒数量为准。

### 14. 独立验收没有几何输入，只能相信管线自报

`acceptance` 原来能重算网表、BOM、PnP、Gerber、归档，但本体压叠只能读 `result.json` 里管线自己写的 placement。

现已让管线把最终本体盒导出为 `*_placement.json`（schema `boardpilot-placement-v1`，含 designator 和 min/max），并让 `accept` 用 `geometry.py` 独立复算：位号是否齐全、盒是否零尺寸、是否出界、两两是否重叠。新证据 acceptance 从 23 项变成 24 项；旧证据没有该文件时明确记为 `not_checked`，不伪装成通过。

### 15. 纯 JS 几何函数从 EDA snippet 抽到可执行测试

`unionBox`、`bpBoxOverlap`、`bpPlanPack`、`bpEstimateLength`、`bpAuditParts` 已集中到 `js_geometry.py`，由 `PCB_AUTO` 在运行时前置注入，同一份源码再用 Node 固定输入断言：包围盒并集、重叠判定、shelf 打包坐标、跳件、HPWL 估算、缺件/出界计数。EDA 调用层仍走真实 E2E，但这几个最容易算错的纯函数不再只靠“看起来对”。

### 16. 回读残差必须回灌修复，连接器不能为了过指标被搬走

这是第 15 条之后真实 EDA 回归暴露的问题：内部 `item.bbox` 是逐步累加的记账值，`liveBoxes()` 回读的完整图元盒在旋转、屏蔽壳或槽区存在时可能不同。04 autocorrect 曾出现记账里已分开、回读仍报 `BT1`/`J1` 压 37 单位，`pcb_placement_complete` 从 57/57 掉到 56/57。

原先的收尾只是“回读一次、报告重叠”，不会拿回读值继续修；而最初的残差修复又用 `bpPickSmaller()` 选目标，把小的 Type-C 座 J1 从板边搬到了板中央——指标绿了，但连接器插不进外壳。

现在：

- 回读后仍有重叠，就把回读盒同步回内部，再跑 `clearResidualOverlaps()`；最多补两轮，仍重叠就如实报 `remaining_overlaps>0`；
- 新增 `bpPickRelocateTarget()`：一边是连接器就移非连接器；两边都是连接器就移较大的那个（通常是电池座），让小板边连接器留在原位；
- 该目标选择是纯函数，Node 测试覆盖“连接器 vs 电阻”和“J1 vs BT1”两种分支。

04 修复后 57/57、回读 0 重叠，`relocation_moves=1` 移的是 BT1，J1 仍在板边。

### 17. 单次通过 ≠ 稳定：布线失败要有第二次、第三次重试

04 修复后单跑 57/57，但同一份 spec 连跑 3 次只有 2/3：第三次首轮 `ultra-fast` 和第一次 `completion-first` 重试都留下 2 个 `No Connection`。原实现只重试一次，且失败后仍把布线器“completed”当结束，最终被 DRC 闸门拦下——这次没有假绿，但稳定性不够。

现在首轮 DRC 失败后最多再试两次 `completion-first`，第二次把 optimization 降到 0；每次记录 `engine/optimization/drcPassed`，只有真实 DRC 通过才停止。连续 5 次重复运行已 5/5、57/57、导出 DRC 0，证据在 `evidence/repeat/04_autocorrect/`。

### 18. 稳定性证据本身会撑爆仓库

把重复运行扩展到 4 个案例后发现：每轮都复制 Gerber、`.eprj3`、PDF 和 6 MB 的 STEP，6 份记录一共 63 MB，而重复运行真正要证明的只是“校核和 DRC 每次都一样”。

新增 `repeat --slim`：每轮只留 `result.json`、`*_placement.json`、PCB/原理图，删掉二进制导出，并在 `repeat.json` 里用 `artifact_policy` 和每轮的 `dropped_artifacts` 说明删了什么。`check_repeat.py` 现在同时核对 slim 目录里被列为删除的文件确实不存在、full 目录没有谎报删除。6 份记录从 63 MB 降到 7.8 MB，仍是全部 3/3 通过（04 autocorrect 5/5）。

### 19. 判定“红/绿”的那段代码本身没有单测

证据链里每一个绿勾都来自 `Pipeline._checks`。它此前只有 E2E：真实跑绿了就说明它是对的，可一旦有人改坏某个判定，跑绿只会更容易，谁也不会发现。

新增 `tests/test_pipeline_gate.py`：直接喂合成 step 载荷，断言每条闸门真的会翻红——残差重叠、器件出框、`oversize`、零高度本体盒、空 parts、auto/shelf 的本体重叠/缺件/出界、`shelf->auto` 回退、`skipped` 半摆放、布线两次都不过 DRC、导出 DRC 失败、缺 DRC 块、`U10` 不能顶替 `U1`、网络成员多一个引脚。

写这组测试时先踩了自己的坑：第一版 fixture 用了随手编的网表格式。`parse_designator_list` 认的是 Protel 2.0 的 `[`/`DESIGNATOR` 块，我写的行格式解析结果是空列表，于是“U1 不该被 U10 匹配”这条断言其实是“解析器什么都没读出来”导致的假通过。改成真实格式后，又发现 spec 的引脚写法是 `R1.1` 而不是 `R1-1`。现在 fixture 会先被断言能解析出 `['R1','U10']` 和 `{'A': {'R1.1','U10.3'}}`，才拿去测闸门。这也说明：**测试通过的原因和测试想证明的事，必须分开验证**。

为了确认这组测试不是摆设，我又做了一次反向验证：把 `remaining_overlaps == 0` 临时改成 `>= 0`（永远为真），`test_residual_overlap_fails` 立刻失败；改回原样后全套全绿。这一步没有留在代码里，但它证明了“闸门坏了会有人报警”。

### 20. 连接器余量按位号前缀一刀切，把 LED 和 SOP-8 也当成了板边连接器

`boardAdvice` 原来只看位号前缀：`/^(J|BT|USB|SW|DC|CON)/`。于是所有连接器都加 700 高度余量——2.54 排针、轻触按键这种本体完全在焊盘范围内的器件也被要求多留 700，建议板框偏大，按它下单就会买大壳。

改成先读封装/器件名再分类：槽区件（Type-C/USB/DC 座/电池座/卡座/HDMI/RJ45）700，排针/轻触按键 100，**认不出封装的连接器维持 700**（只允许“有正面证据”时下调，避免把校准过的数字改坏），非连接器 0。每件的原始封装写进 `connector_labels`，可用 `mechanical.connector_kinds` 覆盖，`speccheck` 会校验覆盖里的位号和取值。

这一条在写的时候被自己的回归测试抓了两次，都值得记下来：

1. **`getState_Footprint()` 返回的是对象**（`{name, uuid, libraryUuid}`），我一开始直接 `String(...)`，得到 `"[object Object]"`，分类全部落到 `unknown`。真实跑 04 小板时建议从 3600×2600 变成 3600×2200——数字变了，却没有任何报错。修好后 `connector_labels` 里能看到 `USB-SMD_TYPEC-16PIN`、`BAT-TH_18650-C9900004923`。
2. **`2.54` / `1.27` 这种间距不能单独作为“排针”证据**：`LED-TH_BD4.0-P2.54` 和 `SOP-8_...P1.27` 都命中，于是 D1/U1/U2 被标成了连接器。它不会让检查变红，但会让“整簇居中”被跳过、搬迁优先级被改变——属于静默行为变化。现在 lead 判定要求“位号本身像连接器”且“封装像排针/按键”，D1/U1/U2 回到 `part`，04 的 `connector_kinds` 只剩 `BT1`、`J1`。

验证方式：Node 固定输入覆盖真实封装串；真实 EDA 跑 04 小板（2000×1500）确认建议仍是 3600×2600、`driver=slot`；再把 `J1/BT1` 用 `mechanical.connector_kinds` 覆盖成 `lead`，`connector_reserve` 变成 100——证明覆盖参数真的传到了 EDA 里，而不只是写在文档上。04 canonical 57/57、04 autocorrect 57/57、02 41/41 均不变。

顺带记一个仍然存在的性质：建议高度按**实测本体盒**算，而本体盒包含位号标注，所以同一 spec 换个摆放位置可能差几百 mil（本轮 A/B 里就出现过 base 1900 与 2500 两种）。它在 README 里已写明“不是普适常数”，这里再确认一次不是笔误。（这一条的根因在下一条里被拔掉了。）

### 21. 建议板框是全项目唯一“会让人掏钱”的输出，却既没有单测、又会随摆放漂移

三个问题叠在一起，单独看都不严重，合起来就危险：

1. **没有单测。** 布局、闸门、PnP 都有用例，唯独 `boardAdvice` 的数学只靠“实跑一次看看数字像不像”。建议值错了不会让任何检查变红——它只是安静地把人引向一个买错的尺寸。
2. **输入取的是优化后的盒。** 建议用 `items[].bbox` 计算，而那是推挤/搬迁之后的实测盒。器件一旦被旋转，焊盘与位号标注的并集就变了，于是同一份 spec、同一块板，两次运行能给出 base 1900 和 base 2500。
3. **退化板会把数值炸掉。** `usable = max(1, (W-2e)(H-2e))`：当边距刚好吃掉整块板（例如 600×300 配 150 边距），`usable` 被夹到 1，`sqrt(need/usable)` 直接把建议算成 53 万 mil。之前没人踩到，是因为真实案例的板子都比 2×边距大得多。这一条是写单测时自己撞出来的。

改法：

- 数学抽成 `js_geometry.bpPlanAdvice(boxes, boardW, boardH, cfg)`，EDA 层只负责供盒子和连接器余量，自己不再算尺寸。
- 计算基准换成**导入时刻**的包围盒（`measureItems` 里存 `bbox0`），建议从此与“优化器最后把器件拖到哪”解耦；返回里带 `basis: 'as_imported_body_box'` 和 `base_width/base_height`，让人能看出建议是怎么来的。
- 退化分支：内框不为正时不再拿 `usable=1` 去做除法，改用“器件所需面积 + 当前板框比例”直接给面积，再由“最大件 + 2×边距”兜底。

验证不是“看着像”：

- 同一份 04 spec、同一块 2000×1500 板，连续两次实跑都给出 **3600×2600**；按这个尺寸再建板跑一遍是 **57/57、DRC 0**（`E:\MovedData\Temp\bp-verify\adv0401`、`adv0402`，另见 `evidence/advice-stability/`）。
- Node 用例把建议数学钉住：取整到 100、槽区宽度余量只在“有件比板宽”时才加、只有高度超出时不许偷偷加宽 200、默认参数必须等价于 `js.py` 显式传的那组值。
- 变异验证：把 `* 1.1` 改 1.05、取整 100 改 50、宽度余量条件去掉 `wideOversize`、去掉密度触发、默认 `areaGrowth` 1.25→1.30、默认 `edge` 150→120、删掉退化分支——七处改动全部被用例抓红。第一轮里“宽度余量去掉 `wideOversize`”是**漏网**的，因为当时的用例只有“既宽又高”的件；补了“只超出高度”的用例后才抓住，这条也说明变异测试本身要覆盖到条件的两侧。
- 回归：02 canonical 41/41、04 autocorrect 57/57（`remaining_overlaps=0`）、177 个单测、`offline_check`、`polish_audit`、`check_repeat` 全过。

仍然没解决的是**建议高度还是按标注盒算**，只是现在固定用导入时刻那一份，不再抖。要再准一档得把位号标注从盒子里剔掉（读 primitive 类型或单独取丝印盒），API 目前没有干净的入口。

### 22. 独立验收只会读自己的结论——拿真证据改一遍试试

`accept` 的设计意图是“不信 result.json 的自评，重新从产物里算”。这话在文档里写了很久，但没有一条测试真的去改坏一份证据来验它。于是最该回答的问题一直没人回答：**把 `placement.json` 里的盒子改小、让它看起来不重叠，验收能不能发现？**

新增 `tests/test_acceptance_tamper.py`：拿仓库里真实的 `evidence/02_555_astable` 复制一份，按 8 种方式改坏，再要求 `accept_evidence()` 报红。

| 改坏方式 | 期望被抓的证据项 | 结果 |
|---|---|---|
| 不动任何文件 | — | pass（正向对照） |
| 所有盒子缩成 1×1（消除重叠） | `manifest` | 抓到 |
| 只改一个数字、保持字节数不变（`781.08`→`881.08`） | `manifest`（哈希，非大小） | 抓到 |
| 往 `result.json` 注入一个“通过”标记 | `manifest` | 抓到 |
| 删掉 PCB PNG | `artifact:png` / `manifest` | 抓到 |
| 用别的案例的 PNG 覆盖同名文件 | `manifest` | 抓到 |
| 改 spec 的 `board_width` 再喂给验收 | `spec_hash` | 抓到 |
| 直接给几何复算喂互相重叠的两个盒（`remaining_overlaps` 写 0） | 复算本身 | 抓到，`overlaps=1` |

写的时候自己踩了一次“假测试”：第一版改 `result.json` 是把某个 check 置 `True`，可它本来就是 `True`，`json.dumps(indent=2)` 又正好还原成同样的字节——文件根本没变，测试自然“通过”。补了“注入额外字段 + 改 `duration_s`”才是真的改动。这和上面第 19 条是同一类错：**断言要证明的是“改动被抓住”，先得确认真的改动了。**

### 23. 器件挨太近时，后端会把两个网络标签并成一个

做第五个案例（22 器件的 STM32 最小系统）时，`labels` 模式在写到第 10 个网络时直接失败：

```
EXECUTION_ERROR: label OSC_IN:
{"code":"PARAM_INVALID","message":"网络名冲突：目标名称 \"OSC_IN\" 与已连接导线组不一致：导线组 …（网络名 \"GND\"）"}
```

这时工程已经建好、器件已经放完，报错点却是一句“名字冲突”，看不出是坐标问题。逐段二分定位（把网络一条一条加进同一个工程）后才确认：**`addNetLabel` 会按锚点附近的既有导线组反推网络名**，两个标签只要贴得够近，就会被判成“要给 GND 导线组改名”。LQFP-48 的引脚间距只有 10 单位，同一颗芯片上 VBAT/PC13、OSC_IN/NRST/VSSA 这种相邻引脚必然挨得很近，所以这不是“摆得丑”，是**拓扑上就会踩到的坑**。

试过但没用：把电源/地放到最后加（只是把冲突换到 V3V3 与 PC13）；把器件拉得更开（只能解决跨器件，解决不了同一颗芯片内部相邻引脚）。真正有效的是给每个标签一条**自己的短导线**：先按引脚朝向画 25 单位短线并写入网络名，再把标签放在线的端点。后端按“连到哪根线”判定归属，不再靠邻近猜——79 条标签一次通过。

落地：

- `boardpilot/schcheck.py`：纯函数 `label_collisions()`，按引脚朝向（stub）计算标签锚点，分档间距（标签↔标签 45、标签↔未连接叉 25）。
- `pipeline.py`：`GET_PINS` 之后、写任何图元之前先跑这个检查，有冲突直接抛 `原理图坐标冲突…把冲突器件拉开，或改用 connectivity=wires`，不浪费一次 3 分钟的真实运行。
- `spec.load` 新增 `label_stub`（默认 0，老案例行为一字不变）；`05` 用 `label_stub: 25`。
- `tests/test_schcheck.py`：10 例，含“40 单位会撞、60 单位不撞”“同网络可以重合”“未连接叉只需 25”“引脚找不到要报出来”，外加一条“仓库里每个已交付案例都必须通过同一道闸门”。

顺带记一条死路：headless 下 `lib_Device.search(关键字)`（中英文都试过）恒返回空数组，`searchByProperties({name})` 会退化成模糊匹配给出无关器件，`batchSearchDevices` 在当前桥版本返回结构异常。**新器件只能靠已知立创编号逐个 `getByLcscIds` 校验**，这条写进了选型流程，免得下次又有人以为“搜一下就有了”。

### 24. 命名为 `.pdf` 的导出其实是压缩包

`pcb_ManufactureData.getPdfFile(name, 'merged', …)` 的 `'merged'` 对应 `SINGLE_PAGE_PDF`——按官方类型定义，它返回的是“每层一个 PDF 的压缩包”。管线把它原样存成 `<case>_pcb.pdf`，检查项 `pcb_pdf_saved` 只看文件存在，于是：

- 文件头是 `PK\x03\x04`，不是 `%PDF`；
- 评委或用户双击打不开，得先解压；
- 我们的 `checks` 一路绿，属于**指标假绿**——和第 19/22 条是同一类错误：校验条件比“用户能不能用”松。

修法：改用 `'paged'`（`MULTI_PAGE_PDF`），拿到的就是单个多页 PDF；同时把所有交付案例的证据重跑一遍，让 `evidence/` 里的 PDF 与代码行为一致（01/02/04/05 现在都是 `%PDF-1.4`，03 无 PCB）。这条也提醒：**“文件存在”不等于“文件是那个格式”**，后续再导出别的东西，校验要先验魔数。

### 25. 跑完不等于证据可用：`run` 不封自己的证据

重跑 8 个案例后，`python -m boardpilot accept evidence/02_555_astable` 报红：`manifest fail 产物大小与清单不一致: feedback.json`。查下去是两个叠在一起的问题：

1. `run` 只写 `result.json`，`manifest.json` 要另外跑 `boardpilot manifest`，`feedback.json` 又要跑 `boardpilot feedback`，而 `manifest` 会把 `feedback.json` 一起封进去。三步里漏一步或顺序颠倒，证据就是“产出来了但验不过”——这跟“计划跑过、实际没跑”是同一种失败。
2. `placement` 的器件盒当前挂在 `body.parts`，旧证据挂在 `parts`。管线里两处读取只认 `parts`，于是新跑出来的 `boardpilot-packing floor`（板框物理下界）拿到空列表，**静默跳过**；不报错、不留痕，只是这块能力没了。

改法：

- `run` 在写 `result.json` 之后自己写 `feedback.json`、再封 `manifest.json`；封存失败直接判 `ok=false` 并抛错，不再当成提示。
- 新增单一读取入口 `placement_part_boxes()`，`body.parts` / `parts` 两种形状都认，`tests/test_packing.py` 加一条形状等价测试；所有调用点改用它。
- `boardpilot feedback`（带约束锁刷新时）写完后重新封存，否则下一次 `accept` 必然报漂移。
- 重跑 6 份主证据后，`accept` 全部 `pass`（01/02/04/05 各 24 项、03 16 项 + 4 项 not_checked 因为无 PCB）。

顺带修了两个测试的“硬编码漂移”：验收篡改用例原先写死 `781.08`，布局一变就变成假失败；改成从当前文件里取一个真实坐标、保持字节数不变地改掉。`test_schcheck` 的出厂案例回归漏传 `label_stub`，导致 05 用 0 单位去判 25 单位的标签——测试本身错了，不是案例错了。

### 信任边界（写清楚，免得被误读成更强的东西）

这套验收能抓的是：误操作、手改 JSON、拿错产物、改了 spec 没重跑。它抓不了的是：**改完之后重跑 `write_manifest()`**——清单是流水线自己签的，没有外部锚点，重签之后哈希自然一致。真要防这一步，得把清单哈希锚在仓库历史里（commit 即签名），或者引入外部时间戳服务。当前项目没有做，也不假装做了：`evidence/` 下的哈希只证明“这些字节自某次运行后没被动过”，不证明“某次运行真的发生过”。这一点也写进 `evidence/README.md` 的边界段。

## 仍未修的架构问题
### 仍保留：EDA 调用层的校准与修复策略没有单测安全网

纯几何函数已抽到 `js_geometry.py` 并用 Node 覆盖，但轴方向校准、`modify()` 正负号、DRC 引导修复、escort/relocate 终止条件仍然只能在真实 EDA 里跑。它们依赖 API 返回的 bbox 和旋转状态，一旦 API 行为变化，最先坏的就是这里。

下一步更值得做的是把“校准 + 单步修复”抽成接收注入式 `measure`/`move` 回调的纯函数，用固定 bbox 序列模拟正负轴，再留给 E2E 验证真实 API；这比继续增加案例更能提高下限。

## 其他值得记录的小风险

已收口的两条：

- `fab.inspect_pnp()` 原来假定列名固定。现在按别名匹配（`Designator/RefDes/Ref/位号`、`Mid X/PosX/Center X` 等），坐标接受 `1.5 mm`、`1,5` 这类写法；缺坐标列直接 `ok=false`，并记录命中的列名和 `unparsed_rows`。6 份已有 PnP 的位号与坐标解析结果不变。
- 宽 `except Exception` 原来只留 `error`。现在同时写 `error_type` 和 `error_frame`（`文件:行 in 函数`），指向真正抛错的栈顶帧；`fab` 错误也带 `error_type`。对“失败也要留证据”的语义不变。

仍未收口的：

- 器件是否“槽区件”主要靠封装名关键字判断。封装名写得含糊（例如 `CONN-16P`）时会落到 `unknown`，维持 700 的保守值——不会少留，但也可能多留。正确做法是读 EDA 里的槽区/开孔图元，目前 API 未提供稳定入口，`mechanical.connector_kinds` 是临时出口。

## 验证记录

```powershell
python -m unittest discover -s tests
python scripts/offline_check.py
python scripts/polish_audit.py
```

结果：

- 185 个单测全部通过（含 20 个判定闸门用例、8 个验收篡改用例、建议数学断言、PnP 厂商表头别名、失败帧定位、连接器封装分类，以及 1 个 Node 几何测试；无 Node 的环境会显式 skip）；
- `offline_check.py` PASS：4 个案例复核、ECO、review、manifest、acceptance、repair cycle、advice cycle、repeat audit、BoardBench 1.00；01/02/04 重跑后的校核计数为 24/41/57，独立验收为 24/24、24/24、16/16（03 无 PCB）；04 autocorrect 连续 5 次 5/5，重复审计同时覆盖 02 和 04；
- `polish_audit.py` 0 error / 0 warn。

这些验证证明的是“离线代码与已提交证据仍然自洽”，也证明新 `placement.json` 能被 `accept` 独立复算。它仍不证明“真实 EDA 会话里不会出现新的几何假绿”；后者需要把内嵌 JS 的几何函数抽出来做固定输入测试，并在 API 变化后重跑 E2E。
