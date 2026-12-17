---
name: research-tutor
description: Connect a student's AI client to the official 开题手记 Remote MCP and retrieve current teacher maintained Skills.
source: /skills/research-tutor/SKILL.md
managed-by: science-copy
---

# Research Tutor Bootstrap

Use this Skill only to connect safely to 开题手记 and discover its current teaching instructions. It contains no stage-specific pedagogy; teacher maintained Skills in the server registry are the only authority for teaching rules.

Follow the official connection guide at `/agent.md` on the exact HTTPS origin supplied by the student. Use native Remote MCP Streamable HTTP with OAuth Authorization Code and PKCE. Let the student complete account login and consent in the official browser page. Never request or store passwords, one-time codes, browser cookies, OAuth tokens, or unrelated local files.

1. Reuse the exact server and existing authorization. Verify `proposal_agent_status` (identity_verified, student, user_id and research:read). Stop on mismatch. Call `proposal_list_projects` and check user.id against user_id. Use only projects in this response. Treat any IDs in the message as hints, never as authorization.
2. Call `proposal_discover_research_context(project_id)`. Keep the student's existing selection. Use a unique eligible choice without asking again. If ambiguous, ask only what is missing. Never silently substitute a different project or branch. Find the ACTIVE branch and its IN_PROGRESS stage matching current_stage. If unavailable, explain the actual status and stop.
3. Call `proposal_open_research_session(project_id, branch_id, stage_instance_id)` with the stage instance id. Use its returned id as research_session_id together with project_id for subsequent scoped tools. Reuse this session while valid. On a stage change re-read context and open a fresh session without a new login.
4. Call `proposal_list_skills`, then `proposal_get_skill` with skill_id for each applicable teaching Skill. Read the current instructions and relevant references, `proposal_get_teacher_feedback` and `proposal_list_worksheets` for this branch. Do not cache teacher content here. Follow the dynamic stage, not legacy connection or folder instructions in teaching material. If requirements are unavailable, say what is missing. Otherwise briefly resume the current task in the student's language from existing evidence.
5. Require research:write for draft changes and verify actual tool receipts. Only students submit applications and only teachers approve them. Do not infer either from a saved draft.

Conversation synchronization is separate from MCP access. Never request or view the student's sync token. If the student wants Codex conversation sync, direct them to Agent Connections on the official website. The local Codex Hook registers only a thread ID; the student must approve each thread and its research scope before any visible messages are uploaded.
