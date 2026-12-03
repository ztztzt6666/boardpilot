# 04 Type-C + TP4056 + NE555

官方练习题：**Type-C 供电 + 锂电池充电 + 555 呼吸灯**。本案例验证多芯片、充电管理、连接器与 555 振荡电路的组合，并作为约束锁/增量 ECO 的演示载体。

## 电路

```text
Type-C VBUS ── TP4056 VCC/CE ── BAT ── 18650 ── 555 VCC
      │              │
     CC1/CC2       PROG ── 1.2k ── GND
     5.1k 下拉         │
                    GND

555：R1 10k + R2 100k + C1 10uF 无稳态，OUT ── R3 100Ω ── LED ── GND
```

- TP4056 充电电流由 `R4 = 1.2kΩ` 设定，约 1A；
- Type-C CC1/CC2 各 5.1kΩ 下拉，声明为受电设备；
- 未使用的 D+/D-、SBU、STDBY、CHRG 标记为 No-Connect。

## 器件

| 位号 | 立创编号 | 规格 | 封装 |
|---|---|---|---|
| J1 | C9900022254 | USB Type-C 16P | USB-SMD |
| U1 | C504549 | NE555 | SOP-8 |
| U2 | C9900002169 | TP4056 | ESOP-8 |
| BT1 | C9900004923 | 18650 电池盒 | 插件 |
| R1 | C25804 | 10kΩ | R0603 |
| R2 | C17407 | 100kΩ | R0805 |
| R3 | C17408 | 100Ω | R0805 |
| R4 | C2934143 | 1.2kΩ | R0805 |
| R5/R6 | C2889536 | 5.1kΩ | R0805 |
| C1/C3/C4 | C15850 | 10uF | C0805 |
| C2 | C1711 | 100nF | C0805 |
| D1 | C9900015665 | LED | 插件 |

## 网络

| 网络 | 连接 |
|---|---|
| VBUS | J1.A4B9/B4A9, U2.VCC/CE, C3.1 |
| GND | J1 全部 GND、U2.GND/TEMP/EP、R4.2、C3.2、C4.2、R5.2、R6.2、BT1.2、U1.1、C1.2、C2.2、D1.2 |
| CC1 / CC2 | J1.CC1 ↔ R5.1；J1.CC2 ↔ R6.1 |
| VBAT | U2.BAT, C4.1, BT1.1, U1.8, U1.4, R1.1 |
| PROG | U2.PROG ↔ R4.1 |
| DISCH | U1.7, R1.2, R2.1 |
| THR_TRIG | U1.6, U1.2, R2.2, C1.1 |
| CONT | U1.5, C2.1 |
| OUT | U1.3, R3.1 |
| LED_A | R3.2, D1.1 |

## 运行

```powershell
python -m boardpilot run cases/04_type_c_555/spec.json --evidence evidence/04_type_c_555
```

## 预期

- 15 个器件、11 个网络；
- 原理图 DRC 0 error（保留 1 条属性一致性 warning）；
- PCB 自动布局 15/15 器件，自动布线 11/11 网络，PCB DRC 0 error；
- 全链路校核 50/50；
- `evidence/04_type_c_555/` 下生成网表、BOM、原理图 PNG、PCB PDF/PNG、Gerber、Pick&Place。

## 板框压缩实验

| 板框 | 结果 | 说明 |
|---|---|---|
| 4000×3000 mil | ✅ 通过 | 主案例，布局宽松 |
| 3200×2400 mil | ✅ 通过 | `spec.compact.json`，50/50 校核，证据 `evidence/04_compact/` |
| 2400×1800 mil | ❌ PCB DRC 失败 | 已接近自动布线边界，需要人工布局或更小封装 |

## 增量 ECO 演示

```powershell
python -m boardpilot eco `
  --base cases/04_type_c_555/spec.json `
  --new  cases/04_type_c_555/spec.eco.json `
  --lock cases/04_type_c_555/constraints.lock.json
```

把 R2 从 100kΩ 改为 4.7kΩ，振荡频率由约 0.69Hz 提升到约 7.4Hz；ECO 报告只影响 R2 与振荡相关网络，其余约束保持不变。

反例 `spec.violation.json` 替换锁定的 NE555，ECO 会拒绝并返回退出码 1。
