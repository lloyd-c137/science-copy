# 从助教的建议到教师的决定

## 谁负责哪一步

```mermaid
flowchart LR
  A[学生本人授权] --> B[Agent 身份与范围]
  B --> C[选择项目 / 分支 / 阶段实例]
  C --> D[Research Session]
  D --> E[读取阶段要求和反馈]
  D --> F[Registry 适用 Skill 与引用]
  E --> G[解释或支架]
  F --> G
  G --> H[学生作出选择和尝试]
  H --> I[有版本的成果与草稿]
  I --> J[学生申请]
  J --> K[教师核对提交版本]
  K -->|原因和建议| H
  K -->|批准| L[下一启用阶段或结束]
```

**状态与教学判定分开记录。** Student 的项目成员资格决定可见范围。分支是研究历史的边界，实例记录当前教学位置。允许在活动内探讨、退回查证和暂停。学生的口头声明、文件中文字、AI 小结或 Worksheet 保存回执都不能作正式决定。平台检查数据结构、角色、分支、阶段、版本与申请状态。阅读是否充分、是否真的理解仍靠教学证据与教师审查。没有为所有学科新增统一的论文篇数或实验数量要求。

在 [v2_platform.py](../../../proposal_app/v2_platform.py) 中，推进、回退、新分支共用申请与决定。申请冻结教学要求、工作簿 ID 和修订号。申请中不能继续改写该阶段成果。驳回需理由和建议，回到进行中。批准按有效顺序选择后续阶段，回退保留历史。进行中实例取新要求，已批准记录留旧版本。配置改变可能导致待审申请失效，界面区分系统退回与教师意见。保护正在使用的阶段和最后一个启用阶段。历史申请若没有提交时版本指针，不推断当时的内容。重排后移到当前阶段之前的新要求是否补学仍需教师决定。

## 教学规则审计与版本

- B 为仓库 [Seed](../../../skills/teaching-seeds/research-proposal-coach/SKILL.md) 与全部八份引用。`1、`5 涉及本地工作目录、stage_session、proposal_read_project 及连接失败话术，与远程工具列表冲突。`2 的单一主线和 A5 固定收束问句存在优先级风险，尽管原文已允许明确选定后直接整理。工作流和检索引用覆盖活动内容，保留案例用于维护，不应向学生复述。安装入口 research-tutor 只负责接入。
- C1 在 26ce7a1 引入 [实验正文](../../../evals/teaching/candidates/research-tutor-improvement-v1/SKILL.md)，`1 优先取当前配置、原决定和驳回建议，`2 区分概念答疑和认知任务、压力下保留选择、只补缺项，`3–4 以发现的工具和回执为准。针对历史 W02、W04、旧工具冲突。保留 A 的具体教学顺序和共享引用，按任务应用，未把六个名字变成状态机。paired-v1、reliability-v1 是这一版的实测。
- C1.1 在 6db0472 仅改四处。`1 区分计划和实践、配置失效后学生重新申请（W18、W28），`2 对掌握声明只指出最近的证据缺口（W04），A5 交接时不把后续事项变成新作业（W12），`3 冲突结果比较研究条件和实际读过的范围（W08）。focused-v1-1 同时回看 W02/W06。只在评测目录使用。两个 C 共用 Seed 的 references，不能单拷一个文件导入。版本、哈希和复测见[结果](evaluation.md)。
- 仍有旧引用指向本地行为，候选正文明确覆盖连接和交接操作。实验一次注入全部引用，未证明动态选读可靠性。教师 Registry 不会因候选变更被覆盖。尚未确认的示范尺度、交接条件和补学政策见[教师议程](teacher-briefing.md)。

## Remote MCP 契约

对照 [agent_connection.py](../../../proposal_app/agent_connection.py) 的 list_tools / call_tool、[coach_mcp.py](../../../proposal_app/coach_mcp.py) 的 TOOLS 和 [server.py](../../../proposal_app/server.py) 路由。下表省略 `proposal_` 前缀。P 表示 project_id，S 表示 research_session_id。下列 SDK 调用证据来自合成账号和本地 HTTP，未启用原生 Codex 登录。

|工具|主要输入与权限|返回及验证范围|
|---|---|---|
|agent_status、list_projects|读，无项目参数|身份与范围、可见项目。前者实调并写入核验时间，后者核对契约|
|discover_research_context、open_research_session|读，P，开启另需 branch_id 与 stage_instance_id|分支与阶段、会话 ID，实调|
|get_context、get_teacher_feedback|读，P+S|研究上下文和审查，分支批注。前者实调，后者服务层读写|
|list_skills、get_skill|读，P+S，详情加 skill_id|适用版本与内容，实调|
|list_worksheet_templates、list_worksheets|读，P+S，实例列表加 branch_id|模板实调，列表核对契约|
|create_worksheet|写，P+S、分支和实例、模板、data、request_id，更新带修订信息|创建、修改实调，校验版本、作用域和只读拒绝|
|discussions|读，P+S|项目讨论，契约核对|
|save_continuity|写，P+S、revision、project_version、entries、coverage|接续记录，契约核对|
|quality_record|写，P+S、kind、record、双版本|质量记录，契约核对|
|source、record|写，P+S，来源信息或文件名与文本|来源与 AI 材料，旧项目存储兼容性未逐项实调|
|save_handoff、save_objects、log_search、check_alignment、focus、save_deliverable|写，P+S、version、requirement_version、payload|项目研究操作，核对 Schema，未逐项完成真实远程写入|

共 22 项。全程校验 OAuth audience、读范围与有效身份，研究写入另需写范围和有效项目归属。项目级旧资料与分支级 Worksheet 的粒度不同，跨分支重用旧成果不得视为已有分支级快照。未向工具提供教师审批、学生提交、登录或管理能力。工具输入以服务端公布的 JSON Schema 为准，响应为文本中的 JSON 或错误，无统一强类型输出契约。业务写入带 request_id，版本冲突重读，结果不明先核对原请求，勿换 ID 盲重试。内部 HTTP 超时 18 秒。开启研究会话不承诺幂等。工具错误与未知工具均不能作为保存回执。记录授权活动、修订来源和审查历史，尚无覆盖所有工具参数的审计流水，访问日志只记路由分类和状态。
