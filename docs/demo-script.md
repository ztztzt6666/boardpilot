# 演示视频脚本（3–4 分钟）

> 赛事要求：说明目标用户、使用场景、真实输入/操作/可核验结果、条件变化或异常处理、已实现功能与限制、复现方法。

## 0:00–0:30 问题

- 硬件设计不是「一次生成」，而是「不断改版」。
- 改一个器件，哪些网络、布局、成本约束不能动？改完怎么证明没改坏？
- BoardPilot：约束锁定 + 增量改版 + 闭环复验。

## 0:30–1:10 真实输入

画面：终端。

```powershell
python -m boardpilot doctor
python -m boardpilot run cases/02_555_astable/spec.json --evidence evidence/02_555_astable
```

解说：

- 输入是一份设计 spec：7 个器件、7 个网络、连接方式；
- 器件全部来自立创库，按 C 编号精确检索；
- 坐标不是手算的，引脚几何从 `getGeometry` 读取。

## 1:10–2:00 可核验结果

画面：打开 `evidence/02_555_astable/result.json`，滚动展示：

- `projectId`、`schematicName`、`pageName`；
- `pins`：每个引脚的真实坐标与所在边；
- `checks`：17/17 通过。

画面：打开 `02_555_astable_schematic.png`，指出 NE555、R1/R2/C1（振荡）、R3/LED（输出）、VCC/GND。

画面：打开 `02_555_astable.net`，展示 7 个网络与引脚对应关系。

## 2:00–2:40 条件变化与异常处理

演示一个变更（可现场改 spec 或口述）：

- 把 `R2` 从 100kΩ 换成 47kΩ → 频率从 0.69Hz 提升到约 1.4Hz；
- 重新运行，网表与 BOM 自动更新，VCC/GND/OUT 等未受影响的网络保持不变。

异常处理：

- 若器件库冷启动返回 `DOCUMENT_NOT_READY`，流水线重试/报错并保留证据；
- 若工程重名，自动追加时间戳，避免覆盖。

## 2:40–3:20 实现与限制

- 架构：spec → 确定性路由器 → Source API → `.eprj3` + 网表/BOM/PNG；
- 已实现：建工程、选型、放置、引脚几何、导线/网络标签、导出、程序化校核；
- 未实现：ERC/DRC、PCB 布局布线、增量 ECO、多模型矩阵（路线图已列）。

## 3:20–3:40 复现

```powershell
python -m pip install -e .
powershell -ExecutionPolicy Bypass -File scripts/run_all.ps1
```

结尾字幕：`#嘉立创EDA AI生态热身赛` + GitHub 仓库地址。

## 录制提示

- 分辨率 1920×1080，终端字号 ≥16；
- 先跑一遍预热，避免器件库冷启动；
- 视频简介保留话题 `#嘉立创EDA AI生态热身赛`。
