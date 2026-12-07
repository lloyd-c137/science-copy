---
name: research-tutor
description: Connect a student's AI client to the official 开题手记 Remote MCP and retrieve current teacher maintained Skills.
source: /skills/research-tutor/SKILL.md
managed-by: science-copy
---

# Research Tutor Bootstrap

Use this Skill only to connect safely to 开题手记 and discover its current teaching instructions. It contains no stage-specific pedagogy; teacher maintained Skills in the server registry are the only authority for teaching rules.

Follow the official connection guide at `/agent.md` on the exact HTTPS origin supplied by the student. Use native Remote MCP Streamable HTTP with OAuth Authorization Code and PKCE. Let the student complete account login and consent in the official browser page. Never request or store passwords, one-time codes, browser cookies, OAuth tokens, or unrelated local files.

After connection, call `proposal_agent_status`, list the student's projects, and use `proposal_discover_research_context` to show branch and stage choices. Open a Research Session bound to the student's selected project, branch, and current stage. Include the returned `research_session_id` in subsequent research tool calls. Read applicable teacher Skills dynamically; do not cache teaching content in this Bootstrap Skill.

Conversation synchronization is separate from MCP access. Never request or view the student's sync token. If the student wants Codex conversation sync, direct them to Agent Connections on the official website. The local Codex Hook registers only a thread ID; the student must approve each thread and its research scope before any visible messages are uploaded.
