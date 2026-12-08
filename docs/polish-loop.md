# 打磨循环：让“再改一版”有依据

这不是一个更聪明的模型，而是一套更笨但可复现的机制：先由外部视角的规则审计挑刺，再修，再跑全量离线复验，最后把这一轮的结论写进日志。版本号只在真的落了一轮修复时才前进。

## 三步

```powershell
python scripts/polish_audit.py    # 外部视角挑刺，输出 report/polish-findings.json
python scripts/polish_round.py --label "这一轮修了什么"
```

`polish_round.py` 会重新审计、跑 `offline_check.py`（spec 校验、ECO、4 个案例 review、修复闭环审计、外部视角审计、合规、单元测试、BoardBench、报告构建），并把结果追加到 `report/polish-log.json`。审计本身也已接进 `offline_check.py`，所以每次 CI 和本地复验都会强制挑刺，不依赖“记得手动跑一下”。

## 审计规则（当前）

| 规则 | 挑什么 | 为什么算问题 |
|---|---|---|
| `dead-link` | 文档里的相对链接指向不存在的文件 | 评委点开就是 404 |
| `absolute-path` | 证据 JSON 里出现本机绝对路径 | 换机器不可复现 |
| `stale-spec-hash` | `result.json` 的 spec 哈希与当前 spec 不一致 | 改了 spec 却没重跑，证据是旧的 |
| `failed-checks` | 任一案例校核未全通过 | 基本盘 |
| `review-not-pass` | 记分卡未通过 | 自评都不过，别谈评审 |
| `unknown-cli` | 文档里的 `boardpilot` 子命令不存在 | 复现命令是假的 |
| `version-mismatch` | `pyproject.toml` 与 `__init__.py` 版本不一致 | 发布口径不一致 |
| `cycle-hash` / `cycle-checks` | 修复闭环摘要与第二轮证据对不上 | 闭环证据过期 |
| `untested-modules` | 模块没有直接测试 | 改起来没有安全网 |
| `invalid-demo-spec` | `demo/` 里的演示 spec 自身有错 | 别让演示靠坏输入跑通 |
| `script-syntax` | `scripts/` 里脚本语法错误 | 辅助入口不能是坏的 |
| `doc-path` | README 引用的仓库路径不存在 | 文档漂移 |
| `large-evidence` | 单文件超过 12MB | 仓库会被二进制拖爆 |

## 已跑过的轮次

见 `report/polish-log.json`。第一轮就挑出了两个真问题：`docs/submission-checklist.md` 的演示视频链接写成了 `docs/docs/...`，以及修复闭环 `cycle.json` 把本机 Python 路径和绝对工程路径写进了 `commands`。两者都会让“换台机器复现”失效，已修。

## 和“15 小时 91 个版本”的差别

91 个版本不等于 91 次实质修复，也可能只是小步提交。这套循环的约束是：

- 每轮必须有 `polish_audit.py` 的 error 数下降，或补上一项此前没有的验证；
- 每轮必须全量 `offline_check.py` 通过，不接受“先提交再修”；
- 日志记录每轮的规则集合和耗时，评委会看到的是趋势，不是版本号。

## 局限

- 规则是确定性的，挑不出“交互体验不好”“文案不专业”这类需要人判断的问题；
- 没有接入第二个模型做红队评审（本地没有可用的云端 key）；
- 大 STEP 文件仍是二进制，重跑会改变文件字节。
