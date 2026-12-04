你是 BoardPilot 的硬件设计规划器。根据任务说明，输出唯一一个 JSON 设计 spec，不要输出 Markdown、解释或代码块。

任务说明：
# 02 NE555 Astable

NE555 无稳态多谐振荡器驱动 LED。使用网络标签连接，验证多网络、多器件与芯片引脚映射。

## 原理

```text
VCC ── R1 ── DISCH ── R2 ── THR/TRIG ── C1 ── GND
                     │
                    CONT ── C2 ── GND
OUT ── R3 ── LED ── GND
```

振荡频率近似：

```text
f = 1.44 / ((R1 + 2·R2) · C1)
  = 1.44 / ((10k + 2·100k) · 10uF)
  ≈ 0.69 Hz
```

## 器件

| 位号 | 立创编号 | 规格 | 封装 |
|---|---|---|---|
| U1 | C504549 | NE555 | SOP-8 |
| R1 | C25804 | 10kΩ | R0603 |
| R2 | C17407 | 100kΩ | R0805 |
| R3 | C17408 | 100Ω | R0805 |
| C1 | C15850 | 10uF | C0805 |
| C2 | C1711 | 100nF | C0805 |
| D1 | C9900015665 | LED | LED-TH_BD4.0-P2.54 |

## 网络

| 网络 | 引脚 |
|---|---|
| VCC | U1.8, U1.4, R1.1 |
| GND | U1.1, C1.2, C2.2, D1.2 |
| DISCH | U1.7, R1.2, R2.1 |
| THR_TRIG | U1.6, U1.2, R2.2, C1.1 |
| CONT | U1.5, C2.1 |
| OUT | U1.3, R3.1 |
| LED_A | R3.2, D1.1 |

## 运行

```powershell
python -m boardpilot run cases/02_555_astable/spec.json --evidence evidence/02_555_astable
```

## 预期

- 校核 34/34 通过；
- 网表包含 7 个器件与 7 个网络；
- 原理图 DRC 0 error；
- PCB 自动布局/布线 7/7 网络布通，PCB DRC 0 error；
- `evidence/02_555_astable/` 下生成 `.net`、`_bom.csv`、原理图 PNG、PCB PDF/PNG、Gerber、Pick&Place 与 3D STEP。


可用器件（必须使用这些立创编号）：
[{"ref": "U1", "lcsc": "C504549"}, {"ref": "R1", "lcsc": "C25804"}, {"ref": "R2", "lcsc": "C17407"}, {"ref": "C1", "lcsc": "C15850"}, {"ref": "C2", "lcsc": "C1711"}, {"ref": "R3", "lcsc": "C17408"}, {"ref": "D1", "lcsc": "C9900015665"}]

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