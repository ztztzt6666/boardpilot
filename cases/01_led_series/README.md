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
