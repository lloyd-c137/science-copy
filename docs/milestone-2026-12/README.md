# 开题手记研发阶段收尾包

本成果包审计了原始 Proposal Coach 与当前 science-copy，并汇总至 2026-12-09 的产品、工程和教学评测证据。结论状态为 **MILESTONE_READY_WITH_LIMITATIONS**：阶段性成果可以展示和复现；教学完成判据、教师校准及原生 Agent 接入仍未完成验收。

## 阅读顺序

1. [一页摘要](executive-summary.md)
2. [详细阶段报告](milestone-report.md)
3. [原版与当前版对照](baseline-comparison.md)
4. [架构与工作流](architecture.md) 与 [教学流程契约评审稿](teaching-workflow.md)
5. [评测汇总](evaluation-summary.md) 与 [验证矩阵](validation-matrix.md)
6. [演示指南](demonstration-guide.md)、[汇报提纲](presentation-outline.md)、[证据索引](evidence-index.md)
7. [限制与下一阶段清单](limitations-and-next-phase.md)
8. [教师复核问题](teacher-review.md)

合成汇总图表在 [assets](assets/)；可重算的无敏感汇总数据在 [chart-data](chart-data/)。真实学生资料、案例、逐字稿、Judge 记录及人工校准材料均不在此目录，也不得上传到公开仓库。

## 基线

- 原始仓库：`msh-tutor/proposal-coach`，远端 `main` 当前提交已核实为 `b22e81cc9b4bb715de6bee44d2137638dd2c22df`。
- science-copy 平台 `main`：`105730438284db6f4b4abedf9e947e7bd26da1e5`。
- 当前 Eval 分支开始收尾时：`c7ab251d24315d45dade32fa49a99e36f74b399a`。
- 本成果包只更新 Eval 分支及其既有 Draft PR #2；不合并、不部署、不修改生产 Skill。

## 演示边界

图表是由运行清单与报告生成的静态汇总；架构图为源码对照图。当前没有重新启动服务、OAuth、真实 MCP 或 Hook，也没有伪造产品截图。工作台、配置页及功能入口以真实源码文件和演示指南定位。
