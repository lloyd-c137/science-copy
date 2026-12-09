# 可复现演示指南

## 展示素材

- 用 [原始版与当前版架构图](assets/architecture-original-current.svg) 讲清本地 Plugin → Remote MCP、固定流程 → 可配置 Stage 的变化。
- 用 [实验规模图](assets/experiment-volume.svg) 说明主要运行数量和被排除的控制污染尝试。
- 用 [流程遵循图](assets/workflow-adherence.svg) 展示 A/B 两种场景以及 Candidate E 小样本结果。
- 以源码展示学生工作台：`proposal_app/static/app.js`、`proposal_app/static/research-workspace.css`。
- 以源码展示教师/管理员工作台：`proposal_app/static/manage.html`、`manage.js`、`teacher-manage.js`、`settings.html`。
- 以源码展示 Agent Connections：`proposal_app/static/agent-connections.html`、`agent-connections.js`。
- 以源码展示动态配置/服务：`proposal_app/v2_platform.py` 与 `proposal_app/agent_connection.py`。

## 演示顺序

1. 先解释“教学规则”和“平台状态/权限”的区别。
2. 展示一条从动态 Stage context → Student Tutor → 研究证据 → 学生申请 → 教师审批的流程图。此处为契约示意，不播放虚构成功页面。
3. 展示真实合成 Workflow transcript 的逐案结果和 hard gate。原始 transcript 不进公开仓库；若需要播放，请在受控本地目录内展示并标注 `Synthetic scripted case`。
4. 对照原版 A–F 的 completion checks 与 v2 动态 Stage 的文本要求，讨论 `SPEC_GAP`。
5. 展示验证矩阵和下一阶段 P0/P1/P2。

## 可复现的本地评测检查

在仓库根目录执行：

```sh
python3 -m evals.teaching.run self-check
python3 -m evals.teaching.run validate --dataset evals/teaching/workflow_cases_v1.jsonl
python3 -m evals.teaching.run validate --dataset evals/teaching/workflow-targeted-v2.jsonl
```

这是评测数据/Runner 静态自检，不会重跑模型，也不是平台 MCP 演示。

## 当前不能演示的链路

当前未创建现场截图，也未重启任何测试服务/OAuth。Native Codex OAuth、MCP 初始化/工具发现、真实 Worksheet 写入、Hook Trust 和持续同步均不展示为通过。若下一阶段需真实客户端演示，先备好隔离测试数据库和 HTTPS、教师/学生合成账号，并由用户亲自在授权/信任页面操作。
