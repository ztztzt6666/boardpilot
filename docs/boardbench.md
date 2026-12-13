# BoardBench（内部基准）

BoardBench 用同一组可复现案例给 BoardPilot 打分，衡量「能否稳定产出可用设计」，而不是只看单次演示。

## 评分项

| 维度 | 权重 | 口径 |
|---|---:|---|
| 校核通过率 | 40% | `result.json.checks` 全部通过的比例 |
| 网表成员一致性 | 20% | `net_membership:*` 通过比例（逐引脚比对 spec 与 Protel 网表） |
| DRC | 20% | 原理图 0 error + PCB 0 error 各占一半 |
| 制造产物 | 20% | 网表/BOM/PNG；有 PCB 的案例再加 Gerber/PnP/PDF |

## 当前结果

| 案例 | 器件 | 网络 | 校核 | SCH DRC | PCB DRC | 网表成员 | 产物 | 分数 |
|---|---:|---:|---|---:|---:|---|---:|---:|
| `01_led_series` | 2 | 3 | 24/24 | 0 | 0 | 1/1 | 6/6 | 1.00 |
| `02_555_astable` | 8 | 7 | 42/42 | 0 | 0 | 7/7 | 6/6 | 1.00 |
| `03_voltage_divider` | 2 | 3 | 9/9 | 0 | — | 1/1 | 3/3 | 1.00 |
| `04_type_c_555` | 15 | 11 | 57/57 | 0 | 0 | 11/11 | 6/6 | 1.00 |

平均分：**1.00**。

## 运行

```powershell
python scripts/benchmark.py
```

输出：`report/benchmark.json`。

## 局限

- 评分基于 BoardPilot 自己的证据，不代表第三方独立测试；
- 没有评估布局美观度、BOM 成本、采购可得性和长期可靠性；
- 自动布线的「成功」以 DRC 0 error 为准，不代表信号完整性/EMC 已优化。

## 下一步

- 加入生成耗时、token 成本、模型修复轮数；
- 加入多模型通过率（`boardpilot matrix`）；
- 加入打样回来的实测结果（电压、电流、频率、温升）。

