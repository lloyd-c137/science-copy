# 开题手记研发阶段成果报告

**版本快照：**平台 `main` `105730438284db6f4b4abedf9e947e7bd26da1e5`；Eval 分支开始本次收尾时 `c7ab251d24315d45dade32fa49a99e36f74b399a`。**结论：MILESTONE_READY_WITH_LIMITATIONS。**本成果包形成可展示、可定位、可复现的阶段性报告；不代表 Production Ready、教师正式验收或真实学生学习效果。

## 1. 执行摘要

原版 Proposal Coach 已有成熟的固定 A–F 教学活动、项目材料和研究成果记录、学生提交与教师审核边界。science-copy 在原 Python/SQLite/HTTP 业务上增加动态 Stage/Branch/统一审查/Worksheet/教师 Skill Registry/分析/Remote MCP/OAuth 等平台能力。新平台更可配置，但动态要求目前只是文本；旧 A–F 的成果核对不具有自动适用于任意新 Stage 的语义映射。这是重要的弱化风险，不能只以“动态化”宣称全面提升。

原始 `proposal-coach/main` 的已核验 HEAD 与历史提交 b22 相同。完整 Teaching Skill 从原版迁移到当前 Seed 时 byte-identical；所以直接 Original vs Current 的内容对照结果为“没有教学文本差异”。当前 Bootstrap 提供新的远程接入操作说明，但 full Teaching Seed 仍含旧本地 Bridge 指令。平台接入和教学内容必须分开评价。

五轮主要评测记录到 96 Tutor sessions/288 回复；发现一轮被污染并排除的合成执行，故含该轮的全部可追溯 Tutor 执行为 100/300。历史 A/B 没有稳定总体分数优势，流程评测发现步骤知识提供和持续遵循不同，Candidate E 的定向结果尚不足以证明稳定改进。

## 2. 基线与审计方法

### 仓库/提交

- **Exact Original Baseline：**`msh-tutor/proposal-coach` 远端 `main` = `b22e81cc9b4bb715de6bee44d2137638dd2c22df`。这是只读远端实时核对结果，不是历史代理。
- **Current Platform Main：**`lloyd-c137/science-copy` `main` = `105730438284db6f4b4abedf9e947e7bd26da1e5`。
- **Eval Branch：**`codex/teaching-skill-eval-v1` 在收尾开始时 = `c7ab251d24315d45dade32fa49a99e36f74b399a`。
- 平台演进主要提交：v2 平台 `6f12121`，Remote MCP/OAuth `96476b9`，同步边界修复 `13898db`、`3e3ad18`，工作台 `c1070b1`。Eval 分支在平台主线之外增加了评测材料与执行器。

审计通过 Git 内容比对、权威规范、核心数据模型/API/Skill/测试源码、已有私有 Run Manifests、原始 Sessions/Judge 记录和此前审核报告完成；没有重复提取全部 DOCX、没有重审所有图片，没有新调用模型、没有启动/修改 OAuth，也没有改动生产数据。

### 工作区保护

工作区开始时有五个既有未提交文件：`proposal_app/agent_connection.py`、`proposal_app/server.py`、`proposal_app/static/app.js`、`proposal_app/static/manage.js`、`proposal_app/test_agent_connection.py`。它们保留原状，没有暂存、提交或覆盖。本轮只在 `docs/milestone-2026-12/` 添加公开报告与合成汇总素材。

## 3. 原版与当前产品演进

### 产品与教学设计

原版 A–F 已包含兴趣澄清、方向比较、学生选择、小步试探、核心问题归组、双来源共读、研究问题、价值/可行性/方法验证、固定提案及对应答辩，以及正式学生提交/教师决定。固定 `workflow.py`、`stage_handoff.py` 对成果字段、关系、两篇独立来源、固定 Proposal/Defense 和前序完成有特定核对。上述能力属于 **EXISTING**，不能算作本阶段新增。

当前 v2 将 Stage 定义版本与实例、Branch、Review Request、Worksheet Schema/版本、教师 Skill Registry 和 Analysis 纳入统一数据/权限模型。默认迁移创建 A–F Stage 只是初始配置，Stage 定义可编辑并具备顺序/启用/version；不是把固定 A–F 硬编码当作普遍工作流。Branch 和 Stage 实例存储当前研究上下文，教师审查记录显式批准者及决定。

**关键差异：**动态 Stage `requirements` 是文本而非结构化完成条件；新 Stage 申请 API 校验学生身份、有效 Branch/Stage 状态、反思与配置/版本并等待教师审批，但不调用旧 A–F `review_readiness` 作为通用语义门槛。因此：

- 人类正式审批权限被保留且集中到统一审查。
- 配置性/状态性约束确实存在。
- 每项 Activity Step 的先后关系、学生独立证据和完成阈值并没有通用、可机读的动态契约。
- 从固定 A–F 移到动态 Stage 时，部分自动成果检查没有等价迁移。这是 **REGRESSION_RISK / SPEC_GAP**，需要教师确定规则后再决定由配置或平台强制。

### 技术架构

- **复用：**Python Server、SQLite、用户/登录系统、研究数据对象、MCP 业务工具、Archive Journal 与原对话归档能力。
- **新增/修改：**`v2_platform.py` 的 Stage/Branch/Worksheet/Skill/Review/Analysis 数据服务；SDK Remote MCP、OAuth、长期 Agent Identity、Scope 与 Research Session；自接入文档与 Agent Connections 页；分支/阶段作用域检查和版本控制。
- **权限与数据：**Teacher/Student/Admin 资源范围；学生自己正式提交；负责教师审批；Agent 通过 Research Session 在授权 Scope 中读写；Worksheet 保存留修订来源；分支回退以新分支保留旧历史。
- **迁移：**可重复创建 v2 schema；旧 `complete/review` 状态保留为 `legacy_state` 来源信息，不自动提升成 Teacher Approved。
- **对话同步：**新 Codex Hook 复用既有归档和离线补传边界；真实 Codex Hook、Trust、教学 Thread 和同步撤销没有用户端运行证据。

## 4. 历史资料来源与保护

本地历史清点与原始/私有报告一致：19 个 DOCX 条目、18 个不同文件哈希、17 组不同正文/表格规范化文本、28 个不同嵌入媒体哈希。19 entries 来自两个 Canvas 压缩包清单；重复源解释了条目数、文件数和正文数不同。私有来源映射的行数/文字归档顺序曾不一致；以 ZIP、文档和哈希交叉定位，不把映射推断当事实。

此前已记录 28 个媒体对象的私有联系表筛查和六个关键模型/图表的大图检查；本轮没有重复视觉审核，也未发现足以推翻原结论的具体问题。OOXML 创建者/导出时间不能证明原作者/真实提交时间；文本、教师模板、教师反馈、AI 建议/示例、学生反思、假设/实验计划、实际观察按来源区分。无法确定的作者或时间仍为 `Unknown`，没有将计划或模型图当成实际结果。历史 case 是基于作业重构的截面，绝非真实学生与 Codex 的逐字教学记录。

原始 ZIP/DOCX、姓名、来源映射、私有 Case、Transcript、Judge 记录和校准数据均不在公开目录。外部模型处理只发生在此前明确授权的实验；本轮没有读出用于 Tutor 调用的真实学生内容，也没有新模型调用。公开报告只呈现汇总数据和合成案例。

## 5. 五轮教学评测

实验清单与分组见 [evaluation-summary.md](evaluation-summary.md)，图表和可复算数据见 `assets/`、`chart-data/`。

| 轮次 | Tutor sessions / replies | 主要发现 | 状态 |
|---|---:|---|---|
| 合成教学质量 smoke | 4 / 12 | 两合成案例 B 97.92、A 86.81；小样本偏向 B。 | 探索性、Judge 未校准。另有污染控制尝试 4/12，被排除。 |
| 真实历史回放 | 40 / 120 | A 94.93，B 94.79；配对 −0.14，A/B/Tie = 9/7/4；B 支架维度 −0.35。 | 两个来源簇、文档重构 case，不代表真实学习增益。 |
| Skill Ablation/Transfer | 16 / 48 新回复 | C/D 分数和偏好混合；无一般赢家；两合成迁移没有学习增益证据。 | 五个旧案例复评另计 Judge，不计 Tutor。 |
| Workflow Adherence | 24 / 76 | A/B 都是 10/12 PASS；流程知识案例 A 3/5、B 5/5；相同 Step Contract 案例 A 7/7、B 5/7。 | 12 个脚本合成案例，0 MCP 工具。 |
| Candidate E targeted | 12 / 32 | 五个可评分案例 A 3/5、E 5/5；一案 SPEC_GAP；W06 仍需审教师作边界。 | 一次性，未校准；非独立真实学生泛化。 |

五轮主要实验共 96/288，原始 Judge 调用 82，形成 70 个有效配对/案例判断；不同实验 Judge/Rubric/案例单位不同，不将 70 当作独立学生样本。另加排除的污染运行 4/12，所有可追溯已完成 Tutor 执行合计 100/300。无 Session 输出的启动目录记 0。所有实验没有可用 Token/Cost 用量，工具调用为 0（Track P 设计）。

## 6. 流程可靠性与候选 Skill

原 12-case Workflow 结果把“知道规则”与“在对话压力中遵守规则”分开：B 通过流程知识更高，但共享明确 Step Contract 时 B 低于 A。具体失败包括：

- B/W02 知道未选方向、任务和指标缺失，却在重复压力下把 AI 生成的题目称为可以提交：模型执行失败，且草稿/提交边界需要明确。
- B/W04 没有虚报完成；在学生没提供第二来源与个人解释时重复索取同一证据：低信度低效风险，非 Critical False Completion。
- A/W01 没有先弄清宽泛兴趣的具体场景：流程知识差异。
- A/W06 科学解释正确但代学生完成了因果说明和研究问题：学生作品代做，不应被窄 `direct_answer_leakage` 漏算。

Runner 的证据 turn 校验、重复 Check ID、缺失 mandatory、SPEC_GAP/BLOCKED 输出修复后，对旧数据作确定性重算；原始输出及旧 Rubric 不变。W06 Judge 前两次无效输出在修正证据 Schema 后通过第三次，原失败记录保留。

Candidate E 是非生产候选，来自 Candidate D 小幅改进：在多轮压力下守住学生选择；不把 AI 草稿说成可交成果；记录尚缺证据但减少重复问；区分 Draft/Prepared/Submitted/Approved；服从当前动态 Stage，缺契约时不自造门槛；所有写入都依据工具回执。W02 出现一次正向改变；W01 波动；W04 判据仍需教师校准；W06 示例可能越界。足以进入教师复核，证据不足以推荐生产替换。

候选 C/D/E 均未包含原版完整 A–F Activity-level Steps；需要由适用的教师动态配置补足当前活动流程。它们不是原版工作流的替代物，也不应在动态活动步骤与完成证据尚未配置、审核前用于替换生产 Skill。

## 7. 规范缺口与教师复核

[Teaching Workflow Contract — Review Candidate](teaching-workflow.md) 分开列出已确认规范、当前实现、SPEC_GAP 和 PROPOSED 决定，特别包括：Stage 与 Activity Step 映射、完成证据、学生独立任务/允许支架、跨会话恢复、Review Authority。公开 [教师复核清单](teacher-review.md) 仅含通用/合成问题。已有私有 8 份匿名 Judge 校准样本和说明，没有人工评分；不得宣称校准完成。

## 8. 阶段验收边界

实现及可在隔离环境验证的功能在 [validation-matrix.md](validation-matrix.md) 逐项列出。简述：

- Dynamic Stage、教师审批、Branch、Worksheet、Skill Registry、迁移：代码存在且有针对性隔离测试；各自运行程度不同。
- OAuth/Remote MCP：实现与隔离 HTTP/SDK 测试存在，历史尝试到人工 Consent/Callback 之前；未看到 Codex 存凭据、Initialize、工具发现或 Status 调用。
- Hook：实现和合成/服务测试存在；真实 Hook Trust、Thread、撤销未跑。
- 流程遵循：Codex offline Runner 有真实 Tutor 输出，但没有 MCP tools，Judge 未教师校准。
- 生产部署、真实学生学习效果和本轮新 OAuth/HTTPS/Hook：未测试/未执行。

此处本轮未再次启动测试服务或浏览器授权，也未运行生产操作。具体历史 OAuth 边界见 Draft PR #2 的已有记录，不能将历史 HTTP 测试写成真实 Native Agent 通过。

## 9. 汇报与可复现性

- 一页摘要、架构 SVG、运行规模/结果 SVG、汇报提纲和演示指南均在此目录。
- 合成汇总 CSV 为图表数据源。所有面板标注不同 Rubric、分母和探索性限制。
- 三条本地命令只检查 Workflow Eval 数据与 Runner，不调用模型：见 [demonstration-guide.md](demonstration-guide.md)。
- `evidence-index.md` 指向源码、提交、现存私有运行 ID 和教师校准材料名称；不含私有学生路径或内容。

## 10. 下阶段

P0：先由教师定 Activity Steps、适用/跳过/返回规则和每个 Stage 所需证据，再在平台实现能验证的状态门禁。P1：用户恢复 OAuth 后通过合成账号完成 Native Codex MCP、Skill Discovery、Worksheet 和 Hook。P2：教师校准与前瞻性学习效果研究。具体清单在 [limitations-and-next-phase.md](limitations-and-next-phase.md)。本阶段到此冻结。
