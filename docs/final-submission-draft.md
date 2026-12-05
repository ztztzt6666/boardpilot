# 赛事作品表单草稿

> 用途：立项审核通过后，复制以下内容到官方作品提交表单。这里只是本地草稿，不替代官方提交。

## 表单字段

| 字段 | 建议填写 |
|---|---|
| 赛道 | AI Agent 赛道（Agent / Skill / Workflow） |
| 项目名称 | BoardPilot（板舵手） |
| GitHub 公开仓库地址 | https://github.com/ztztzt6666/boardpilot |
| 项目演示视频 | https://github.com/ztztzt6666/boardpilot/releases/download/v0.6.0/boardpilot-demo.mp4 |
| 模型厂商 | 智谱 GLM-4-Flash（`glm-4-flash`，实测通过 3 个案例；早期运行记录已在证据中标注 `legacy_run`） |

## 立项目标完成情况简述

BoardPilot 已完成 v0.6：围绕嘉立创 EDA 专业版，模型规划器在矩阵中把案例说明转成受 schema 约束的 spec，确定性管线再生成可编辑工程，覆盖器件选型、原理图、PCB、BOM、网表、Gerber、Pick&Place 和 PCB PDF。当前交付 4 个可运行案例：LED 串联最小链路、NE555 无稳态振荡器、电阻分压、Type-C + TP4056 + 555 呼吸灯；案例均保留结果 JSON、原理图/PCB 截图、DRC 结果、网表、BOM 和制造文件等证据。约束锁 `constraints.lock.json` 与增量 ECO 可记录锁定约束、输出改版影响面并拦截违规改动。GLM-4-Flash 实测通过 3 个案例，确定性 reference 基线通过 4 个案例；BoardBench 平均分 1.00，CI 通过。

当前限制：除智谱 GLM-4-Flash 外，DeepSeek / Qwen / Doubao 云端 API 目录为未配置 Key 的 skipped 状态；Agent 宿主记录式适配器已支持无 Key 回放，但尚未保存第二家宿主实测记录，未伪造通过。DFM 受公开版客户端能力限制；实物打样与上电验证尚未完成。复现命令、测试样例、预期结果和证据路径均见 README 与 `evidence/`。

## 参赛话题

```text
#嘉立创EDA AI生态热身赛
```

## 备注

- GitHub 仓库须在评审期间保持公开。
- 视频片尾和 README 均已保留参赛话题。
- Release 页面：https://github.com/ztztzt6666/boardpilot/releases/tag/v0.6.0
- 备用仓库文件页：https://github.com/ztztzt6666/boardpilot/blob/main/docs/boardpilot-demo.mp4
- 备用 Raw 直链：https://raw.githubusercontent.com/ztztzt6666/boardpilot/main/docs/boardpilot-demo.mp4
