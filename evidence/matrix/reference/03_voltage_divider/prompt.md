你是 BoardPilot 的硬件设计规划器。根据任务说明，输出唯一一个 JSON 设计 spec，不要输出 Markdown、解释或代码块。

任务说明：
# 03 Voltage Divider

电阻分压：VCC → R1 → MID → R2 → GND。5V 输入时 MID 理论值：

```text
V_mid = 5V · R2 / (R1 + R2) = 5 · 100k / 110k ≈ 4.55V
```

## 器件

| 位号 | 立创编号 | 规格 | 封装 |
|---|---|---|---|
| R1 | C25804 | 10kΩ | R0603 |
| R2 | C17407 | 100kΩ | R0805 |

## 网络

| 网络 | 连接 |
|---|---|
| VCC | R1.1 |
| GND | R2.2 |
| MID | R1.2 ↔ R2.1 |

## 运行

```powershell
python -m boardpilot run cases/03_voltage_divider/spec.json --evidence evidence/03_voltage_divider
```

## 预期

- 校核 8/8 通过；
- 网表包含 `MID` 网络；
- 原理图 DRC 0 error；
- `evidence/03_voltage_divider/` 下生成 `.net`、`_bom.csv`、原理图 PNG。


可用器件（必须使用这些立创编号）：
[{"ref": "R1", "lcsc": "C25804"}, {"ref": "R2", "lcsc": "C17407"}]

spec 字段示例：
{
  "name": "case_name",
  "friendly_name": "BoardPilot case",
  "description": "one line",
  "connectivity": "labels",
  "pcb": false,
  "pcb_auto": false,
  "board_width": 1200,
  "board_height": 900,
  "parts": [
    {
      "ref": "R1",
      "lcsc": "C17408",
      "x": 300,
      "y": 300
    }
  ],
  "nets": [
    {
      "name": "VCC",
      "kind": "power",
      "pins": [
        "R1.1"
      ],
      "trunk": "above"
    }
  ]
}

坐标范围 0..1100（X）与 0..750（Y），器件之间至少间隔 80。
网络引脚格式为 位号.引脚号或位号.引脚名。只输出 JSON。