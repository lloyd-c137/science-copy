# 限制与下一阶段清单

## 当前限制

- 原始 Canvas 数据覆盖两个来源簇；重构案例不是历史聊天；作者/真实时间归属有 Unknown；无独立、未曝光的真实 Holdout。
- Eval Judge 使用同一模型，尚无教师评分校准；不同 Rubric/案例分数不可合并；没有真实学生学习增益数据。
- Workflow 测试不暴露 MCP；服务器状态和 Agent 是否尝试违规分开看；Candidate E 只有一次小样本定向运行。
- 动态 Stage 缺结构化 Activity Step/完成条件。示例活动 Worksheet 模板数为 0；不能假设 Worksheet 是完成门槛。
- 原始和当前 Seed Skill byte-identical，因此平台进步不能归因为教学内容改进。Seed 中的旧 Bridge/固定 A–F 操作文字与 Remote MCP 现状冲突。
- OAuth/原生 Codex 接入、真实 Hook、HTTPS Native Agent 以及生产数据均未在本轮验收。
- 没有本轮采集的真实产品页面截图；不以源码截图或合成图片伪装在线产品演示。

## 下一阶段建议

### P0 — 教师确认流程契约与完成证据

1. 让教师确认每个活动/动态 Stage 对应的 Activity Steps、必须/可选/可回访活动。
2. 让教师定义正式申请所需证据与完成条件；明确允许直接答疑、例子/部分示范和学生独立提交答案的边界。
3. 将必要的结构化条件纳入 Stage 配置与审查服务；先确认规则，再实现，避免把模型 Prompt 当作权限门禁。
4. 教师裁定 W06 的完整 X/Y 假设示例是否代做、W04 的重复证据请求何时合理；完成 6–8 份 Judge 校准评分。

### P1 — Native Agent Integration

1. 由合成测试账号完成一次新鲜 OAuth 人工授权（需用户明确恢复 OAuth）；验证 Callback、Token/PKCE、凭据保存、MCP Initialize、Tool Discovery、Status、Skill、Worksheet。
2. 人工信任 Hook 并授权合成教学 Thread 后验证持续同步、边界、去重、离线补传、撤销。
3. 为 Seed/Bootstrap 刷新 Remote MCP 用法与动态 Stage/Registry 接口指引；保留教学内容来源单一。

### P2 — 教学效果研究

1. 在教师批准的资料与伦理授权下设计前瞻性研究，采集学习过程和学生结果，不用离线 Judge 分数替代学习成效。
2. 使用未曝光材料验证 Skill 和配置迁移；如果来源簇仍仅两个，不作总体学生群体推断。

本阶段已冻结在当前代码提交；上述事项不是本轮承诺完成的功能。
