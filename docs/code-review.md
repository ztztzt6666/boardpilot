# BoardPilot 代码审查：从产物反推实现

审查日期：2026-12-09  
审查基线：`437f5b5`（v0.40.0）  
审查方式：不先看结论，按“规格 -> 管线 -> EDA JS -> 装配检查 -> 证据封存 -> 独立验收 -> CLI”的顺序逐个模块读代码，再用 143 个离线单测和 `scripts/offline_check.py` 复核。

## 结论

这个项目的强项不是“功能多”，而是**证据链完整**：每个案例都留下 spec 哈希、网表、BOM、Gerber、PnP、PDF、`.eprj3`、manifest 和独立验收报告；DRC/DFM 回灌、约束锁、第二轮复验也不是口头描述，而是有命令和产物。

但这套体系有一个结构性弱点：**几何正确性仍然由 EDA 会话内的同一段 JS 自己度量、自己修复、自己报告，Python 侧只复核它交回来的数字。** 所以它能证明“这次运行记录了什么”，还不能完全证明“这块板从制造文件反推也一定没有压叠”。本轮修掉了若干会制造假绿或让 CLI 直接崩溃的具体缺陷；仍有三项属于架构级问题，单独立项处理。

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

## 仍未修的三项架构问题

### A. `auto` / `shelf` 的本体审计仍可能漏件、漏出界

`auditBodies()` 只返回 `{parts, overlaps}`：

- 某个器件 `fullBBox()` 失败时，`parts` 会少一项，`pipeline._checks()` 里的 `all(...)` 只对剩下的项成立；
- 没有统计“器件是否在板框外”；
- `shelf->auto` 回退时，`pcb_placement_complete` 目前直接判 true，没有要求回退后的自动布局真的落下了全部器件。

这是比“重叠计数”更隐蔽的假绿：**不是盒子算错，而是少了一个盒子就当成通过。** 修复本身不复杂，但会新增校核项、改变 canonical 证据的计数，必须重跑 01/02/04 三块 PCB 并重新封存 manifest/acceptance/benchmark，所以本轮只记录，不半改。

### B. 独立验收仍不能独立复算几何

`acceptance` 能脱离 EDA 重算 spec 哈希、网表成员、BOM 数量、PnP 坐标、Gerber 层和归档完整性；但“器件本体是否压叠、是否在板框内”仍只能读 `result.json` 里管线自己写的 `placement.parts`。PnP 只有贴装原点，没有封装体尺寸，无法替代本体盒。

要做到真正独立，需要把最终布局的每个器件本体盒导出成独立几何文件（例如 `placement.json`，含 designator、min/max、rotation、footprint），让 `acceptance` 只读这个文件并重算两两重叠。这会改变证据契约，应作为下一版的主线改造，而不是塞进一次代码清理。

### C. `js.py` 的 52 KB 内嵌 JS 没有单元测试安全网

轴方向校准、`modify()` 的正负号、单位换算、DRC 引导修复、escort/relocate 的终止条件，全部只能在真实 EDA 里跑。Python 单测覆盖不到这些逻辑；一旦 API 行为变化，最先坏的就是这里，而离线 CI 仍然全绿。

短期可做的是把纯几何函数（`unionBox`、`overlap`、`planPack`、`estimateHpwl`、`span`）抽成可在 Node 下执行的小模块，用固定输入做快照测试；EDA 调用层继续留给 E2E 证据。这比继续增加案例更能提高下限。

## 其他值得记录的小风险

- `boardAdvice` 把所有 `J/BT/USB/SW/DC/CON` 都当成需要槽区余量的连接器，统一加 700 高度余量。对排针、轻触开关这类没有长槽的器件会给出偏大的板框建议；它只是建议，不直接判失败，但会误导下一次选型。
- `fab.inspect_pnp()` 假定 PnP 是制表符分隔且列名固定为 `Designator/Mid X/Mid Y`。厂商格式变化时它会安全失败（`ok=false`），不会假绿，但错误信息不够具体。
- `pipeline` 里仍有较宽的 `except Exception`，会把编程错误包装成 `result.json` 的 `error` 字段。对“失败也要留证据”是对的；对调试不够友好，建议至少把 `error_type` 和 traceback 摘要一起写入。

## 验证记录

```powershell
python -m unittest discover -s tests
python scripts/offline_check.py
python scripts/polish_audit.py
```

结果：

- 143 个单测全部通过（本轮新增 7 个回归测试）；
- `offline_check.py` PASS：4 个案例复核、ECO、review、manifest、acceptance、repair cycle、advice cycle、repeat audit、BoardBench 1.00；
- `polish_audit.py` 0 error / 0 warn。

这些验证证明的是“离线代码与已提交证据仍然自洽”，不证明“真实 EDA 会话里不会出现新的几何假绿”。后者需要 A/B 两项改造完成后再做一次全量 EDA 重跑。
