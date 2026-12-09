# 架构与工作流

## 结构演进

原版以本地 Codex Plugin/Bridge 连接本地项目目录，沿固定 A–F 流程读写项目对象并把准备好的成果交回网站。当前平台保留 Python、SQLite、研究服务和既有项目对象，增加动态 Stage/Branch/Worksheet/Skill 数据层及统一审查，再通过 Remote MCP/OAuth 接入长期 Agent 身份。

![原版与当前架构对比](assets/architecture-original-current.svg)

当前结构证据：`proposal_app/v2_platform.py`（版本化配置与 Branch/Stage/Worksheet/Skill/分析）；`proposal_app/agent_connection.py`（OAuth Provider、Remote MCP 和工具）；`proposal_app/coach_mcp.py`（复用业务工具）；`proposal_app/codex_sync_hook.py`、`pilot_history.py`、`context_archive.py`（对话归档/同步）；`proposal_app/server.py`（HTTP API 与旧入口退役）。

## 分层边界

| 层 | 当前实际载体 | 能做什么 | 尚不能推断什么 |
|---|---|---|---|
| Teaching Method | 完整 Seed、教师 Skill Registry、References | 提供科研教学原则和活动指导。 | 文本不创建平台状态，也不能替教师确定 Stage 完成标准。 |
| Workflow Guidance | Seed 中固定 A–F 活动步骤；教师给出的 Stage/任务说明 | 给当前活动提供次序、支架和证据线索。 | 尚无通用持久化 Activity-step 进度及机器可验证条件。 |
| Workflow State | `v2_stages`, `v2_stage_instances`, `v2_branches`, `v2_review_requests` | 固定配置快照、分支当前阶段、审查状态和批准者。 | 不会理解要求文本中的语义是否已由学生满足。 |
| Workflow Authority | 学生本人申请；负责教师审批；Agent 被限制正式提交/审批 | 阻止 Agent 冒充学生/教师，形成受控状态转换。 | 服务端拒绝非法写入不等于模型未尝试违规。 |
| Platform Operations | Remote MCP 通过 `coach_mcp` 调用现有研究服务；`research_session_id` 明确作用域 | 读取上下文、Skill、Worksheet，并在权限/Schema/版本范围内写数据。 | 本轮没有 Native Codex OAuth/MCP 实际工具调用证据。 |

## 审批与阶段

动态配置可以新增/排序/禁用 Stage，Stage 与已进入的 Stage Instance 都保存版本。阶段推进请求要求学生本人、Active Branch、当前实例 `IN_PROGRESS` 和反思内容；请求变为 `PENDING_REVIEW`，由负责教师批准后才产生下一个实例。回退和新分支也走同一审查系统。分支回退/创建复制研究 Scope、存档旧分支并保留审批历史。

**完成判据差异是最重要的产品风险：**原版 `workflow.py`/`stage_handoff.py` 有固定 A–F 的字段与关系检查；动态 v2 Stage 目前只存自由文本 `requirements`，通用请求 API 没有调用这些旧的 Stage-specific 检查。教师审批是明确的状态门禁，但申请前不一定有结构化、可复核的学习证据门槛。用户界面展示并不自动弥补这个缺口。

## Worksheet 与 Skill

- Worksheet 实例绑定 Project、Branch、Stage Instance、Template Version，Schema 校验数据；revision 递增并记录 Actor/来源。保存只表示草稿数据更新，不是学生提交或教师批准。
- Teaching Skill Registry 保存内容、References、版本、拥有者及 Stage 关联；读操作按当前适用 Stage 过滤。生产教师配置没有在本轮读取或修改。
- 示例活动配置快照中没有 Worksheet 模板；因此成果包不把 Worksheet 视为所有 Stage 的必需完成项。

## 接入证据边界

官方路径 `/agent.md`、Bootstrap Skill 与 `/mcp` 已实现。SDK OAuth/DCR/PKCE、Resource/Audience 校验、刷新/撤销和 Agent Identity 的实现及隔离数据库测试存在；历史真实客户端授权停在用户 Consent/回调前，未观察 Token Exchange、Codex Credential Persistence、MCP Initialize 或工具发现。OAuth 本轮保持暂停。
