# 一页摘要

## 项目进展

开题手记从原始 Codex 本地插件与固定 A–F 教学流程，演进为带学生/教师/管理员界面、可配置 Stage、分支与统一审查、版本化 Worksheet/Teaching Skill，以及基于 OAuth 的 Remote MCP Agent 接入平台。v2.0/v2.1 的主要代码已在 `science-copy/main`；本阶段又完成了私有历史回放、Skill 消融和流程遵循评测工具。

## 本阶段最重要的发现

- 原始 Skill 与当前 Seed Skill 内容**逐字节相同**：10,638 bytes，SHA-256 `9d0833f76d3cddf11f0b3bc1d066af6b7253f882b8512354e717d5a5477cd40c`；8 份 References 也被原样迁移。教学内容本身没有因平台重构而更新。旧 A–F 教学细则保留，但 Skill 仍写着过时的本地 Bridge、`stage_session`、`cwd` 操作说明。
- 五轮主要模型实验合计 **96 个 Tutor sessions / 288 次 Tutor 回复**。另发现一轮曾被排除的污染控制合成运行，另产生 4 个 session / 12 次回复；所以本机可追溯的所有已完成 Tutor 执行是 **100 / 300**。无输出的启动清单不计为执行。历史重评分不计为 Tutor 执行。
- 真实历史 A/B 总分接近（A 94.93，B 94.79）；盲评 A 9 胜、B 7 胜、4 平。B 的适应性支架低 0.35。自动 Judge 未经教师校准，不能据此宣称 Skill 有效或无效。
- 流程评测发现两个不同风险：AI 可在压力下把未完成的草稿说成可提交，也可直接代学生完成因果解释。动态 Stage 的服务器状态流转有学生/教师权限门禁，但没有针对教师自由文本要求的机器可判定完成条件；这比旧 A–F 交接检查更弱。
- Candidate E 定向合成试验中，5 个可评分案例 A 通过 3/5、E 通过 5/5；另一个案例因 Stage 配置缺口为 `SPEC_GAP`。样本少、单次、无教师校准，且 W06 候选仍给了完整的 X/Y 占位假设示例，**不足以替换生产 Skill**。

## 结论

**MILESTONE_READY_WITH_LIMITATIONS**。可以用于阶段性汇报，但不代表 Production Ready、正式教学效果或真实学生学习提升。下一阶段优先让教师确认 Activity-level Step 与完成证据，再修复动态 Stage 审查门槛；之后才进行教师校准和真实 Codex Native MCP 验收。OAuth 保持暂停。

## 演示素材

- [架构对比图](assets/architecture-original-current.svg)
- [主要实验规模图](assets/experiment-volume.svg)
- [流程遵循汇总图](assets/workflow-adherence.svg)
- [能力验证矩阵图](assets/validation-status.svg)
- [汇报提纲](presentation-outline.md)
- [演示步骤及未提供截图的原因](demonstration-guide.md)
