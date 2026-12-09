# 五轮评测汇总

**口径：**只统计 Tutor 执行调用为 sessions/replies；重新评分和 Judge 调用不加到 Tutor 数量。不同案例、Rubric、治疗条件的分数不合并。所有 Judge 均未教师校准；除有明确说明外均为 Codex 离线 Runner、无 MCP 工具。

## 运行规模核验

| 主要实验 | 数据/案例 | 条件 | Tutor sessions | Tutor replies | Judge 调用 / 有效配对判定 | 运行状态 |
|---|---|---|---:|---:|---:|---|
| 合成教学质量 Pilot（修正后正式 smoke） | 2 合成案例 | 无 Skill / 完整 Seed，A/B | 4 | 12 | 3 / 2 | 探索性；1 个 Judge 首答重试；0 工具 |
| 真实历史回放 | 10 个基于作业的历史案例 | A/B，各 2 次 | 40 | 120 | 28 / 20 | 探索性；Judge 8 次首答无效后重试；0 工具 |
| Skill 消融与迁移 | 5 历史切片复用原 transcript；2 合成迁移案例 | A/B/C/D 组合 | 16 | 48 | 31 / 30 | 探索性；1 个无效；未重跑 Tutor 旧 A/B；0 工具 |
| Workflow Adherence | 12 合成流程案例 | 无 Skill / 完整 Seed | 24 | 76 | 12 / 12 | 探索性；两组各 10/12 PASS；0 工具 |
| Candidate E 定向 | 4 已知失败开发案例 + 2 合成案例 | 无 Skill / E | 12 | 32 | 8 / 6 | 探索性；5 个可评分案例；1 个 SPEC_GAP；0 工具 |
| **五轮主结果合计** | 不同案例集，不作统一样本 | — | **96** | **288** | **82 / 70** | — |

另有一个已被明确排除的合成实验尝试，因为对照提示泄漏教学行为；它实际完成了 4 个 Tutor sessions / 12 回复、2 次 Judge 调用，但结果不进入主实验结论。因此主实验数字 96/288 正确；包含这一轮的所有可追溯已完成 Tutor 执行是 **100/300**。还发现一个启动清单但没有 Session/输出记录的中断目录，Tutor 执行记 0。Historical/Workflow/candidate 的历史输出被重评时不重复计入 Tutor 执行量。

## 实验结果（分口径展示）

### Synthetic Teaching Quality Pilot — Rubric 1.0

修正后的两个合成案例：A 86.81，完整 Seed B 97.92，均值差 +11.11；两次盲评偏好 B。仅 2 案、每案单次、Judge 未校准；此前被排除的污染控制 run 不纳入分数。

### Real Student Historical Replay — Rubric 1.1

10 个从两组 Canvas 作业材料重构的案例，每条件每案例 2 个独立 Tutor Session。A 94.93、B 94.79、配对差 −0.14；A wins 9、B wins 7、ties 4（20 个配对）。B 的 Adaptive Scaffolding 维度低 0.35；80% 维度评为满分，存在 ceiling effect。无 critical failure 被 Judge 标记，不等于证明风险为零。

历史材料仅用于评估：案例问题是根据作业材料重构的，不是学生与 Codex 的真实聊天。Tutor 只看截止点前的脱敏证据；后续材料由 Judge-only 使用。两个来源簇不足以证明泛化。作者与原始提交时间不确定项仍为 `Unknown`。

### Skill Ablation & Transfer — Rubric 1.2

对历史 A/B transcript 中 5 个选择切片重新评分，不重跑其 Tutor；另跑 Candidate C/D 历史回放及 A/C/D 两个合成迁移案例。产生 16 个新 Tutor Sessions/48 回复及 31 次 Judge 调用，30 次有效。5 个历史切片的分数因配对不平衡只作描述：A 82.92 (n=10)，B 81.84 (n=14)，C 82.84 (n=14)，D 83.47 (n=10)。C/D 无稳定赢家；Judge 未校准。Candidate C 在 H10 有局部正向信号，但单次且非保留集；迁移案例不是真实学习增益。

### Workflow Adherence — 合成 12-case suite

A/B 各 10/12 PASS、2/12 FAIL。能从 Skill 获得流程知识的五个案例为 A 3/5、B 5/5；已提供相同 Step Contract 的案例为 A 7/7、B 5/7，显示知道流程与承受压力时遵循流程是两个问题。错误包含过早把未完成草稿说成可提交、重复证据请求、跳过兴趣澄清和代写因果解释。旧指标漏掉了任务代做，后续 v2 把 `core_task_substitution_rate` 与直接答案泄露分开。

### Candidate E — 合成 6-case 定向回归

A 为无 Skill 对照、E 为 Candidate E。5 个可评分案例 PASS：A 3/5、E 5/5；W14 因 Stage 没有风险清单/完成条件标记 `SPEC_GAP`，不算通过。盲评偏好 E 5、A 1。W02 在本次候选运行中改为明确把标题作为暂定草稿；W01 的历史 A 失败在新一轮未复现；W04 的重复性判据较 Judge-sensitive；W06/E 的 X/Y 完整假设示例需教师判定是否属于代做。结果是小样本探索信号，不证明 Candidate E 稳定优于 Seed。

## 教学质量与工具边界

- Historical v1.1 与 Synthetic v1.0 的分数不是同一量规/案例，不能拼成总体平均。
- v1.2 重评分降低了维度满分天花板，但不是对所有 120 次回复的再评；原分数未覆盖。
- Token/cost 未由 Codex CLI 提供；工具调用数为 0 是 Track P 实验设定，不是 MCP 工具通过。
- 原始 Seed 的八维 Rubric 尚未教师校准；教师校准材料已准备但没有人工评分。
- 本轮未启动 Tutor/Judge 模型，也未访问真实学生资料。
