# Teaching Skill and Remote MCP compatibility

Source-level inventory from `proposal_app/agent_connection.py`, `coach_mcp.py`, and `v2_platform.py`. This is contract inspection only; no OAuth login, live MCP client, or student project was used.

## Current Remote MCP operations

The Remote MCP `tools/list` handler removes the legacy `stage_session` argument and adds server-issued `research_session_id` to project-scoped Coach tools. The available operations include:

- Identity and scope: `proposal_agent_status`, `proposal_discover_research_context`, `proposal_open_research_session`.
- Dynamic context and teaching configuration: `proposal_get_context`, `proposal_get_teacher_feedback`, `proposal_list_skills`, `proposal_get_skill`.
- Worksheets: `proposal_list_worksheet_templates`, `proposal_list_worksheets`, `proposal_create_worksheet` (create/update through the same version-aware operation).
- Research work: `proposal_save_continuity`, `proposal_quality_record`, `proposal_search_project_files`, `proposal_read_project_file`, `proposal_discussions`, `proposal_source`, `proposal_record`, `proposal_save_handoff`, `proposal_save_objects`, `proposal_log_search`, `proposal_check_alignment`, `proposal_focus`, `proposal_save_deliverable`, `proposal_recheck`, and `proposal_list_projects`.

Exact argument schemas are emitted from the current server at `tools/list`; this document does not substitute for runtime discovery.

## Scope, state, and authority

- Context discovery identifies accessible project branches and current dynamic Stage instances. The agent then opens a Research Session for a specific project, branch, and stage instance. OAuth identity remains separate from that session.
- Project-scoped calls carry `research_session_id`; the server client resolves its stored scope. A Stage change or branch switch requires a new Research Session, not new OAuth authorization. Do not use a process-global `current_branch` as a write scope.
- Stage definitions are teacher-configured and ordered per activity. `requirements` is text; the platform does not infer mastery predicates from it. A Skill must not turn an unspecified requirement into a platform completion gate.
- Worksheet operations require the project/branch/stage scope and an enabled template available for that Stage. Existing updates require the current worksheet and expected revision; server validation records revision, actor/source refs, and scope. A saved Worksheet is not an activity completion or formal submission.
- `proposal_save_handoff` and other research writes save draft records. The Remote MCP excludes `proposal_submit`; no student formal Stage request or teacher approval tool is exposed to the teaching agent. Formal requests are student actions in the web application; responsible teachers decide them through the review workflow. The tool must not claim either action happened without the relevant platform record.
- This local activity snapshot previously had no Worksheet templates. Treat Worksheet availability as conditional and query `proposal_list_worksheet_templates` in an authorized runtime; do not promise a Worksheet exists.

## Outdated Seed Skill references

The production Seed's connection section still instructs use of local `proposal_read_project`, `stage_session`, and a real `cwd`/`workspace`; later it points to `proposal_guide`. The Remote MCP excludes `proposal_read_project` and `proposal_guide`, strips `stage_session`, and binds through `research_session_id`; local working-directory fields do not establish remote scope. Legacy stdio/plugin tools may remain in source for older compatibility, but they are not the Remote MCP contract.

Candidate E removes these connection mechanics from teaching guidance and says to use only tools actually offered in the current session. This is a candidate-only edit; the production Seed and Registry were not changed.

## Integration boundary

The offline Codex evaluation exposed no tools. Therefore the above inventory is verified from server source and schemas, not from a native Codex OAuth/MCP session. Actual Skill discovery/version, Research Session establishment, Worksheet reads/writes, and platform receipts remain **NOT TESTED**. The earlier OAuth flow remains paused and was not restarted.
