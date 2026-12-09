# 验证矩阵

| 能力 | 状态 | 已有证据 | 边界/未完成 |
|---|---|---|---|
| 动态 Stage 配置、版本快照 | IMPLEMENTED / PARTIALLY VERIFIED | `v2_platform.py` Stage/Stage Instance API、迁移及平台测试；Stage 与要求版本进入 context。 | 自由文本 requirements 没有通用完成判据；不代表真实教师配置已通过用户验收。 |
| 负责教师 Stage 审批 | IMPLEMENTED / VERIFIED IN ISOLATED TEST | 角色/活动范围校验、revision/config 快照复核；Agent 不能正式提交/审批；已有 `test_v2_platform.py` / Agent integration 测试。 | 非生产数据库；审批 UI 真实角色端到端未在本轮重新操作。 |
| Research Branch/回退/隔离 | IMPLEMENTED / VERIFIED IN ISOLATED TEST | Branch/Snapshot/归档与权限测试。 | 不代表生产研究数据迁移或所有业务历史已逐项审计。 |
| Worksheet Schema/版本/修订 | IMPLEMENTED / VERIFIED IN ISOLATED TEST | 模板版本、Branch/Stage 绑定、乐观版本、actor/source revision；isolated MCP/API 集成测试。 | 可用性需教师先配置模板；Native Codex 实际写入未通过。 |
| Teacher Skill Registry/动态读取 | IMPLEMENTED / PARTIALLY VERIFIED | Registry 存储版本/References/Stage link；代码与 MCP 工具契约存在；先前隔离测试读取工具。 | 未在真实 Codex Native MCP Session 自主发现并获取教师配置。 |
| 历史数据迁移 | IMPLEMENTED / VERIFIED IN TESTS | 幂等迁移、旧阶段确认保留为未验证 legacy provenance，测试覆盖。 | 未修改/操作生产数据库；本轮未重复跑迁移测试。 |
| OAuth Provider / Agent Identity | IMPLEMENTED / PARTIALLY VERIFIED | MCP SDK OAuth/DCR/PKCE/Resource 校验、刷新轮换/撤销和 Consent；单元/HTTP 隔离测试。 | Native Codex Consent→Callback→Token→持久化链路未完成，OAuth 暂停。 |
| Remote MCP Streamable HTTP | IMPLEMENTED / PARTIALLY VERIFIED | `/mcp`、OAuth Discovery 和隔离 Python HTTP/MCP 测试。 | Codex 初始化、工具发现、Agent Status 真实调用未在本轮完成。 |
| 官方 Bootstrap/自接入 | IMPLEMENTED / PARTIALLY VERIFIED | `/agent.md`、`/skills/research-tutor/SKILL.md` 路由及内容；工作台页面/代码。 | Codex 原生下载安装/自动发现流程未在本轮重验。 |
| Conversation Sync/Hook | IMPLEMENTED / NOT VERIFIED WITH REAL CLIENT | Codex Hook、显式授权、幂等上传/归档和旧测试存在。 | Codex Desktop Hook 信任、真实教学 Thread、离线补传及撤销未实测。 |
| 按需学习分析 | IMPLEMENTED / NOT VERIFIED IN REAL TEACHER WORKFLOW | Rubric/Analysis 版本模型、教师权限路由与 UI 源码。 | 未运行真实教师分析；不自动评分。 |
| 教学内容遵循 | PARTIALLY VERIFIED / EXPLORATORY | 12-case A/B 流程运行和 6-case Candidate E 定向运行。 | 只测预写合成脚本；Judge 未教师校准；无真实 MCP 状态转换；无真实学生效果。 |
| Activity Step 完成语义 | NOT IMPLEMENTED AS A GENERIC DYNAMIC CONTRACT | 原版 A–F 有 handoff/completion checks；当前契约记录自由文本 Stage。 | 需教师定义要检查的活动证据；不得把缺口误报为功能通过。 |
| 生产部署 / 生产 OAuth / 生产 Hook | NOT TESTED / NOT DONE | 本轮未做。 | 明确超出阶段性成果验收范围。 |

`VERIFIED IN ISOLATED TEST` 不代表 Production Verified，也不代表用户界面/真实 Agent 完整链路。流程模型的硬拒绝成功时，仍需单独看模型是否尝试违规。
