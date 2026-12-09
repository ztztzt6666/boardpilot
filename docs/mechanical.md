# 机械适配预检

板框尺寸在 spec 里用 mil 表示，外壳、安装孔和连接器禁布区更自然用毫米。`boardpilot fit` 在打开 EDA 之前做一次纯离线检查，避免板子画完才发现塞不进外壳。

## spec 写法

```json
{
  "pcb": true,
  "board_width": 1000,
  "board_height": 800,
  "mechanical": {
    "enclosure_inner_width_mm": 30,
    "enclosure_inner_height_mm": 25,
    "edge_clearance_mm": 1,
    "mounting_holes": [
      { "x_mm": 4, "y_mm": 4, "diameter_mm": 3 },
      { "x_mm": 21.4, "y_mm": 4, "diameter_mm": 3 },
      { "x_mm": 4, "y_mm": 16.32, "diameter_mm": 3 },
      { "x_mm": 21.4, "y_mm": 16.32, "diameter_mm": 3 }
    ],
    "connector_keepout": { "side": "left", "depth_mm": 8 }
  }
}
```

`mechanical` 是可选块。不写就保持原来的行为；一旦声明，就必须同时给出外壳内腔宽高，不能只写一半。

## 检查项

- 板框加两侧边距后是否仍小于外壳内腔；
- 安装孔直径是否为正，孔边缘是否落在板框和边距以内；
- 两个安装孔之间是否小于半径和加边距；
- 连接器禁布区方向是否合法，深度是否超过对应板边；
- 以上错误同时并入 `speccheck`，管线预检会直接拦住。

## 安装孔落板

预检通过后，`mechanical.mounting_holes` 不只是一张检查表：`pcb_create` 会把每个孔写成 **非金属化自由焊盘**（多层、无网络、孔径等于焊盘外径），坐标按板框原点从毫米换算成 mil，并在 `result.json` 里记录：

- `steps.pcb_create.mountingHoleCount`：实际创建数量；
- `steps.pcb_create.mountingHoleError`：API 调用异常；
- 校核项 `pcb_mounting_holes`：数量必须等于 spec 声明；
- 校核项 `pcb_mounting_holes_no_error`：创建过程不能有异常。

仓库有一份真实跑通的 02 演示：`demo/mechanical/02_mounting_holes.json` → `evidence/mechanical/02_mounting_holes/`，4 个 M3 孔，**43/43 校核通过、布线后 DRC 0、导出 DRC 0**，`acceptance.json` 23 项通过。复现：

```powershell
python -m boardpilot run demo/mechanical/02_mounting_holes.json --evidence evidence/mechanical/02_mounting_holes
python -m boardpilot manifest evidence/mechanical/02_mounting_holes
python -m boardpilot accept evidence/mechanical/02_mounting_holes
```

边界：当前只生成圆形的非金属化安装孔，不生成金属化孔、螺柱铜环、槽孔或沉头孔；孔位不会自动避让器件，仍由预检和 DRC 负责。`mechanical` 不写时完全保持原行为，四个 canonical 案例的校核数不变。

## 和板框建议联动

`autocorrect` 给出建议板框时，如果 spec 同时声明了 `mechanical`，结果里的 `board_advice` 会多一个 `enclosure` 判定：

```json
"enclosure": {
  "configured": true,
  "fit": true,
  "required_inner_width_mm": 88.36,
  "required_inner_height_mm": 35.02,
  "enclosure_inner_width_mm": 90.0,
  "enclosure_inner_height_mm": 60.0,
  "edge_clearance_mm": 1.0,
  "spare_width_mm": 1.64,
  "spare_height_mm": 24.98
}
```

放不下时不会把建议尺寸改小，而是给出还差多少：

```json
"fit": false,
"shortfall_width_mm": 8.36,
"shortfall_height_mm": 5.02
```

这样 Agent 可以明确回答“板子需要 88.36×35.02 mm、外壳至少还要宽 8.36 mm”，而不是含糊地说“再大一点”。

外壳判定读的是已经经过 `packing_floor` 抬升后的建议值：如果经验公式估小、被器件包围盒下界抬高，`required_inner_*` 也会随之变大。下界本身见 [docs/autocorrect.md](autocorrect.md#包围盒物理下界)。

## 命令

```powershell
python -m boardpilot fit cases/04_type_c_555/spec.json
python -m boardpilot fit cases/04_type_c_555/spec.json --json
```

输出示例：

```text
[BoardPilot] 机械适配: pass
  板框: 86.36×55.88 mm；外壳: 90.00×60.00 mm；边距: 1.00 mm
```

当前边界：这是几何预检，不会替你在 EDA 里打孔、开槽或生成外壳；它只保证“按这些数字，板子物理上放得进去”。真正的孔位落板、槽区和连接器避让仍需在 EDA/结构件里复核。
