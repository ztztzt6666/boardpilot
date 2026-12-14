# Freehand 模式：薄 harness，硬验收

`boardpilot run` 是一条固定流水线：六步顺序、坐标写在 spec 里、`route_budget_s` 写死、连通方式默认 `wires`、布线先 `ultra-fast` 再 `completion-first` 重试两次。这对离线复现是优点，对强模型是天花板——它在模型看到任务之前就把能做的决定做完了。

参考 *Freehand: The Bitter Lesson Comes to Agent Harnesses*（[arXiv:2612.02442](https://arxiv.org/abs/2612.02442)）的结论：模型越强，最好的 harness 决定得越少。`boardpilot freehand` 是这条线的实现，`run` 保留为可选基线，两者用同一套验收口径比较。

## 它是什么

只暴露 15 个工具，不规定顺序、不给默认值：

```text
python -m boardpilot freehand tools                                  # 打印工具目录
python -m boardpilot freehand run examples/freehand/03_voltage_divider.plan.json
python -m boardpilot freehand compare evidence/03_voltage_divider evidence/03_voltage_divider/freehand
```

计划文件由调用方（人或模型）自己写：

```json
{"case": "03_voltage_divider", "ops": [{"op": "place_parts",
  "args": {"parts": [{"ref": "R1", "lcsc": "C25804", "x": 300, "y": 300}]}}]}
```

三条硬规则：

- **必填参数不能被省略。**`board_width`、`route_budget_ms`、`label_stub`、`connectivity`、导出文件名、每颗器件的坐标，全部来自调用方。harness 没有默认值可补。
- **顺序不预设。**先布线后摆件、导出两次、跳过 PCB，工具只回答“能不能”和“为什么不能”。
- **每次调用都进计量器。**`freehand.json` 记录序号、工具名、参数摘要（SHA-256 前 12 位）、状态、耗时，以及失败原因。

harness 唯一保留的是**验收**：真实 EDA 执行、原理图/PCB DRC、14 条网表审计、写入事务（快照 + 回滚）、产物哈希。这些是模型自己编不出来的事实。

## 与 `run` 的对照

同一案例（`03_voltage_divider`，2 器件 / 3 网络），两边产物一致（网表 `MID=R1-2,R2-1`、`VCC=R1-1`、`GND=R2-2`），`compare` 输出：

| 指标 | 基线 `run` | `freehand` |
| --- | --- | --- |
| 器件 / 网络 | 2 / 3（spec 给定） | 2 / 3（计划给定） |
| 校核 | 9/9 | 10/10 次工具调用成功 |
| PCB DRC | 未做 PCB | 未做 PCB |
| harness 替调用方决定的参数 | 12 | 0 |
| 耗时 | 18.13 s | 15.84 s（前一次 20.1 s） |
| 失败处理 | 固定六步，失败即抛 | 按计划顺序，可中止回滚，也可继续收集错误 |

**耗时这一项不做结论。**两次 freehand 实测分别是 20.1 s 和 15.84 s，基线是 18.13 s，差异在单次 EDA 往返的噪声量级内；2 器件规模下固定开销占大头，论文里 −49% 的成本收益要在长任务、多次返工的场景才会显出来，本轮没有把它当卖点。基线固定参数清单见 `boardpilot/freehand.py` 的 `BASELINE_FIXED_KNOBS`，共 12 条。

## 现在还不能声称的部分

- **布线引擎阶梯仍在片段里。**`layout_and_route` 调用的是现成的 `PCB_AUTO`，内部先 `ultra-fast` 再 `completion-first` 重试。这是**能力级默认**，不是流程级默认。要在文档里说“零预设”，得再拆一个只做单次布线的片段，由调用方自己决定重试几次。
- **只在一个小案例上跑通。**03 是 2 器件；06（35 器件）还没用 freehand 走过，`layout_and_route` 在这种规模上的预算与摆件策略没有验证。
- **审计对象是“计划里声明的网络表”**，不是 EDA 内部拓扑；计划写错了，审计也会跟着错。真正的独立口径是导出网表后跑 `accept`。
- **器件只能按已知 C 编号解析。**headless 下 `lib_Device.search()` 恒空，这一步没有捷径。

## 失败时发生什么

`--on-error abort`（默认）在第一个失败的工具处停下，按事务快照回滚工程，并把回滚结果写进计量器；`--on-error continue` 继续把后面的工具跑完，一次性暴露所有错误，工程留在现场供检查。第一次真实跑通之前，`_eda()` 把 `timeout_ms` 传成了 `None`，在 `None / 1000` 处抛 `TypeError`——事务按预期回滚，证据里留下 `[fail] resolve_parts` 与 `[ok] rollback` 两条记录，这也是回滚路径的第一次真实用例。