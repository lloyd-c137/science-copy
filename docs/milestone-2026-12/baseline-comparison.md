# 原始版本与当前版本对照

## 版本识别

`origin` 是 `msh-tutor/proposal-coach`。只读远端核对显示其 `main` 当前 HEAD 为 `b22e81cc9b4bb715de6bee44d2137638dd2c22df`，与任务给定的历史代理提交相同。因此本报告有 **Exact Original Baseline**，不是代理基线；没有向该仓库推送或修改内容。

science-copy 的平台 `main` 为 `105730438284db6f4b4abedf9e947e7bd26da1e5`。v2 平台的关键提交包括 `6f12121`、`96476b9`、`13898db`、`3e3ad18`、`c1070b1`；Eval 分支当前基线 `c7ab251` 叠加通用评测与 Candidate E。两仓的完整提交和文件依据见 [证据索引](evidence-index.md)。

## 能力差异

| 能力 | 原版实际状态 | 当前实际状态 | 分类 / 证据判断 |
|---|---|---|---|
| A–F 活动教学 | Seed 将兴趣、问题、文献/RQ、框架验证、提案/试讲、教师决定写为详细活动，含成果核对与明确学生/教师责任。 | Seed 正文和七份 Reference 原样迁移，SHA 与原版一致；平台同时具有可配置 Stage。 | **EXISTING + CHANGED**：教学内容没变，配置载体变了。 |
| 动态 Stage | 固定阶段模型，没有 v2 Stage 定义、版本和实例。 | Stage 可配置启用、顺序、文本要求及版本；每个 Branch 持有阶段实例和配置快照。 | **NEW / IMPLEMENTED**；语义完成判据不是动态结构化字段。 |
| Activity-level Steps | 由 A–F Skill/Reference 具体规定。 | 同一组步骤仍在静态 Seed；没有通用、独立持久化的 Step 状态机。 | **CHANGED + REGRESSION_RISK**：教师自定义 Stage 与 A–F 活动没有正式映射。 |
| 成果检查及完成门槛 | 固定流程的 `workflow.py` / `stage_handoff.py` 按 A–F 检查成果字段、关系、双来源、固定 Proposal/Defense 和前序完成等；网站确认与教师决定分离。 | 动态 Stage 的 `requirements` 是自由文本；申请端检查当前阶段状态、学生身份/反思及下一 Stage 顺序，教师再审批。该 API 不解释自由文本，也不调用旧的 A–F `review_readiness` 作为通用门槛。 | **REGRESSION_RISK**：形式审批仍在，语义完成校验没有等价通用替代。属于本阶段关键 SPEC_GAP。 |
| 教师审批 | 固定交接之后由教师审查。 | 阶段推进、回退、分支创建统一走 Review Request；只有负责教师可审批。 | **EXISTING + IMPROVED**：权限流程统一，动态要求的就绪判定仍不足。 |
| Research Branch | 项目主要只有单线研究进度。 | 支持分支、来源关联、快照、回退分支和存档；同项目不同分支隔离。 | **NEW / IMPLEMENTED**；模型/服务端测试支持，不等于生产数据验收。 |
| Worksheet | 以原有成果对象/表单记录为主。 | 可配置 JSON Schema/UI Schema 模板；模板/数据版本、分支/Stage 绑定、修订历史及 AI 操作者来源。 | **NEW / IMPLEMENTED**；实际可用取决于教师配置模板；检查的示例活动有零模板。 |
| 教师 Teaching Skill | 仓库 Skill 与静态分发文件为主。 | Skill Registry 支持教师保存版本、References、Stage 关联和 Agent 动态读取。 | **NEW / IMPLEMENTED**；源代码与隔离环境测试有证据，生产教师配置未审查或修改。 |
| 学生/教师/管理员工作台 | 原版已有网页、学生项目、教师审查、管理功能。 | 原有页面扩展为研究工作台、配置/管理、Agent Connections 和按需分析界面。 | **EXISTING + IMPROVED**；不把既有页面计作新增。 |
| 学习分析 | 有过程记录/评价内容，尚非按需可版本化分析流程。 | 教师可选 Rubric、证据范围并保存有版本的分析结果；不自动评分、不持续后台分析。 | **NEW / IMPLEMENTED**；具体使用与教学效果未验证。 |
| 本地 Agent 接入 | Codex Plugin/本地 Bridge、工作目录和阶段绑定。 | 官方 `agent.md`、Bootstrap Skill、Remote MCP、OAuth/PKCE、长期 Agent Identity、Research Session 与撤销。 | **CHANGED + PARTIALLY VERIFIED**：实现及隔离 HTTP/MCP 测试存在；原生 Codex 全链路仍未通过。 |
| Agent / 人类权限 | 旧会话/插件租约与本地绑定。 | 独立 Agent 身份、Scope、研究会话，正式申请和审批限制在人类端。 | **IMPROVED / PARTIALLY VERIFIED**：有路由/工具/权限回归证据；不等于真实远端客户端验收。 |
| 对话同步 | 本地归档、Pilot History 与 Bridge 同步。 | 增加 Codex Hook 读取真实可见 Transcript、明确授权、幂等及离线补传复用旧归档。 | **CHANGED / NOT VERIFIED**：代码及合成测试存在；真实 Hook Trust / 持续同步未实测。 |
| 数据迁移 | 旧数据库、研究对象和对话归档。 | 增量、幂等新增 v2 表；旧阶段确认保留为 provenance，不提升为教师批准。 | **IMPROVED / PARTIALLY VERIFIED**：迁移与历史数据测试存在，未对生产数据库操作。 |
| Eval / 教学研究 | 有教学情境回归测试，非独立 A/B Eval 平台。 | 有私有 Historical Replay、有限 A/B、Rubric、盲评、流程硬门、证据引用校验和 SPEC_GAP。 | **NEW / IMPLEMENTED**；评测仍探索性、Judge 未教师校准。 |

## 技能对照的核心结论

原版 `skills/research-proposal-coach/SKILL.md` 与当前 `skills/teaching-seeds/research-proposal-coach/SKILL.md` 均为 10,638 bytes，内容 SHA-256 完全相同；当前 Eval 的完整 Skill 运行快照也记录同一 SHA。Git 显示其八份 References 均以 R100 迁移，即逐字节相同。因此 O（原始 Skill）和 B（当前 Seed）是同一教学内容基线，另跑两组不会形成有意义的教学内容对照；远端接入架构的改变不能冒充 Skill 教学效应。

同时，当前连接入口文档/Bootstrap 与 Seed 分离，但完整 Seed 本身仍包含旧 `proposal_read_project`、`stage_session`、`cwd`、`proposal_guide` 和固定 A–F 操作段落。Remote MCP adapter 使用 `research_session_id` 并排除旧入口。此为已确认的文档/接口不一致，离线 Track P 没有真实工具故不能称为客户端运行故障。

Candidate C/D/E 与原版内容的关系：C 保留精简教学原则；D 在 C 上增加动态上下文及按需操作指导；E 在 D 上强化持续压力下的学生自主性、证据连续性、草稿/提交/审批边界、工具回执和 SPEC_GAP 处理。三者都没有恢复原版完整 A–F Activity-level Steps，也没有独立替代动态配置中的活动规范。因此它们依赖教师 Skill/Stage 配置提供当前步骤，不能作为原版流程的完整替代，也不能直接替换生产 Skill。Candidate E 仅有小样本定向合成证据，是否值得试用仍待教师复核。

## 判断边界

- 动态 Stage 提升了教师配置自由度，不代表保留了原版每项完成门槛。
- 教师审批、版本、Branch 隔离和 Worksheet 数据校验是产品/服务端能力；不能代替学生完成独立思考，也不能证明 Tutor 会始终守规。
- 学生/教师/管理员工作台大部分沿用已有界面并迭代，不能将全部界面作为新产品成果统计。
- 截至本轮不对长期学习成果、生产就绪或总体教学效果作因果性判断。
