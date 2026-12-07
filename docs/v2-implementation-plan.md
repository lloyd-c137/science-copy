# 开题手记 v2.0 · 产品与技术实现规范

日期：2026-12-07
基线：science-copy main @ b22e81cc9b4bb715de6bee44d2137638dd2c22df（v1.0，文档标记 Research Coach 1.3.15）。
用户已确认 science-copy 与 msh-tutor/proposal-coach 一致。本规范只在 science-copy 提交。
本文件是本轮目标行为的权威规范；旧文档、旧 Skill、测试和代码与之冲突时，以本文件为准。具体表名、路由名、模块拆分为建议，允许按现有代码最小化调整，不允许改变已确认产品行为。配套执行指令见 [Codex 长程 Goal](v2-codex-goal.md)。

## 1. 产品目标及范围

将固定 A–F 流程升级为教师可动态定义、学生自主推进、AI 参与交互的通用科研教学平台。
保留现有 Python Server + SQLite + 原生 JavaScript Web UI + 本地 Codex/Research Coach 插件 + MCP；不重写、不引入微服务、不因本次需求换数据库或框架。Web 与 MCP 共用服务端业务规则、状态与权限。

已确认：
- 动态 Stage；统一阶段对象/状态校验；Task 仅是教学说明/Skill 内容，没有独立任务状态或门槛；每个 Stage 都由学生主动申请、教师审批，反思必填；驳回须理由和改进建议。
- 默认一条研究分支；平台原生支持多条活跃分支；回退、新增分支均须学生申请、教师批准。回退必须说明理由，批准后存档原分支并从目标阶段开启新分支；旧研究数据和审批完整保留、学生可访问和复用。
- 通用动态 Worksheet：教师模板库与阶段关联、同模板多实例、模板版本隔离、AI 通过 MCP 直接填写，无需逐次确认，学生手填与 AI 共用数据。记录每次修改的时间、内容、操作者。
- 教师拥有教学配置、观察、反馈与流程管理权限，不直接编辑学生成果。
- Skill 由教师网页后台管理，按阶段关联、可复用，动态读取；不开放 MCP 编辑 Skill。
- MCP 原生支持；飞书与 Canvas 不接入。
- 持续记录授权的教学过程；仅教师按需触发 AI 学习分析，支持自定义量规，不自动评分、不持续运行分析。
- Stage、Worksheet 模板、Skill 保存即生效，保留历史版本，无草案发布流程；旧 Worksheet 实例保持原版本。
- Administrator、Teacher、Student 三种人类角色；AI 为受限代理，不是第四类账户角色。

不在本期：Agent Eval（完全暂缓）、飞书/Canvas/通用 Connector、自动持续分析、独立 Task 实体、任意流程编排器、复杂分支合并、发布审批、全新 Agent Runtime、全量历史文献转表单、无关 UI 重做。不得为这些功能预埋框架。

## 2. 基线映射与架构

基线目录已初步读取，尚未全量审计或运行。实现先快速核查实际 main、数据结构和运行入口。
- server.py：现有 users/sessions/activities/projects(card JSON)/revisions/requests/files/activity_versions/scoped_sessions/coach_sessions 等；保留 API、认证、事务、幂等机制，扩展资源归属与管理接口。
- workflow.py：TASKS/NEXT/REQUIRED_OBJECTS 及 A–F 完成条件；改为动态 Stage 及通用审批状态，不把现有阶段特化规则留作新流程门槛。
- stage_review.py：当前学生核对及完成逻辑、EDITABLE/STAGE_FIELDS；复用必要编辑能力，正式推进迁至教师批准。
- teaching_context.py：BRIEFS/ACTIVITIES 等固定内容；迁为数据配置和教学上下文。
- research_schema.py/research_store.py/research_service.py：现有研究对象、关系、修订、证据快照、交付稿、事件与事务；保留有价值的结构及证据校验，解除固定阶段绑定；不能让旧对象准备度阻止申请。
- skill_distribution.py：固定 PACKAGES 和文件哈希/下载/安装；保留现有安装分发机制，升级内容来源。
- coach_mcp.py/review_mcp.py：现有 stdio MCP 调 HTTP API、权限及重试；沿用，不允许 MCP 直连数据库。
- coach_launcher.py/plugin_site.py/pilot_history.py/context_archive.py/pilot_client.py 等：复用连接、启动、会话识别、离线补传机制，将固定 step/cycle 扩展为 branch/stage instance/session。
- deliverables.py/project_files.py/quality_records.py：保留研究成果、附件、质量记录和来源版本；按归属及历史访问调整。
- classroom.py、static/：增量新增角色后台、动态页面，保留已有视觉和安装连接流程。
- 旧 tests：保留有效行为测试，更新与已确认产品规则冲突的用例，不保留两套测试矩阵。

架构：Web UI / Codex MCP → 现有 HTTP API → 共用授权与业务服务 → SQLite/现有文件存储。业务模块可在现有 Python 包中按必要性组织，不必为每个逻辑实体创建独立文件或服务。保留既有模型设置/运行能力；仅在按需分析确有缺口时最小扩展。

## 3. 业务数据模型（逻辑契约）

ID 稳定，配置与成果采用不可变修订或现有等效版本机制；记录 actor_id/actor_type/timestamp、归属。AI 的授权主体与实际操作来源分开。尽量复用现有表和 revisions/requests 等机制。

- Activity：现有课程/教学活动归属；教师授权范围由活动及师生关联控制；不另建 Course。
- Stage Definition：id/activity_id/name/description/requirements/position/enabled/version；可关联多个 Worksheet Template 和 Skill。
- Stage Instance：id/branch_id/stage_definition_id/status/revision；记录实际使用过的定义版本；审查引用固定版本。
- Research Project：保留现有 activity/student 关联与唯一性。
- Research Branch：id/project_id/name/parent_branch_id/origin_stage_id/status/created_at；当前阶段指针及修订；状态 ACTIVE/ARCHIVED/COMPLETED。
- Worksheet Template：id/owner_scope/name/description/schema/ui_schema/version；关联阶段；模板历史可读取。
- Worksheet Instance：id/branch_id/stage_instance_id/template_id/template_version/data/revision；历史版本含修改者、时间、差异或完整数据与来源。
- Skill：id/name/description/content/references/version/hash/owner_scope；全局教学 Skill 与阶段关联，历史版本可读。
- Rubric：id/name/dimensions/levels/criteria/version/owner_scope。
- Research Record/File/Conversation：复用原对象和引用，补齐 project/branch/stage_instance（必要时 session）归属与可见性；保留原 ID/版本，不丢原文。
- Review Request：id/type/project_id/branch_id/from_stage_instance_id/target_stage_id/reason/reflection/status/snapshot_ref/expected_revision；Decision 记录教师、决定、理由、改进建议、时间及审查所依据版本。可合表，不必独立服务。
- Teacher Feedback：id/teacher_id/branch_id/target_ref/content/created_at；独立记录，不修改学生成果。
- Learning Analysis：id/teacher_id/student_id/scope/rubric_version/evidence_refs/result/status/model/created_at；报告历史保留。
- User/Role/Scope：Administrator/Teacher/Student，资源授权；复用现有认证、账户和会话。

SQLite 事务、外键/必要索引、修订比较、幂等键。一个状态只有一个权威来源；若旧 card 字段作为兼容投影，只读/派生，不保留第二套写入管线。迁移应有明确版本且可重复执行。

## 4. 动态 Stage

教师网页可新增、修改、排序、停用阶段；配置说明、教学要求、Worksheet 模板、Skill。初始教学配置（非业务常量）：
A 兴趣探索与问题积累；B 形成暂定核心难题；C 查读并形成研究问题；D 研究框架与关键验证；E 试讲与修订提案；F 教师讨论与开题决定。
初始教学内容从现有资料/Skill 迁移，保留学生关切、实际搜索与筛选理由、学生亲自读原文、证据驱动、允许回退、重大转向由学生确认等教学约束。AI 不代替学生完成真实研究。若资料不足，使用现有明确内容，标注需教师补充，不编造教学要求。

所有阶段共享 IN_PROGRESS → PENDING_REVIEW → APPROVED；驳回回到 IN_PROGRESS，未进入阶段仅作为 UI 派生状态。是否通过只检查 APPROVED，不能由 AI/代码判定教学质量。不存在硬编码阶段编号上限或 REQUIRED_OBJECTS/特定 Worksheet/答辩次数的强制阶段门槛。表单类型、权限、申请反思非空、引用有效性等确定性校验保留。学生核对成果不是阶段通过。

保存配置即生效：最新教学要求用于后续读取，原审批依据不变；未进入阶段按最新排序，已有当前阶段不自动跳转；停用而非物理删除被使用的阶段，允许已有进行中的阶段完成或经教师有记录地调整；新增阶段不自动重开已完成分支。阶段顺序/停用变化导致待审目标变化时显式提示并重新确认，不静默推进。教师可管理研究流程，但正式流转仍遵循审查与历史规则；不得借此改学生成果。

## 5. 统一 Review Request 与 Branch

类型 STAGE_ADVANCE / STAGE_ROLLBACK / BRANCH_CREATE；请求状态 PENDING/APPROVED/REJECTED。仅学生本人提交正式申请；AI 可协助整理但不可代提交。教师看当前阶段所有授权材料、相关历史及申请快照。推进必须填阶段反思，回退必须填理由；新增分支也建议填写理由（本规范默认要求非空）。驳回必须填理由与改进建议；通过可附反馈。

申请时固定源分支/阶段修订、配置版本、Worksheet/研究对象/成果版本引用、文件与对话范围，不复制所有数据。教师可查看最新内容及提交时依据。建议待审时不冻结学生数据；若审查范围或状态发生实质变化，拒绝旧版本审批并要求重新确认当前快照（可由学生更新/重新提交），避免批准错版本。一个源阶段/分支仅允许一个可能改变路径的待审请求，避免并发分叉；审批事务中复查权限、请求状态、分支与阶段修订和目标，防止重复审批。重试同幂等键不重复生效。
- ADVANCE：当前阶段 APPROVED，进入最新配置中合法下一阶段；没有下一阶段则分支 COMPLETED。
- ROLLBACK：原分支 ARCHIVED，创建新 ACTIVE 分支，从合法目标阶段开始；之前已真实通过的阶段作为继承历史（保留来源），目标及之后重新审查。原分支资料、对话及决定保持只读。
- BRANCH_CREATE：原分支继续 ACTIVE（若原已完成则保留 COMPLETED），新分支 ACTIVE；从申请指定合法阶段开始，之前有效的真实审批可继承。两分支独立推进。
- 默认每项目仅初始化一条 Main Branch；切换分支只改变上下文，不改变进度。已完成分支可查看、按申请开启新路径。
- 历史数据复用通过固定版本引用；需要编辑时创建当前分支副本或新版本，不污染原分支。使用最简单的引用/复制机制，不实现 Git 式合并。共享文件可复用，授权不能跨项目泄露。
- 分支归档时拒绝旧会话的业务写入；可接受已登记会话的延迟历史补传到原归属（追加日志，不改成果、不得写入新分支）。撤销/过期旧作用域；新会话绑定新分支。

## 6. Worksheet

教师网页模板库：创建/编辑、预览、排序字段、管理版本，选择关联 Stage；同模板可跨阶段重复使用。学生任意创建多个实例，不默认创建一堆空表。
基础字段：短/长文本、数字（整数/小数）、布尔、单选/多选、日期、URL、附件、可重复结构化表格、已有研究记录引用。以现有可用组件为基础，使用 JSON Schema 兼容的受限字段子集和 UI 配置，不做通用低代码引擎；字段稳定 ID 与显示名分离，约束包括说明、必填、默认值、选项和类型边界。禁止执行任意脚本/远程 schema 引用。
保存草稿只校验已填写值及结构；完整性检查可提示缺失字段，不成为阶段门槛。模板变更新建不可变版本，既有实例永久绑定创建时模板，后续可编辑原版本数据；新实例使用当前模板；停用关联不删除历史。
Web 与 MCP 共用实例创建、读取、patch、校验；patch 含 worksheet_id/expected_revision/fields/source_message_refs（可选且校验真实引用）。服务端记录每次修订的数据、时间、actor 与来源；版本冲突返回明确错误，客户端重读不覆盖。AI 可直接创建、读、填、修正（无需每次人工确认），不能伪造检索、阅读、实验或把建议标成实际成果。教师只读实例，可另发反馈。历史/存档不可直接修改。

## 7. Skill Registry

教师后台 CRUD/停用、编辑 SKILL.md/教学参考资料、阶段关联/全局适用、版本历史，保存立即成为最新版本。教学 Skill 内容由服务端 registry 唯一权威；仓库旧教学 Skill 作为初始种子或迁移源，不再并行管理同一规则。
区分开发者维护的最小 Bootstrap/System Skill（连接、权限、工具操作、上下文更新）与教师维护的 Teaching Skill（教学要求、示例、案例、量规）。复用 skill_distribution.py ZIP/哈希/完整性验证与现有插件启动；按需通过 MCP 读取当前阶段 Skill 列表、内容及参考资料，只有确需本地安装才用现有分发管线。不创建第二套 agent 执行器。
新会话取最新版本；正在进行的推理无法撤回旧上下文，下一次必要上下文刷新获取新版并记录实际使用版本；历史可追溯。引用和文件路径限制、禁止路径穿越/任意代码执行；教师内容不能覆盖权限。MCP 不提供 Skill 管理写操作。

## 8. 三角色页面及业务

Student：项目/分支切换、动态阶段进度及说明、继续 Codex、Worksheet、研究资料、反馈、历史申请、反思及推进/回退/新增分支申请、存档访问。
Teacher：负责学生列表与详情（分支、相关阶段资料/对话/历史）、统一审查中心、反馈、流程管理、Stage Manager、Worksheet Builder/模板库、Skill Manager、Rubric、按需分析。教师不能修改学生研究成果；教师辅助 Codex 仅可整理审阅意见草稿，不正式审批。
Administrator：用户创建/启停/凭据重置、角色分配、师生及教学活动关联、必要平台/模型配置、关键管理审计。默认无学生私密内容阅读权，不能代替教师审批；禁止默认 demo 密码在生产使用。无需另建认证系统。
沿用现有页面风格与连接/安装流程，优先实现真实数据与闭环，不额外做视觉重设计、复杂仪表盘、拖拽动画。

## 9. MCP / API 契约

保留现有 proposal_* 工具名称与 HTTP 客户端/重试/幂等机制，按现有语义扩展，避免重复工具。以下为目标能力而非必须逐个新增工具：
- 上下文：get_context、list_branches、get_stage、list/get_records（含版本、历史）。
- Worksheet：list/get_templates（schema）、create/list/get/update/validate_worksheet。
- Skill：list/get_skills、get_skill_reference（含版本与 hash）。
- 教学反馈：list_feedback、list_reviews；现有研究对象、附件、对话同步/历史读取适配分支。
- 学生 MCP 不允许代提交正式审查、直接改阶段/分支状态、审批、改教学配置、跨学生读写、修改归档成果；教师 MCP 仅授权观察与辅助草稿，禁止正式审批、教学 Skill CRUD。
- 绑定 project_id + branch_id + stage_instance_id + session_id，服务端核验身份、资源归属、操作类型、租约/凭据过期撤销。客户端不得通过传参选择未授权范围。离线重试必须携带原归属与幂等键，过期成果写入不自动重定向。

推荐 HTTP 资源分组（复用旧路由时无需另设同义接口）：/api/activities/{id}/stages、/api/worksheet-templates、/api/skills、/api/projects/{id}/branches、/api/branches/{id}/stages、/api/branches/{id}/worksheets、/api/review-requests、/api/feedback、/api/rubrics、/api/learning-analyses、/api/admin/users。所有入口调用同一服务端授权、Schema/状态校验、事务与版本机制。冲突、无权限、数据不完整返回明确错误，不吞异常。

## 10. 学习过程与按需分析

沿用登记聊天可见消息同步、原消息 ID、离线补传、研究事件与修订记录；关联 project/branch/stage_instance/session、真实 Skill 版本、最近同步时间。仅同步明确授权的教学会话；私人关切/个人笔记可不共享，不上传其他聊天或未授权内容。
教师动态量规：可定义维度、层级、判断依据、版本。初始模板四维：学生自主性、认知复杂性、文献调研与使用、理论和方法迁移；层级：待形成、有初步表现、能独立说明。保留证据优先，不做自动评分。
教师选择学生/分支/阶段/时间范围和量规，主动触发；固定授权证据范围及版本，复用已有模型配置/运行能力，生成结构化报告：观察、证据引用、可能解释、缺失证据、教学建议；保存模型、量规版本、范围、时间、状态与结果，可查看/比较历史。模型错误明确反馈可重试，不伪造分析。不自动调用、不更新正式成绩、不触发阶段流转。不建设专门队列系统，只有现有同步请求确实不适用时才复用已有后台机制/最小扩展。

## 11. 安全与一致性

RBAC + resource scope + action，服务端每个 Web/MCP 路由校验；教师只能读取所负责学生授权数据，学生本人，Admin 默认最小权限；AI 限制于授权账号/项目/分支/阶段及工具。所有历史版本、文件下载、分析证据同样检查，避免 IDOR。禁止记录凭据或公开学生实际数据；日志最小化。附件类型/大小/路径验证、会话撤销、事务/版本/幂等、备份恢复。
高校/高中教学数据需明确告知采集范围、教师可见内容，私人材料不可默认为共享。正式部署前学校需明确保留期限/删除政策/授权；不把政策未决作为实现其他功能的理由。合法删除请求应有后续可执行路径，不把历史留存理解成永不删除。禁止接触生产数据执行测试。

## 12. 增量迁移与旧逻辑清理

备份并在临时库运行迁移；新库、旧库、重复迁移均能正确工作。保留 users/activities/projects/files/对象及版本/关系/交付稿/真实审阅/对话 ID 与内容；已有项目生成 Main Branch，阶段实例从历史映射。旧学生自确认不是教师审批，不伪造教师决定：保留历史进度和来源，必要时标记 legacy/unverified 作为迁移元数据（不是新增通用阶段门槛），教师完成过渡确认后形成真实批准。不能自动回退所有在读学生或把他们伪装成全部已通过。记录迁移假设，UI 能区分历史进度与新审批。
旧检索记录继续可读，不强制改成 Worksheet；旧 Skill/教学内容导入初始配置。历史文件及引用不变，修订、事件保留可追溯。旧会话 scope 迁移时不能误绑定；无法可靠归属则只保留只读历史并提示重新连接。
淘汰硬编码 1–6、特定阶段强制通过、学生直接推进、AI 准备度门槛、固定教学 Skill 来源、无分支写入入口。可保留窄兼容适配器但只调用新版权威服务；禁止永久双写、双状态机、双审查、双 schema。

## 13. 实施顺序 / 40 项开发任务

M0 快速代码审计：确认基线、入口、复用清单、迁移及冲突点，立即进入开发，不做独立长篇审计。
M1 DEV-001 增量迁移；002 三角色认证授权；003 通用配置版本；004 分支/阶段归属；005 统一权限/修订校验。
M2 DEV-006 动态 Stage 定义；007 Stage Instance 状态；008 Review Request；009 反思与驳回反馈；010 多分支；011 回退存档与引用；012 教师流程管理。
M3 DEV-013 模板/schema；014 Builder；015 阶段关联；016 多实例填写；017 模板隔离/实例历史；018 MCP 表单读写。
M4 DEV-019 Skill Registry；020 编辑器；021 参考资料/关联；022 版本更新；023 复用分发。
M5 DEV-024 学生工作台；025 教师研究详情；026 统一审查中心；027 教师反馈/流程管理；028 Admin。
M6 DEV-029 动态上下文；030 Worksheet/Skill/Feedback 工具；031 Codex 启动绑定；032 对话同步；033 旧插件/接口必要兼容。各模块实现时同步接入 MCP，不等 M6 再写另一套。
M7 DEV-034 Rubric；035 按需分析；036 证据引用/历史报告。
M8 DEV-037 迁移验证；038 核心端到端；039 清理冲突旧代码；040 部署准备、插件版本更新与验收。不自动部署生产。
任务编号是追踪项，不代表 40 个 PR、40 个服务或 40 个独立测试套件。

## 14. 验收与测试边界

必须验证（可用少量高信号组合场景覆盖）：
1. 教师新建任意阶段、排序/修改后生效；所有阶段同状态规则，原审批和数据不受破坏。
2. 学生反思提交、教师批准下一阶段/末阶段结束；拒绝缺少理由/建议的驳回，驳回后可重提；无权/过期/重复审批无副作用。
3. 回退原分支存档，目标阶段重审；新增分支两条同时推进；存档可读和引用但不可修改；旧会话不能写错分支。
4. 模板创建及关联、多实例、Web/MCP 共用读写；旧模板版本隔离、每次修改历史、类型校验、并发冲突不覆盖。
5. 教师保存 Skill 后后续读取新版，历史版本可追溯，现有插件能连接并获取真实上下文。
6. 三角色资源隔离：教师不改学生成果，跨学生/分支越权拒绝，AI 无审批/配置写权限。
7. 授权对话同步/补传不混淆分支；教师自定义 Rubric 后按需分析，证据与范围准确，无后台自动分析。
8. 旧库迁移保留实际历史数据及真实审批，不伪造教师通过；新库可运行、重复迁移安全，旧门槛不再生效。
优先现有 unittest/JS 测试与真实接口 smoke；一次核心师生+MCP 集成流程、一份有代表性的旧库迁移验证、最后一次相关回归；不需要每个阶段/字段组合重复测试，不追求覆盖率，不搭建新 E2E 框架，不对无关历史问题进行无休止修补。关键授权/数据损失风险必须覆盖，不能为效率跳过。详细执行约束见配套 Goal。
