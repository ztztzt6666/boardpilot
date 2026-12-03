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

- 校核 7/7 通过；
- 网表包含 `MID` 网络；
- 原理图 DRC 0 error；
- `evidence/03_voltage_divider/` 下生成 `.net`、`_bom.csv`、原理图 PNG。
