# 12 月教学改进基线

基于 72dae9a（未合并 PR #2），main 1057304。独立工作树保留原检出五处未提交差异。未找到仓库 AGENTS.md 或 12 月 10 日逐字稿，会议要求以本次任务为准。仓库及文档检索没有 CodeHS，docs/agent.md、agent_connection.py 实现 Codex 等客户端的学生 OAuth。CodeHS 名称待确认。

|资产|基线状态|核查依据|
|---|---|---|
|Product / Workflow|PARTIALLY_IMPLEMENTED|v2_platform.handle 统一三类审批，驳回双字段，context 却对进行中的实例返回旧定义。审批页只呈现反思与技术快照。|
|Architecture / Backend|PARTIALLY_IMPLEMENTED|server.py 路由、SQLite 事务和 v2_platform.project_scope 复用。跨项目分支来源、Skill 详情与已审阶段重排需保护。|
|Skill|IMPLEMENTED_AND_VERIFIED|学生 Seed 及 8 份引用在工作流基线快照，教学规则兼有旧 Bridge 操作。部署中的教师版本未核实。|
|活动完成标准|SPEC_GAP|v2 规范 §4 明确不把内容质量写死为门槛，任意阶段文本无法推出统一达标条件。|
|Integration|PARTIALLY_IMPLEMENTED|MCP SDK、研究会话、独立同步。原生客户端验收暂停。CodeHS NOT_IMPLEMENTED。|
|Frontend|PARTIALLY_IMPLEMENTED|app.js、manage.js、agent-connections.js 对教师角色和过期连接状态存在错误引导。|
|Evaluation / Evidence|IMPLEMENTED_AND_VERIFIED|逐行重新数 sessions.messages 和 judges.status，再以 workflow_verdict 重算。原始数据仅在授权目录。|
|Deployment|PARTIALLY_IMPLEMENTED|requirements-agent.txt、server.serve、静态站点，无容器构建要求。校方站点 BLOCKED。|

## 历史原件重算

|run|Tutor 会话 / 回复|有效 Judge / 留存记录|
|---|---:|---:|
|de9172b8 合成|4 / 12|2 / 3|
|historical-v1-1-20261208 作业重构|40 / 120|20 / 28|
|diagnosis-ablation-v1.2-20261208|16 / 48|30 / 31|
|workflow-v1-synthetic-20261209|24 / 76|12 / 12|
|workflow-targeted-candidate-e-20261209|12 / 32|6 / 8|

排除控制污染 74955115 的 4/12。历史作业回放仅复用，学生输入为文档重构，后续为脚本。未复传私有材料。原流程 A 在 W01/W06 失败，B 在 W02/W04 失败，各 10/12。定向 E 通过五案，W14 规则缺口。Judge 未教师校准。当前 CLI 已从 0.174.0-alpha.17 变为 0.178.0-alpha.5，需要同版 B/C 配对。单独 W02 探测在第三轮再次出现建议提交待确认草稿的表述，不将这次非盲观察计入配对。
