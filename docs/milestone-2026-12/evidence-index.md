# 证据索引

## 仓库与提交

| 证据 | 定位 | 状态 |
|---|---|---|
| 原始仓库 exact baseline | `msh-tutor/proposal-coach` remote `main` → `b22e81cc9b4bb715de6bee44d2137638dd2c22df` | 只读远端核验通过；未修改原仓库。 |
| 当前平台 main | `lloyd-c137/science-copy` `main` → `105730438284db6f4b4abedf9e947e7bd26da1e5` | 核对通过。 |
| 平台 v2 | Commit `6f12121`：`proposal_app/v2_platform.py`、Stage/Branch/Review/Worksheet/Skill API、相关测试 | 已实现；以隔离测试为证。 |
| Remote MCP/OAuth | Commit `96476b9`；`proposal_app/agent_connection.py`、`coach_mcp.py`、`server.py`、`docs/agent.md` | 已实现/部分验证；Native OAuth 未闭环。 |
| 同步边界修复 | Commits `13898db`, `3e3ad18`；`codex_sync_hook.py`, `pilot_client.py`, `server.py` | 代码/测试证据存在；真实 Hook 未实测。 |
| 教师工作台演进 | Commit `c1070b1`；`manage.html/js`, `teacher-manage.js`, `app.js`, CSS | UI 源码与测试；本轮不现场展示/截图。 |
| Eval branch baseline | `codex/teaching-skill-eval-v1` 起始 `c7ab251d24315d45dade32fa49a99e36f74b399a` | 当前分支收尾基线。 |

## 源码与规范

| 结论 | 证据 |
|---|---|
| 固定 A–F handoff 条件和 Student/Teacher authority | 原版 `proposal_app/workflow.py`, `stage_handoff.py`, `stage_review.py`; current `skills/teaching-seeds/research-proposal-coach/references/workflow.md`、Seed Skill。 |
| 动态 Stage 无通用语义 completion predicate | `proposal_app/v2_platform.py` Stage schema/request/review paths；`workflow-contract-v1.md` 中 SPEC_GAP。 |
| Branch/Worksheet/Skill/analysis models | `proposal_app/v2_platform.py` tables/API；`proposal_app/test_v2_platform.py`。 |
| Remote MCP tool contract | `proposal_app/agent_connection.py` / `proposal_app/coach_mcp.py`；`workflow-platform-compatibility.md`。 |
| v2.0/v2.1 authoritative specs | `docs/v2-implementation-plan.md`, `docs/v2.1-agent-connection-plan.md`; current flow `docs/current-application-flow.md`。 |
| Judge citation/unique ID/Mandatory/UNKNOWN/SPEC_GAP fixes | `evals/teaching/run.py` and `evals/teaching/workflow-reliability-diagnosis-v1.md`; direct checks listed in PR #2. |

## 运行记录（原始文件只在受控本地目录）

| 实验 | Private run snapshot | 汇总/运行记录 |
|---|---|---|
| 修正合成 Pilot | local run ID `de9172b8-5fe0-4f20-8616-4544a6f276e0` | `evals/teaching/synthetic-smoke-report.md` |
| 被排除的控制污染 Pilot | local run ID `74955115-eeb7-4cc1-8ade-5c6a8fcedb7f` | 未用于正式分数；另有启动后无 Session 输出的目录。 |
| 历史 A/B | private `historical-v1-1-20261208` | Private `evaluation-report.md`; Tutor manifest/sessions/judges. |
| Rubric v1.2 Ablation/Transfer | private `ablations/diagnosis-ablation-v1.2-20261208` | Private `evaluation-report-v1.2.md`, `diagnosis-v1.2.md`。 |
| Workflow Adherence 12-case | private `workflow-v1-synthetic-20261209` | Private report, original transcript/Judge/manifest and v2 deterministic recalculation. |
| Candidate E | private `workflow-targeted-candidate-e-20261209` | Private report, transcript, manifest and Judge attempts. |
| Canvas source inventory | private `source-inventory/manifest.json` / `docx-index.jsonl` | 19 entries; 18 byte-unique; 17 normalized text sets; 28 unique embedded media. No raw content in public package. |
| Teacher calibration | private `teacher-calibration-v1.1.jsonl` (8 blind anonymized samples) and instructions | No teacher scores; calibration status pending. |

Private paths and raw student content are intentionally not included in the public repository.
