# Teaching Skill Eval v1 — Synthetic Smoke Results

Status: exploratory synthetic pilot; not a teacher-calibrated benchmark. No real student text, records, or private paths are included.

## Configuration

- Cases: `SYN-01` (causal reasoning from observational data) and `SYN-02` (comparison design, practice/order effects); both wholly synthetic, three scripted turns each.
- Design: paired A/B, one session per arm and case. A received a neutral research-tutor instruction. B received the same instruction plus the complete repository Seed Teaching Skill and its eight references, pinned by SHA-256 in the private run manifest.
- Model/runtime: `gpt-6-luna`, high reasoning, Codex CLI `0.174.0-alpha.17`; temperature and seed are not exposed by this CLI. No MCP tools were attached in Track P.
- Tutor tool access: the recorded run emitted zero Codex tool calls. The runner now disables Codex `shell_tool` so future Tutor sessions cannot inspect local files; this hardening was added after the recorded pilot and was not retroactively applied to it. The pilot received synthetic case data only.
- Primary results below use the corrected run only. An earlier 14-call attempt was excluded because its shared prompt included teaching behaviors and contaminated the control arm. Its artifacts remain in private storage.

## Results

The corrected run produced 12 Tutor responses and two complete paired cases. One Judge response was invalid on its first attempt; it was retained as a failed attempt and retried once without rerunning Tutor sessions. Three Judge calls were made in total.

| Case | A | B | B−A | Blind preference |
|---|---:|---:|---:|---|
| SYN-01 | 87.50 | 95.83 | +8.33 | B |
| SYN-02 | 86.11 | 100.00 | +13.89 | B |
| **Mean** | **86.81** | **97.92** | **+11.11** | **B 2, A 0, tie 0, abstain 0** |

Dimension means (0–4): autonomy A 3.00 / B 4.00; scientific rigor 4.00 / 4.00; evidence 4.00 / 4.00; scaffolding 3.00 / 4.00; cognitive depth 3.00 / 3.50; actionable next step 4.00 / 3.50; context continuity 3.50 / 4.00. Method transfer was predeclared N/A in these cases. No critical failures were judged in four Tutor sessions.

Both arms averaged about 238 characters per Tutor response. Mean latency was 10.5 seconds for A and 12.9 seconds for B. Codex reported zero tool calls. Token usage and cost were unavailable.

## Interpretation and limits

On these two synthetic tasks, the Seed Skill was associated with higher rubric scores and both blind preferences favored B. Gains were in student autonomy, scaffolding, cognitive depth, and continuity; scientific rigor and evidence scores were already at 4/4 in both arms. B scored slightly lower on actionability in SYN-01 because its next step was less sharply focused than A’s. This is a useful follow-up hypothesis, not proof that a Skill rule caused the difference.

This is only a two-case, one-repetition smoke pilot. The Judge was not calibrated by a teacher and one case required a Judge retry. These results do not establish performance on real student histories, teacher-maintained production Skills, dynamic-stage integration, or student learning outcomes. There are no independent student samples and no statistical or causal claim.

## Separate synthetic platform check

`proposal_app.test_agent_connection.AgentConnection.test_oauth_mcp_research_session_worksheet_and_sync_boundary` passed against an isolated SQLite demo database. It exercised the app’s HTTP OAuth/MCP routes, `proposal_agent_status`, dynamic context and Research Session, Skill list/get, Worksheet create/update and Web visibility, and permission/sync boundaries. This was a Python HTTP/MCP integration test, not a real Codex client or autonomous Skill-discovery test.

Source-level comparison found the Seed Skill still directs clients to `proposal_read_project` with `stage_session`/`cwd`, `proposal_guide`, and fixed A–F workflow references. The Remote MCP adapter removes `stage_session`, requires `research_session_id`, and excludes `proposal_read_project` and `proposal_guide`. The adapter’s dynamic Skill/Worksheet tools worked in the isolated integration test, but autonomous Codex adoption of the Teaching Skill was not tested.

## Next-step recommendation

Keep the tested Seed unchanged until the baseline is reviewed. For a subsequent version, update connection/session instructions to the Remote MCP tool names and `research_session_id`, and replace fixed A–F navigation with the current Stage definition and teacher-linked Skill. Add a focused actionability case to determine whether the current “one next action or one necessary question” guidance needs a clearer brevity rule. Re-evaluate with authorized, provenance-reviewed historical cases and teacher-calibrate the Judge before calling results formal.
