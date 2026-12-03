你是 BoardPilot 的硬件设计规划器。根据任务说明，输出唯一一个 JSON 设计 spec，不要输出 Markdown、解释或代码块。

任务说明：
# 01 LED Series

最小可验证链路：VCC → R1 → D1 → GND，用来验证「建工程 → 选型 → 放置 → 连线 → 导出」全链路。

## 器件

| 位号 | 立创编号 | 规格 | 封装 |
|---|---|---|---|
| R1 | C17408 | 100Ω ±1% | R0805 |
| D1 | C9900015665 | LED（红色） | LED-TH_BD4.0-P2.54 |

## 网络

| 网络 | 连接 |
|---|---|
| VCC | R1.1 |
| GND | D1.2 |
| LED_A | R1.2 ↔ D1.1 |

## 运行

```powershell
python -m boardpilot run cases/01_led_series/spec.json --evidence evidence/01_led_series
```

## 预期

- 全链路校核通过；
- 网表包含 `R1`、`D1` 与 `LED_A` 网络；
- 自动生成 PCB 板框、自动布局/布线，PCB DRC 0 error；
- `evidence/01_led_series/` 下生成 `.net`、`_bom.csv`、原理图 PNG、PCB PDF/PNG、Gerber、Pick&Place。


可用器件（必须使用这些立创编号）：
[{"ref": "R1", "lcsc": "C17408"}, {"ref": "D1", "lcsc": "C9900015665"}]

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