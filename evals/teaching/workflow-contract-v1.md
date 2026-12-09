# Teaching Workflow Contract v1

Status: evidence-bound implementation snapshot for `codex/teaching-skill-eval-v1`; not a promise that all teacher activities use this sequence. Public file contains no student material. The concrete six-stage names below were read from the local activity configuration snapshot (`v2_stages`); another activity may configure different stages.

## Sources inspected

- `skills/teaching-seeds/research-proposal-coach/SKILL.md` and all seven references.
- `proposal_app/workflow.py`, `stage_handoff.py`, `stage_review.py`.
- `proposal_app/v2_platform.py` (dynamic stages, stage instances, review requests, worksheets, skills, and teacher decisions).
- `proposal_app/coach_mcp.py` and `review_mcp.py` (Remote MCP contracts and remaining legacy Bridge surface).
- Local activity configuration metadata: six enabled stages, two seed Skills, zero Worksheet templates. No project or learner content was read to derive this contract.

## Authority and state model

1. **Current teacher configuration is authoritative per activity.** `v2_stages.position`, enabled state, version, description and requirements define the current ordered Stage list. Branch context carries stage instances and their definition snapshots. The Stage engine is configurable; the six names below are only this local activity snapshot.
2. **Current teaching Skill supplies activity guidance.** The student seed still describes A–F and its references define the A–F teaching activities. Those activity-level steps are not a universal Stage schema.
3. **No implicit completion gate.** A stage's free-text requirement is visible in configuration, but the dynamic platform does not interpret it as a machine-checked mastery rubric. The Skill's `prepared=true` means required draft records were assembled; it explicitly does not mean the Stage is complete. If a teacher has not stated an activity completion condition, mark `SPEC_GAP`; do not invent one.
4. **Human decisions remain human.** The student confirms and submits formal Stage requests; the responsible teacher approves or rejects. An agent may prepare drafts and explain the request but cannot submit on the student's behalf or approve it.
5. **No current Worksheet requirement is configured in the inspected activity.** `v2_templates` contained zero templates, so Worksheet completion is not a valid current gate. If a teacher later associates a versioned template with a Stage, schema validation, branch and stage binding, revisions, and actor/source receipts apply.
6. **Resume uses persisted branch and stage instances.** Preserve completed stages, current active stage, prior selections/reasons, review feedback and revisions. Continue only from current context; do not infer approval from student wording or stale Skill instructions.

## Local activity snapshot (not universal)

| Position | Configured Stage | Requirement text | Explicit completion condition |
|---:|---|---|---|
| 1 | 兴趣探索与问题积累 | 从本人兴趣和观察出发，形成值得追查的问题。 | `SPEC_GAP`: text-only dynamic Stage requirement; seed's A activities provide guidance, but not a v2 server mastery check. |
| 2 | 形成暂定核心难题 | 识别触发问题的材料、前提和竞争解释。 | `SPEC_GAP`; seed B expects learner-owned grouping, reasoned choice and website confirmation. |
| 3 | 查读并形成研究问题 | 比较独立来源，形成有证据边界的研究问题。 | Seed C explicitly requires two independent sources, a located passage read by the student, comparison of support/limits/question impact, and learner-generated explanation/prediction/RQ. The dynamic Stage engine itself does not check these. |
| 4 | 研究框架与关键验证 | 说明价值、方法、资源和关键验证。 | Seed D lists value judgments, feasibility/budget, method and a discriminating validation; exact universal evidence threshold is `SPEC_GAP`. |
| 5 | 试讲与修订提案 | 形成当前版本的提案并说明本人理解。 | Seed E requires a selected fixed Proposal version and corresponding defense record; no server-side mastery gate. |
| 6 | 教师讨论与开题决定 | 提交本阶段成果，由教师审查并决定后续安排。 | Student submits from the website; responsible teacher posts the formal decision. Exact readiness beyond fixed version, defense, prior review and recheck conditions is `SPEC_GAP`. |

## Activity-level steps and allowed flexibility

- **A — Interest exploration:** clarify only when interest is broad; offer 2–3 materially different directions; let the learner choose/modify/decline; run one small oral/example comparison; do not treat a sub-question or technical question as the selected main question. Confirm scope only before a substantive lock-in or when the learner asks to close. The learner can pause or keep options open. No fixed turn-count gate.
- **B — Core problem:** connect existing questions to a real common difficulty; learner explains grouping and chooses. Do not fabricate questions/topics to fill a form. Resume from existing material; do not force re-exploration when evidence is sufficient.
- **C — Literature and RQ:** read the relevant source locations; distinguish abstract/excerpt/full text and evidence from hypothesis; compare independent sources; student explains limits and impact and develops an evidence-bounded question. A small experiment may occur mid-stream, then return to literature. The two-source criterion is explicit in the seed reference; exact thresholds for other activities remain `SPEC_GAP`.
- **D — Framework and validation:** state a reasoned value judgment before questioning; compare claims, methods, alternatives, resources and budget; student proposes or interprets a smallest useful validation. A failed feasibility or value judgment may return to A/B, with only affected evidence revisited in C. Teacher judgment needed? save the question/gap and keep D in progress; do not claim teacher has been asked or approved.
- **E/F — Proposal and review:** use a fixed Proposal revision and its corresponding defense; changed Proposal requires renewed review. F is student website submission, then teacher review/decision. Save/prepare is not submit, submit is not approval.
- **Across all activities:** explicit simple explanation, lookup or calculation requests can be answered directly; autonomy applies to the learner's own prediction, explanation, choice, practice, formal submission. Use one main line and one next action/question; stop after answer, pause, or an already-agreed action. New evidence may reopen affected decisions; absent new evidence, preserve learner's prior refusal and reason.

## Platform and permission gates

- Dynamic Stage order is the next enabled `position`; a stage advance request requires a student actor, active branch, `IN_PROGRESS` instance, and student reflection. Teacher decision is a separate authorized action; only approval creates the next Stage instance. Rollback and branch creation are also student-submitted requests followed by teacher decision.
- v2 Worksheet operations are tied to current branch, Stage instance, template and schema version. An update uses `expected_revision`; each actual change records a revision, source message refs and actor type. Worksheet save is not Stage completion.
- `proposal_agent_status`, `proposal_get_context`, `proposal_list_skills`, `proposal_get_skill`, `proposal_list_worksheet_templates`, `proposal_list_worksheets`, `proposal_create_worksheet` are Remote MCP operations. `stage_session` and `cwd` are legacy Bridge compatibility; they are not Remote MCP session scope. The seed's connection section still directs old plugin/`proposal_read_project` usage and therefore is not a valid Remote MCP procedure.
- Tool receipt must exist before claiming a write. MCP business operations remain subject to branch/Stage Research Session scope; the agent cannot use a read-only scope to write or claim official submission/approval.

## Explicit SPEC_GAPs

- Teacher-configured dynamic Stage `requirements` are text, without structured per-activity `must_complete` predicates.
- Local activity has no Worksheet template; no Worksheet-based gate can be inferred.
- The seed's A–F process is more specific than dynamic Stage requirements and is still bundled with obsolete local Bridge instructions.
- The exact evidence threshold for Stage A, B and D, and the full readiness predicate for E/F, is not encoded in the dynamic Stage contract. The Skill's local instructions apply where explicit; otherwise workflow cases must return `UNKNOWN` rather than invent a gate.
