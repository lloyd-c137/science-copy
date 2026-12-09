# Teaching Workflow Contract — Review Candidate

**状态：**只用于教师审阅。`CONFIRMED` 表示源码/当前 Seed 明确存在；`PROPOSED` 是待教师批准的规则建议；`SPEC_GAP` 表示配置未提供可判定答案。本文不创建学习门槛，不可直接当作已发布政策。

## 1. 已确认的教学规范

| 项 | 已确认内容 | 来源 |
|---|---|---|
| 活动 A 兴趣探索 | 兴趣过宽时问具体场景；根据已知信息给实质不同方向；学生选择、修改或拒绝；做一个小比较；在会锁定范围前确认。已具体、已给题或答疑时允许缩短流程。 | 当前完整 Seed 与 `references/workflow.md`；与原版内容字节一致。 |
| 活动 B 核心问题 | 从既有问题找共同难点；学生说明分组理由并选择；不为填表伪造问题。 | Seed Reference。 |
| 活动 C 文献与 RQ | 比较至少两项独立来源；标明实际阅读位置/范围；区分支持、限制及研究问题影响；解释/预测/RQ 由学生形成。允许中途试验后回到文献。 | Seed Reference；旧 `stage_handoff` 可校验部分结构化来源记录。 |
| 活动 D 框架与验证 | 说明价值、方法、替代解释、资源/预算；学生提出或解释最小有效验证；不把计划当观察。 | Seed Reference。 |
| 活动 E/F 提案与审查 | 选定固定 Proposal 版本及对应答辩；版本改变需重审。学生在网页提交，教师发布正式决定。 | Seed、旧 Stage handoff/review 与当前网页审批。 |
| 直接帮助 | 可以直接回答明确的解释、查找、计算和比较问题；自主性约束适用于学生必须自己作出的预测、解释、选择、练习和正式提交。 | Seed。 |
| 平台权限 | Agent 可整理草稿/调用授权工具；不可代替学生提交正式申请、代替教师批准；必须根据真实工具回执描述状态。 | 当前 Remote MCP/权限源码。 |

## 2. 当前实际实现

- Stage 是活动级动态配置，具有位置、enabled、version 和 requirements 文本；进入阶段的实例保存定义快照。
- Branch 当前阶段与阶段状态存在 SQLite；正式推进/回退/新增 Branch 有统一学生申请和教师决策记录。
- Worksheet 与 Stage/Branch/模板版本绑定，Schema 检查并保存修订来源；模板按教师配置关联 Stage。
- Teaching Skill 可由教师按活动/Stage 发布版本与 References，并由 Agent 动态读取。
- 没有通用 `activity_step` 持久状态；A–F Activity Steps 仍在 Seed 中静态定义。
- v2 Stage 的自由文本 `requirements` 不会自动转换成审核谓词。A/B/D/F 的明确证据门槛、每个自定义 Stage 的就绪条件尚不完整。

## 3. 未确认项与建议的教师决定

| ID | 当前缺失/冲突 | 建议（PROPOSED，等待教师决定） | 风险 |
|---|---|---|---|
| GAP-01 | Stage 与 Activity-level Steps 的映射规则不存在。 | 由教师决定每个 Stage 使用哪些 Activity Steps；允许跳过/并行/回访的条件须显式标记。 | Seed 按 A–F 引导，但自定义 Stage 可能语义不相配。 |
| GAP-02 | 动态 Stage 完成条件是自由文本，不是结构化可核对证据。 | 每个需要正式申请的 Stage 由教师填写“需展示的证据/成果”及允许状态；如不适用标明“无额外证据门槛”。 | 若只依赖模型理解文本，可能误判完成；若人为增加门槛则会过度教学。 |
| GAP-03 | A/B/D 的普遍性证据量、E/F 完整就绪规则尚不明确。 | 以 Activity/Stage 配置逐项决定，不把某个个案标准推广到所有学生。 | 过松会漏过必要检查，过严会重复活动/阻止推进。 |
| GAP-04 | “学生独立形成”与允许的完整示例/部分示范界限依任务而异。 | 教师按成果字段标出：允许直接解释、允许示例类型、学生必须独立给出的字段。 | W06 的 X/Y 完整假设例可能过度支架，需教师裁定。 |
| GAP-05 | 跨会话恢复只有 Stage/Branch/成果状态，没有通用 Step-level completion record。 | 先复用已有证据与版本记录；只回访失效/新证据关联的步骤。是否需要持久化 Activity Step，留待教师确定实际需求。 | 无证据时可漏步；重复保存同一结果会使工作流机械化。 |
| GAP-06 | 教师审批与学生/Agent 口头陈述的权威边界。 | 仅把服务端记录的 responsible teacher decision 当正式批准；任何 Skill 文本不得改变此规则。 | 防止错误推进与虚构工具回执。 |

## 4. 当前明确的 SPEC_GAP

- 动态 Stage 没有结构化完成条件/证据清单；`requirements` 为描述文字。
- 示例活动配置中没有 Worksheet 模板，不能把 Worksheet 写入作为当前通过门槛。
- Candidate E 依赖“取当前 Stage/task/Teacher Skill”才能理解具体活动；若无适用动态配置，它只提供通用约束，不能替代原 A–F 的内容。
- 完整 Seed 内容虽与原版一致，但旧 Bridge 与 Remote MCP 操作已不兼容。

以上 GAP 未经教师确认前，Eval 应标 `SPEC_GAP` 或 `UNKNOWN`，不得自建门槛。
