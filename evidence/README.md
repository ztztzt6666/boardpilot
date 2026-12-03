# 运行证据

本目录由 `python -m boardpilot run ...` 自动生成，请勿手工修改。重新运行案例会覆盖对应子目录。

## 结构

```text
evidence/<case>/
  result.json             完整运行记录（CLI 版本、工程 UUID、引脚几何、路由、校核）
  <case>.net              Protel 网表
  <case>_bom.csv          BOM（立创 C 编号、封装、位号、数量）
  <case>_schematic.png    原理图渲染快照
```

## 校核口径

`result.json` 的 `checks` 字段是程序化断言：

- `netlist_saved` / `bom_saved` / `png_saved`：产物已落盘；
- `designator:<REF>`：位号出现在网表中；
- `net:<NAME>`：≥2 个器件引脚的网络出现在网表中。

> Protel 网表不列出只有 1 个器件引脚的电源网络；这类网络由网络符号表示，属正常现象。

## 复现

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_all.ps1
```

工程源文件位于 `%USERPROFILE%\Documents\LCEDA-Pro\projects\<friendly name>\`，可用嘉立创EDA专业版直接打开。
