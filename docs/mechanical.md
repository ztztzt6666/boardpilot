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
