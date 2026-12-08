# autocorrect 演示

两个样例：

- `02_autocorrect.json`：555 无稳态，7 个纯焊盘器件，板框 1600 × 1200，`contain_margin: 150`、`overlap_clearance: 40`；
- `04_type_c_autocorrect.json`：Type-C + 电池座，15 个器件，板框 3400 × 2200，验证连接器与电池座这类“焊盘中心看不到槽区”的板子。

复跑：

```bash
python -m boardpilot run demo/autocorrect/02_autocorrect.json --evidence /tmp/bp-autocorrect
python -m boardpilot run demo/autocorrect/04_type_c_autocorrect.json --evidence /tmp/bp-autocorrect-04
```

已提交的实测证据分别在 `evidence/autocorrect/` 与 `evidence/autocorrect-04/`。两个 spec 都设了 `export_3d: false`：重跑不再生成 6 MB 的 STEP，两份证据合计约 1.1 MB，记分卡仍为 100 分。

- 02：40/40 校核、57 次收纳 + 21 次压实、HPWL −16.5%、真实线长 3545、DRC 0 违规；
- 04：56/56 校核、45 次压实、1 次搬迁、布线前间距 6 → 0、HPWL −0.4%、真实线长 14684、重试后 DRC 0 违规。

设计与边界说明见 [docs/autocorrect.md](../../docs/autocorrect.md)。
