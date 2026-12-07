"""One isolated end-to-end test for Remote MCP authorization and data scope."""
import base64
import hashlib
import http.client
import json
import secrets
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from unittest.mock import patch

from . import codex_sync_hook, server, v2_platform


class AgentConnection(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = str(Path(self.temp.name) / "isolated.sqlite3")
        self.http = server.serve(self.db, 0, demo=True)
        self.origin = self.http.agent_origin
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join(timeout=3)

    def request(self, method, path, *, body=None, headers=None, form=False, allow_redirect=False):
        headers = dict(headers or {})
        data = None
        if body is not None:
            data = urlencode(body).encode() if form else json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded" if form else "application/json")
        conn = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=8)
        conn.request(method, path, body=data, headers=headers)
        response = conn.getresponse()
        result = response.read()
        answer = (response.status, {key.lower(): value for key, value in response.getheaders()}, result)
        conn.close()
        if answer[0] >= 400:
            return answer
        return answer

    @staticmethod
    def json_body(response):
        return json.loads(response[2])

    def test_oauth_mcp_research_session_worksheet_and_sync_boundary(self):
        metadata = self.request("GET", "/.well-known/oauth-authorization-server")
        self.assertEqual(200, metadata[0])
        self.assertIn("none", self.json_body(metadata)["token_endpoint_auth_methods_supported"])
        with closing(server.connect(self.db)) as conn, conn:
            project = conn.execute("SELECT id FROM projects WHERE student='U2' ORDER BY rowid LIMIT 1").fetchone()[0]
            student = {"id": "U2", "role": "student"}
            teacher = {"id": "U1", "role": "teacher"}
            context = v2_platform.context(conn, student, project)
            branch = context["active_branch"]
            stage = next(item for item in branch["stages"] if item["stage"] == branch["current_stage"])
            application = v2_platform.handle(conn, student, "POST", f"/api/v2/projects/{project}/branches", {
                "source_branch": branch["id"], "stage_id": stage["stage"], "reason": "isolated branch-scope fixture"})
            v2_platform.handle(conn, teacher, "POST", f"/api/v2/review-requests/{application['id']}", {"decision": "APPROVED"})
            activity = conn.execute("SELECT activity FROM projects WHERE id=?", (project,)).fetchone()[0]
            template = v2_platform.handle(conn, teacher, "POST", "/api/v2/worksheet-templates", {
                "activity_id": activity, "name": "Remote MCP observation",
                "schema": {"fields": [{"id": "observation", "label": "Observation", "type": "long_text", "required": True}]},
                "stage_ids": [stage["stage"]],
            })

        # Register a public native client and complete the browser-owned PKCE grant.
        redirect_uri = f"http://127.0.0.1:{self.http.server_port}/callback"
        registered = self.request("POST", "/register", body={
            "client_name": "Isolated integration test", "redirect_uris": [redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        })
        self.assertEqual(201, registered[0], registered[2])
        client_id = self.json_body(registered)["client_id"]
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        auth_query = urlencode({"response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri,
            "code_challenge": challenge, "code_challenge_method": "S256", "state": "state-test",
            "resource": self.origin + "/mcp", "scope": "research:read research:write"})
        authorized = self.request("GET", "/authorize?" + auth_query)
        self.assertEqual(302, authorized[0], authorized[2])
        consent_path = urlsplit(authorized[1]["location"]).path + "?" + urlsplit(authorized[1]["location"]).query
        page = self.request("GET", consent_path)
        self.assertEqual(200, page[0])
        login = self.request("POST", "/api/login", body={"username": "student", "password": "yanjiu123"})
        self.assertEqual(200, login[0])
        cookie = login[1]["set-cookie"].split(";", 1)[0]
        approved = self.request("POST", consent_path,
            headers={"Cookie": cookie}, form=True,
            body={"decision": "approve", "scope_research:read": "on", "scope_research:write": "on"})
        self.assertEqual(303, approved[0], approved[2])
        code = dict(item.split("=", 1) for item in urlsplit(approved[1]["location"]).query.split("&"))["code"]
        bad_pkce = self.request("POST", "/token", form=True, body={"grant_type": "authorization_code", "client_id": client_id,
            "code": code, "redirect_uri": redirect_uri, "code_verifier": "wrong-code-verifier", "resource": self.origin + "/mcp"})
        self.assertEqual(400, bad_pkce[0])
        token_response = self.request("POST", "/token", form=True, body={"grant_type": "authorization_code",
            "client_id": client_id, "code": code, "redirect_uri": redirect_uri, "code_verifier": verifier,
            "resource": self.origin + "/mcp"})
        self.assertEqual(200, token_response[0], token_response[2])
        tokens = self.json_body(token_response)
        access, refresh = tokens["access_token"], tokens["refresh_token"]
        auth_header = {"Authorization": "Bearer " + access}

        def mcp(payload, session=None):
            headers = {**auth_header, "Accept": "application/json, text/event-stream", "Content-Type": "application/json",
                       "MCP-Protocol-Version": "2025-03-26"}
            if session: headers["MCP-Session-Id"] = session
            response = self.request("POST", "/mcp", headers=headers, body=payload)
            self.assertEqual(200, response[0], response[2])
            data = next(line[6:] for line in response[2].decode().splitlines() if line.startswith("data: "))
            return json.loads(data), response[1].get("mcp-session-id")

        initialized, transport_session = mcp({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}})
        self.assertIn("serverInfo", initialized["result"])
        tools, _ = mcp({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "proposal_agent_status", "arguments": {}}}, transport_session)
        identity = json.loads(tools["result"]["content"][0]["text"])
        self.assertTrue(identity["identity_verified"])

        discovered, _ = mcp({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "proposal_discover_research_context", "arguments": {"project_id": project}}}, transport_session)
        discovered_ctx = json.loads(discovered["result"]["content"][0]["text"])
        discovered_branch = next(item for item in discovered_ctx["branches"] if item["id"] == branch["id"])
        current_stage = next(item for item in discovered_branch["stages"] if item["stage"] == discovered_branch["current_stage"])
        opened, _ = mcp({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
            "name": "proposal_open_research_session", "arguments": {"project_id": project,
                "branch_id": branch["id"], "stage_instance_id": current_stage["id"]}}}, transport_session)
        research_session = json.loads(opened["result"]["content"][0]["text"])
        self.assertEqual(project, research_session["project_id"])
        listed, _ = mcp({"jsonrpc": "2.0", "id": 41, "method": "tools/call", "params": {
            "name": "proposal_list_worksheet_templates", "arguments": {"project_id": project,
                "research_session_id": research_session["id"]}}}, transport_session)
        self.assertFalse(listed["result"].get("isError"), listed["result"].get("content"))
        self.assertIn(template["id"], listed["result"]["content"][0]["text"])

        created, _ = mcp({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
            "name": "proposal_create_worksheet", "arguments": {"project_id": project,
                "branch_id": branch["id"], "stage_instance_id": current_stage["id"], "template_id": template["id"],
                "research_session_id": research_session["id"],
                "request_id": "agent-worksheet-1", "data": {"observation": "Synthetic isolated observation"}}}}, transport_session)
        if created.get("result", {}).get("isError"):
            self.fail(created["result"]["content"][0]["text"])
        worksheet = json.loads(created["result"]["content"][0]["text"])
        with closing(server.connect(self.db)) as conn:
            row = conn.execute("SELECT created_by_type,created_by_agent,created_research_session FROM v2_worksheets WHERE id=?", (worksheet["id"],)).fetchone()
            self.assertEqual(("agent", identity["id"], research_session["id"]), tuple(row))
            other_branch = conn.execute("SELECT id FROM v2_branches WHERE project=? AND id<>? LIMIT 1", (project, branch["id"])).fetchone()

        # Agent cannot switch branches or submit the student's formal branch request.
        if other_branch:
            blocked = self.request("GET", f"/api/v2/branches/{other_branch[0]}/worksheets",
                headers={**auth_header, "X-Research-Session": research_session["id"]})
            self.assertEqual(403, blocked[0])
        branch_request = self.request("POST", f"/api/v2/projects/{project}/branches",
            headers={**auth_header, "X-Research-Session": research_session["id"]},
            body={"source_branch": branch["id"], "stage_id": stage["stage"], "reason": "not authorized"})
        self.assertEqual(403, branch_request[0])

        # The hook credential can register an explicitly opted-in teaching thread,
        # but cannot upload until the student binds and approves that thread.
        agent_id = identity["id"]
        sync_setup = self.request("POST", f"/api/agents/{agent_id}/sync-credential", headers={"Cookie": cookie}, body={})
        self.assertEqual(200, sync_setup[0], sync_setup[2])
        sync_token = self.json_body(sync_setup)["sync_token"]
        thread_id = secrets.token_hex(16)
        sync_headers = {"Authorization": "Bearer " + sync_token}
        registration = self.request("POST", "/api/agent/conversation-sync/register", headers=sync_headers, body={"thread_id": thread_id})
        self.assertEqual("PENDING", self.json_body(registration)["status"])
        messages = [{"id": "visible-user-1", "role": "user", "text": "我观察到叶片有变化。", "time": "2026-12-07T10:00:00Z", "ordinal": 0},
                    {"id": "visible-assistant-1", "role": "assistant", "text": "我们先区分观察和解释。", "time": "2026-12-07T10:00:04Z", "ordinal": 1}]
        denied_upload = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                     body={"thread_id": thread_id, "messages": messages})
        self.assertEqual(403, denied_upload[0])
        approval = self.request("POST", f"/api/agents/{agent_id}/sync-requests/{self.json_body(registration)['request_id']}/approve",
            headers={"Cookie": cookie}, body={"project_id": project, "branch_id": branch["id"], "stage_instance_id": current_stage["id"]})
        self.assertEqual(200, approval[0], approval[2])
        uploaded = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                body={"thread_id": thread_id, "messages": messages})
        self.assertEqual({"status": "synced", "inserted": 2, "synced_messages": 2, "thread_id": thread_id}, self.json_body(uploaded))
        duplicate = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                 body={"thread_id": thread_id, "messages": messages})
        self.assertEqual(0, self.json_body(duplicate)["inserted"])
        archive = self.request("GET", f"/api/projects/{project}/discussions?branch_id={branch['id']}",
            headers={**auth_header, "X-Research-Session": research_session["id"]})
        self.assertEqual(200, archive[0], archive[2])
        synced_archive = self.json_body(archive)
        self.assertIn("visible-user-1", json.dumps(synced_archive, ensure_ascii=False))
        self.assertIn('"source": "codex"', json.dumps(synced_archive, ensure_ascii=False))
        grant_id = self.json_body(approval)["id"]
        revoked = self.request("POST", f"/api/agents/{agent_id}/sync-grants/{grant_id}/revoke", headers={"Cookie": cookie}, body={})
        self.assertEqual(200, revoked[0])
        after_revoke = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                    body={"thread_id": thread_id, "messages": messages})
        self.assertEqual(403, after_revoke[0])
        archived_after_revoke = self.request("GET", f"/api/projects/{project}/discussions?branch_id={branch['id']}",
            headers={**auth_header, "X-Research-Session": research_session["id"]})
        self.assertIn("visible-user-1", json.dumps(self.json_body(archived_after_revoke), ensure_ascii=False))
        re_registration = self.request("POST", "/api/agent/conversation-sync/register", headers=sync_headers, body={"thread_id": thread_id})
        self.assertEqual("PENDING", self.json_body(re_registration)["status"])
        re_approval = self.request("POST", f"/api/agents/{agent_id}/sync-requests/{self.json_body(re_registration)['request_id']}/approve",
            headers={"Cookie": cookie}, body={"project_id": project, "branch_id": branch["id"], "stage_instance_id": current_stage["id"]})
        self.assertEqual(grant_id, self.json_body(re_approval)["id"])
        duplicate_after_regrant = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                               body={"thread_id": thread_id, "messages": messages})
        self.assertEqual(0, self.json_body(duplicate_after_regrant)["inserted"])

        # The MCP SDK rejects a token whose OAuth resource does not match /mcp.
        with closing(server.connect(self.db)) as conn, conn:
            token_hash = hashlib.sha256(access.encode()).hexdigest()
            conn.execute("UPDATE agent_tokens SET resource='https://wrong.example/mcp' WHERE token_hash=?", (token_hash,))
        wrong_audience = self.request("POST", "/mcp", headers={"Authorization": "Bearer " + access,
            "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}, body={"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
        self.assertEqual(401, wrong_audience[0])
        with closing(server.connect(self.db)) as conn, conn:
            conn.execute("UPDATE agent_tokens SET resource=? WHERE token_hash=?", (self.origin + "/mcp", token_hash))

        # Refresh rotation works; reuse invalidates the full token family.
        rotated_response = self.request("POST", "/token", form=True, body={"grant_type": "refresh_token", "client_id": client_id,
            "refresh_token": refresh, "resource": self.origin + "/mcp"})
        self.assertEqual(200, rotated_response[0], rotated_response[2])
        rotated = self.json_body(rotated_response)
        oauth_revoke = self.request("POST", "/revoke", form=True, body={"client_id": client_id,
            "token": rotated["access_token"], "token_type_hint": "access_token"})
        self.assertEqual(200, oauth_revoke[0], oauth_revoke[2])
        oauth_denied = self.request("POST", "/mcp", headers={"Authorization": "Bearer " + rotated["access_token"],
            "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}, body={"jsonrpc": "2.0", "id": 8, "method": "tools/list"})
        self.assertEqual(401, oauth_denied[0])
        reused = self.request("POST", "/token", form=True, body={"grant_type": "refresh_token", "client_id": client_id,
            "refresh_token": refresh, "resource": self.origin + "/mcp"})
        self.assertEqual(400, reused[0])
        agent_revoke = self.request("POST", f"/api/agents/{agent_id}/revoke", headers={"Cookie": cookie}, body={})
        self.assertEqual(200, agent_revoke[0])
        self.assertTrue(self.json_body(agent_revoke)["revoked"])


class CodexHookVisibility(unittest.TestCase):
    def test_hook_registers_only_explicit_visible_opt_in(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            (home / "science-copy-sync.json").write_text(json.dumps({
                "origin": "https://research.example", "sync_token": "t" * 48}), encoding="utf-8")
            thread = "a" * 32
            transcript = home / "visible.jsonl"

            def write_transcript(opt_in):
                user_text = (codex_sync_hook.SYNC_OPT_IN + "\n" if opt_in else "") + "我观察到叶片有变化。"
                rows = [
                    {"type": "session_meta", "payload": {"id": thread}},
                    {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "turn-1"}},
                    {"type": "event_msg", "timestamp": "2026-12-07T10:00:00Z", "payload": {"type": "item_completed", "turn_id": "turn-1", "thread_id": thread,
                        "item": {"id": "user-1", "type": "UserMessage", "content": [{"type": "text", "text": user_text}]}}},
                    {"type": "event_msg", "timestamp": "2026-12-07T10:00:01Z", "payload": {"type": "item_completed", "turn_id": "turn-1", "thread_id": thread,
                        "item": {"id": "analysis-1", "type": "AgentMessage", "phase": "analysis", "content": [{"type": "text", "text": "hidden"}]}}},
                    {"type": "event_msg", "timestamp": "2026-12-07T10:00:04Z", "payload": {"type": "item_completed", "turn_id": "turn-1", "thread_id": thread,
                        "item": {"id": "assistant-1", "type": "AgentMessage", "phase": "final_answer", "content": [{"type": "text", "text": "先区分观察和解释。"}]}}},
                ]
                transcript.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")

            calls = []
            event = {"hook_event_name": "Stop", "session_id": thread, "transcript_path": str(transcript)}
            with patch.dict(os.environ, {"CODEX_HOME": str(home)}), patch("sys.stdin") as stdin, \
                 patch.object(codex_sync_hook, "call", side_effect=lambda *args: calls.append(args)), \
                 patch.object(codex_sync_hook, "sync_approved"):
                for opt_in in (False, True):
                    calls.clear()
                    write_transcript(opt_in)
                    stdin.read = lambda: json.dumps(event)
                    self.assertEqual(0, codex_sync_hook.main())
                    registrations = [call for call in calls if call[2].endswith("/register")]
                    self.assertEqual(opt_in, bool(registrations))
                    visible = codex_sync_hook.visible_messages(transcript, thread)
                    self.assertEqual(["user-1", "assistant-1"], [message["id"] for message in visible])
                    self.assertNotIn("hidden", json.dumps(visible))


if __name__ == "__main__":
    unittest.main()
