# 参赛提交清单

> 赛事：嘉立创EDA AI 生态热身赛
> 话题：`#嘉立创EDA AI生态热身赛`
> 截止：2027-02-12

## 已完成（本地）

- [x] 赛事期间新立项、新仓库（2026-12-03 初始化）
- [x] 中文 README
- [x] 验收表（能力 / 标准 / 状态 / 证据）
- [x] 4 个可运行测试案例（`cases/01`、`02`、`03`、`04`）
- [x] 每个案例的真实产物与证据（`evidence/`）
- [x] 原理图 DRC（案例 01/02/03/04 均 0 error）
- [x] PCB 创建、布局作业、布线作业与 PCB DRC（案例 01/02/04 通过；04 首轮极速布线触发 DRC 闸门后自动重试）
- [x] Gerber / Pick&Place / PCB PDF 制造文件
- [x] 每个案例的 `.eprj3` 工程归档：`evidence/<case>/*_eprj3.zip`
- [x] 约束锁 `constraints.lock.json` 与增量 ECO（含单元测试）
- [x] ECO 允许改版与违规改版证据：`evidence/eco/eco-report.json`、`evidence/eco/violation-report.json`
- [x] 改版计划证据：`evidence/eco/revision-plan.json`（原始需求、影响面、复验项、约束冲突）
- [x] 离线验收记分卡：每个案例固化 `review.json`，汇总运行记录、校核项、导出证据、归档完整性、制造检查和模型矩阵记录
- [x] 单命令离线复验：`python scripts/offline_check.py` 不依赖 EDA 客户端即可复跑 review、ECO/BoardBench 证据一致性、合规、测试和报告；CI 上传 `report/` 制品
- [x] spec 离线预检：重复位号/网络、未知引脚、引脚短接、no-connect 冲突和板框尺寸等问题在打开 EDA 前阻断
- [x] 失败运行证据：管线异常时仍写入 `result.json`，记录错误类型、错误信息、会话和耗时
- [x] DRC/DFM 问题回灌：`boardpilot feedback` 结构化诊断、影响对象、锁定项保留要求和规划器修复提示
- [x] 修复复验计划：`boardpilot repair` 绑定原始诊断、候选 spec、约束影响面和第二轮独立证据复验命令
- [x] 修复闭环实跑：`evidence/repair/` 记录真实失败轮、计划、第二轮 38/38 复验与 `cycle.json` 摘要，`scripts/check_repair_cycle.py` 离线审计
- [x] 复现说明（`docs/reproduction.md`）
- [x] 架构说明（`docs/architecture.md`）
- [x] 演示视频脚本（`docs/demo-script.md`）
- [x] 多模型矩阵模板（`docs/model-matrix.md`）
- [x] 本地 git 提交（真实开发记录起点）
- [x] GLM-4-Flash 实测通过 3 个案例（多模型矩阵，2026-12-04）
- [x] 证据路径兼容新克隆仓库：合规检查与 `verify` 会按仓库相对路径回退查找产物
- [x] 模型矩阵记录模型配置、运行命令、请求模型、时间戳和用量字段；早期 GLM 记录标注 `legacy_run`

逐项对照见 [contest-mapping.md](contest-mapping.md)。

## 待完成（需要账号/人工）

- [x] 已在赛事页面提交报名立项并通过审核（2026-12-07）
- [x] 创建 GitHub 公开仓库并推送：https://github.com/ztztzt6666/boardpilot
- [x] 演示成片已保存到仓库：[`docs/boardpilot-demo.mp4`](docs/boardpilot-demo.mp4)（片尾包含复现命令、适用边界和隐私说明）
- [x] 演示视频已通过公开 GitHub Release 附件和仓库文件页提供 MP4 下载链接，评审期间无需特殊权限即可获取
- [x] 视频片尾与 README 均保留话题 `#嘉立创EDA AI生态热身赛`
- [x] README 已回填仓库内成片公开链接（未使用第三方视频平台）
- [x] 立项审核通过后，已在赛事作品表单提交 GitHub 仓库地址、视频链接、完成情况和模型厂商（2026-12-07）

## 推送 GitHub

先在 GitHub 创建空仓库（不要勾选 README），然后：

```powershell
cd boardpilot
git remote add origin https://github.com/<你的账号>/<仓库名>.git
git push -u origin main
```

## 后续加分项

- 多模型矩阵：补充第二家及以上真实厂商，同一版本 + 同一测试集，保留运行日志；
- 修复闭环：已补一次真实第二轮 EDA 复验；下一步把规划器输出自动接回管线，并支持约束内局部重排；
- 实物打样与上电视频。

## 注意

- 每位参赛者仅可报名一次、仅可提交一个项目、仅可选择一个赛道；
- 嘉立创集团员工不得参赛；
- 开发记录必须真实、连续，禁止临近截止一次性上传。
