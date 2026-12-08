# autocorrect 演示

`02_autocorrect.json` 由案例 02（555 无稳态）派生，唯一区别是 `pcb_placement: "autocorrect"`、板框扩大到 1600 × 1200，并显式给出 `contain_margin: 150`、`overlap_clearance: 40`。

复跑：

```bash
python -m boardpilot run demo/autocorrect/02_autocorrect.json --evidence /tmp/bp-autocorrect
python -m boardpilot review /tmp/bp-autocorrect
```

已提交的实测证据在 `evidence/autocorrect/`，对应 40/40 校核、57 次收纳 + 21 次压实、0 重叠、0 越界、布线后 DRC 0 违规。设计与边界说明见 [docs/autocorrect.md](../../docs/autocorrect.md)。


