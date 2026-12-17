"""One isolated end-to-end test for Remote MCP authorization and data scope."""
import base64
import hashlib
import html
import http.client
import json
import secrets
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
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
        guide = self.request("GET", "/agent.md")[2].decode()
        self.assertIn(self.origin+"/mcp", guide)
        script = self.request("GET", "/codex-bootstrap.mjs")[2]
        self.assertIn(hashlib.sha256(script).hexdigest(), guide)
        resource = self.json_body(self.request("GET", "/.well-known/oauth-protected-resource/mcp"))
        self.assertEqual(resource["scopes_supported"], ["research:read", "research:write"])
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
        self.assertIn("content-security-policy", page[1])
        login = self.request("POST", "/api/login", body={"username": "student", "password": "yanjiu123"})
        self.assertEqual(200, login[0])
        cookie = login[1]["set-cookie"].split(";", 1)[0]
        consent_page = self.request("GET", consent_path, headers={"Cookie":cookie})
        self.assertEqual(200,consent_page[0])
        for header in ("content-security-policy","x-content-type-options","x-frame-options","referrer-policy","cache-control"):
            self.assertIn(header,consent_page[1],f"{header} was lost by the public HTTP proxy")
        self.assertIn("connect-src 'self'",consent_page[1]["content-security-policy"])
        self.assertEqual("nosniff",consent_page[1]["x-content-type-options"])
        self.assertEqual("DENY",consent_page[1]["x-frame-options"])
        self.assertEqual("no-referrer",consent_page[1]["referrer-policy"])
        csrf_match=re.search(rb'name="csrf" value="([^"]+)"',consent_page[2])
        self.assertIsNotNone(csrf_match)
        csrf=csrf_match.group(1).decode()
        csrf_cookie=consent_page[1]["set-cookie"].split(";",1)[0]
        stale_consent=self.request("POST",consent_path,headers={"Cookie":cookie},form=True,
            body={"decision":"approve","csrf":csrf,"scope_research:read":"on"})
        self.assertEqual(403,stale_consent[0])
        approved = self.request("POST", consent_path,
            headers={"Cookie": cookie+"; "+csrf_cookie}, form=True,
            body={"decision": "approve", "csrf":csrf,"scope_research:read": "on", "scope_research:write": "on"})
        self.assertEqual(200, approved[0], approved[2])
        self.assertIn("授权已完成".encode(), approved[2])
        self.assertIn(b'http-equiv="refresh"',approved[2])
        pending=self.json_body(self.request("GET","/api/agents",headers={"Cookie":cookie}))[0]
        self.assertTrue(pending["pending"])
        self.assertFalse(pending["verified_at"])
        self.assertIn("返回 Codex".encode(), approved[2])
        callback = html.unescape(re.search(rb'href="([^"]+)"', approved[2]).group(1).decode())
        code = parse_qs(urlsplit(callback).query)["code"][0]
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

        # Denial is terminal, consumes the consent request, and cannot be replayed.
        deny_query=urlencode({"response_type":"code","client_id":client_id,"redirect_uri":redirect_uri,
            "code_challenge":challenge,"code_challenge_method":"S256","state":"deny-state",
            "resource":self.origin+"/mcp","scope":"research:read"})
        deny_auth=self.request("GET","/authorize?"+deny_query)
        deny_path=urlsplit(deny_auth[1]["location"]).path+"?"+urlsplit(deny_auth[1]["location"]).query
        deny_page=self.request("GET",deny_path,headers={"Cookie":cookie})
        deny_csrf=re.search(rb'name="csrf" value="([^"]+)"',deny_page[2]).group(1).decode()
        deny_cookie=deny_page[1]["set-cookie"].split(";",1)[0]
        denied=self.request("POST",deny_path,headers={"Cookie":cookie+"; "+deny_cookie},form=True,body={"decision":"deny","csrf":deny_csrf})
        self.assertEqual(200,denied[0])
        self.assertIn("你已拒绝授权".encode(),denied[2])
        denied_callback = html.unescape(re.search(rb'href="([^"]+)"', denied[2]).group(1).decode())
        self.assertEqual("access_denied",parse_qs(urlsplit(denied_callback).query)["error"][0])
        self.assertEqual(410,self.request("GET",deny_path)[0])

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
        agents=self.json_body(self.request("GET","/api/agents",headers={"Cookie":cookie}))
        self.assertFalse(agents[0]["pending"])
        self.assertTrue(agents[0]["renewable"])
        self.assertEqual(sorted(agents[0]["scopes"]), ["research:read", "research:write"])
        self.assertTrue(next(a for a in agents if a["id"]==identity["id"])["verified_at"])
        other_login=self.request("POST", "/api/login", body={"username":"student2","password":"yanjiu123"})
        self.assertEqual(200,other_login[0])
        other_cookie=other_login[1]["set-cookie"].split(";",1)[0]
        self.assertEqual([],self.json_body(self.request("GET","/api/agents",headers={"Cookie":other_cookie})))
        self.assertIn(self.request("GET",f"/api/v2/projects/{project}/context",headers={"Cookie":other_cookie})[0],(403,404))
        self.assertEqual(403,self.request("GET","/api/agents",headers=auth_header)[0])
        catalog,_=mcp({"jsonrpc":"2.0","id":22,"method":"tools/list"},transport_session)
        for tool in catalog["result"]["tools"]:
            self.assertNotIn(tool["name"],{"proposal_read_project","proposal_submit","proposal_review"})
            schema=tool["inputSchema"]
            self.assertNotIn("stage_session",schema["properties"])
            if "project_id" in schema["properties"] and tool["name"] not in {"proposal_open_research_session","proposal_discover_research_context"}:
                self.assertIn("research_session_id",schema["required"])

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
        skills, _ = mcp({"jsonrpc":"2.0","id":42,"method":"tools/call","params":{"name":"proposal_list_skills","arguments":{"project_id":project,"research_session_id":research_session["id"]}}},transport_session)
        self.assertFalse(skills["result"].get("isError"), skills["result"].get("content"))
        skill_rows=json.loads(skills["result"]["content"][0]["text"])
        self.assertTrue(skill_rows)
        skill, _ = mcp({"jsonrpc":"2.0","id":43,"method":"tools/call","params":{"name":"proposal_get_skill","arguments":{"project_id":project,"skill_id":skill_rows[0]["id"],"research_session_id":research_session["id"]}}},transport_session)
        self.assertFalse(skill["result"].get("isError"), skill["result"].get("content"))

        created, _ = mcp({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
            "name": "proposal_create_worksheet", "arguments": {"project_id": project,
                "branch_id": branch["id"], "stage_instance_id": current_stage["id"], "template_id": template["id"],
                "research_session_id": research_session["id"],
                "request_id": "agent-worksheet-1", "data": {"observation": "Synthetic isolated observation"}}}}, transport_session)
        if created.get("result", {}).get("isError"):
            self.fail(created["result"]["content"][0]["text"])
        worksheet = json.loads(created["result"]["content"][0]["text"])
        updated, _ = mcp({"jsonrpc":"2.0","id":51,"method":"tools/call","params":{"name":"proposal_create_worksheet","arguments":{
            "project_id":project,"branch_id":branch["id"],"stage_instance_id":current_stage["id"],"template_id":template["id"],
            "research_session_id":research_session["id"],"worksheet_id":worksheet["id"],"expected_revision":1,
            "request_id":"agent-worksheet-update","data":{"observation":"Synthetic isolated observation, updated"}}}},transport_session)
        self.assertFalse(updated["result"].get("isError"), updated["result"].get("content"))
        worksheet_update=json.loads(updated["result"]["content"][0]["text"])
        self.assertEqual(2,worksheet_update["revision"])
        web_copy=self.request("GET",f"/api/v2/branches/{branch['id']}/worksheets",headers={**auth_header,"X-Research-Session":research_session["id"]})
        self.assertEqual(200,web_copy[0],web_copy[2])
        same_worksheet=next(item for item in self.json_body(web_copy) if item["id"]==worksheet["id"])
        self.assertEqual(worksheet_update["data"],same_worksheet["data"])
        history=self.request("GET",f"/api/v2/branches/{branch['id']}/worksheets/{worksheet['id']}/history",headers={**auth_header,"X-Research-Session":research_session["id"]})
        self.assertEqual(200,history[0],history[2])
        self.assertEqual(2,len(self.json_body(history)))
        with closing(server.connect(self.db)) as conn:
            row = conn.execute("SELECT created_by_type,created_by_agent,created_research_session FROM v2_worksheets WHERE id=?", (worksheet["id"],)).fetchone()
            self.assertEqual(("agent", identity["id"], research_session["id"]), tuple(row))
            other_branch = conn.execute("SELECT id FROM v2_branches WHERE project=? AND id<>? LIMIT 1", (project, branch["id"])).fetchone()

        scoped={**auth_header,"X-Research-Session":research_session["id"]}
        for action in ("reset","workspace","progress"):
            self.assertEqual(403,self.request("POST",f"/api/projects/{project}/{action}",headers=scoped,body={})[0])
        with closing(server.connect(self.db)) as conn,conn:
            conn.execute("UPDATE agent_tokens SET scopes=? WHERE kind='access' AND agent_id=?",(json.dumps(["research:read"]),identity["id"]))
        read_only,_=mcp({"jsonrpc":"2.0","id":52,"method":"tools/call","params":{"name":"proposal_get_context","arguments":{
            "project_id":project,"research_session_id":research_session["id"]}}},transport_session)
        self.assertIn(branch["id"],read_only["result"]["content"][0]["text"])
        self.assertEqual(403,self.request("POST",f"/api/v2/branches/{branch['id']}/worksheets",headers=scoped,body={})[0])
        with closing(server.connect(self.db)) as conn,conn:
            conn.execute("UPDATE agent_tokens SET scopes=? WHERE kind='access' AND agent_id=?",(json.dumps(["research:read","research:write"]),identity["id"]))

        with closing(server.connect(self.db)) as conn,conn:
            conn.execute("DELETE FROM v2_activity_students WHERE student='U2' AND activity=?",(activity,))
        self.assertEqual(403,self.request("GET",f"/api/v2/branches/{branch['id']}/worksheets",headers=scoped)[0])
        with closing(server.connect(self.db)) as conn,conn:
            conn.execute("INSERT INTO v2_activity_students VALUES(?,?,?)",(activity,'U2','test'))
        # Agent cannot switch branches or submit the student's formal branch request.
        if other_branch:
            blocked = self.request("GET", f"/api/v2/branches/{other_branch[0]}/worksheets",
                headers={**auth_header, "X-Research-Session": research_session["id"]})
            self.assertEqual(403, blocked[0])
        branch_request = self.request("POST", f"/api/v2/projects/{project}/branches",
            headers={**auth_header, "X-Research-Session": research_session["id"]},
            body={"source_branch": branch["id"], "stage_id": stage["stage"], "reason": "not authorized"})
        self.assertEqual(403, branch_request[0])
        for kind, fields in (("STAGE_ADVANCE", {"reflection":"not authorized"}),
                             ("STAGE_ROLLBACK", {"target_stage":stage["stage"],"reason":"not authorized"})):
            denied_request=self.request("POST",f"/api/v2/projects/{project}/requests",
                headers={**auth_header,"X-Research-Session":research_session["id"]},
                body={"kind":kind,"branch_id":branch["id"],**fields})
            self.assertEqual(403,denied_request[0])
        denied_approval=self.request("POST","/api/v2/review-requests/not-a-request",
            headers={**auth_header,"X-Research-Session":research_session["id"]},body={"decision":"APPROVED"})
        self.assertEqual(403,denied_approval[0])

        # The hook credential can register an explicitly opted-in teaching thread,
        # but cannot upload until the student binds and approves that thread.
        agent_id = identity["id"]
        sync_setup = self.request("POST", f"/api/agents/{agent_id}/sync-credential", headers={"Cookie": cookie}, body={})
        self.assertEqual(200, sync_setup[0], sync_setup[2])
        sync_token = self.json_body(sync_setup)["sync_token"]
        thread_id = secrets.token_hex(16)
        sync_headers = {"Authorization": "Bearer " + sync_token}
        sync_write=self.request("POST",f"/api/v2/branches/{branch['id']}/worksheets",headers=sync_headers,body={})
        self.assertEqual(401,sync_write[0],"conversation-sync credentials must not authorize research data access")
        retired_plugin=self.request("GET","/api/plugin-downloads")
        self.assertEqual(410,retired_plugin[0])
        legacy_device=self.request("GET",f"/api/v2/projects/{project}/context",headers={"Authorization":"Bearer obsolete-device-token"})
        self.assertEqual(401,legacy_device[0])
        messages = [{"id": "visible-user-1", "role": "user", "text": "我观察到叶片有变化。", "time": "2026-12-07T10:00:00Z", "ordinal": 0},
                    {"id": "visible-assistant-1", "role": "assistant", "text": "我们先区分观察和解释。", "time": "2026-12-07T10:00:04Z", "ordinal": 1},
                    {"id": "visible-user-2", "role": "user", "text": "这是阶段结束前补充的观察。", "time": "2026-12-07T10:01:00Z", "ordinal": 2},
                    {"id": "visible-assistant-2", "role": "assistant", "text": "保留在原阶段历史中。", "time": "2026-12-07T10:01:04Z", "ordinal": 3}]
        messages.extend({"id":f"visible-{i}","role":"user" if i%2==0 else "assistant","text":f"已授权教学消息 {i}",
            "time":f"2026-12-07T10:02:{i:02d}Z","ordinal":i} for i in range(4,10))
        offline_messages=[{"id":f"offline-{i}","role":"user" if i%2==0 else "assistant","text":f"离线教学消息 {i}",
            "time":f"2026-12-07T10:03:{i:02d}Z","ordinal":i} for i in range(10,12)]
        registration = self.request("POST", "/api/agent/conversation-sync/register", headers=sync_headers, body={"thread_id":thread_id})
        self.assertEqual("PENDING", self.json_body(registration)["status"])
        denied_upload = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                     body={"thread_id": thread_id, "messages": messages})
        self.assertEqual(403, denied_upload[0])
        # Another authorized Agent must not register the same Codex Thread.
        other_agent="AG"+secrets.token_hex(16);other_sync_token=secrets.token_urlsafe(40)
        with closing(server.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO agent_identities(id,user_id,client_id,name,created) VALUES(?,?,?,?,?)",(other_agent,"U2",client_id,"Second fixture agent",time.time()))
            conn.execute("INSERT INTO agent_sync_credentials(id,agent_id,user_id,token_hash,created) VALUES(?,?,?,?,?)",("SC"+secrets.token_hex(18),other_agent,"U2",hashlib.sha256(other_sync_token.encode()).hexdigest(),time.time()))
        cross_agent=self.request("POST","/api/agent/conversation-sync/register",headers={"Authorization":"Bearer "+other_sync_token},body={"thread_id":thread_id})
        self.assertEqual(409,cross_agent[0])
        approval = self.request("POST", f"/api/agents/{agent_id}/sync-requests/{self.json_body(registration)['request_id']}/approve",
            headers={"Cookie": cookie}, body={"project_id": project, "branch_id": branch["id"], "stage_instance_id": current_stage["id"]})
        self.assertEqual(200, approval[0], approval[2])
        uploaded = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                body={"thread_id": thread_id, "messages": messages[:2]})
        self.assertEqual({"status": "synced", "inserted": 2, "synced_messages": 2, "thread_id": thread_id}, self.json_body(uploaded))
        tampered_message=dict(messages[0],text="伪造的历史改写")
        tampered=self.request("POST","/api/agent/conversation-sync/upload",headers=sync_headers,
            body={"thread_id":thread_id,"messages":[tampered_message]})
        self.assertEqual(409,tampered[0],"an acknowledged message must be immutable")
        continued = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
            body={"thread_id":thread_id,"messages":messages[2:10]})
        self.assertEqual(200,continued[0],continued[2])
        self.assertEqual(10,self.json_body(continued)["synced_messages"])

        # Teacher approval closes continuous sync at the last server receipt.
        student_advance=self.request("POST",f"/api/v2/projects/{project}/requests",headers={"Cookie":cookie},body={
            "kind":"STAGE_ADVANCE","branch_id":branch["id"],"reflection":"合成验收：确认原阶段记录已完成。"})
        self.assertEqual(200,student_advance[0],student_advance[2])
        teacher_login=self.request("POST","/api/login",body={"username":"teacher","password":"yanjiu123"})
        teacher_cookie=teacher_login[1]["set-cookie"].split(";",1)[0]
        stage_approval=self.request("POST",f"/api/v2/review-requests/{self.json_body(student_advance)['id']}",headers={"Cookie":teacher_cookie},body={"decision":"APPROVED"})
        self.assertEqual(200,stage_approval[0],stage_approval[2])
        rolled_back=self.request("POST",f"/api/v2/projects/{project}/requests",headers={"Cookie":cookie},body={
            "kind":"STAGE_ROLLBACK","branch_id":branch["id"],"target_stage":current_stage["stage"],"reason":"合成验收：归档旧分支"})
        self.assertEqual(200,rolled_back[0],rolled_back[2])
        rollback_approval=self.request("POST",f"/api/v2/review-requests/{self.json_body(rolled_back)['id']}",headers={"Cookie":teacher_cookie},body={"decision":"APPROVED"})
        self.assertEqual(200,rollback_approval[0],rollback_approval[2])
        with closing(server.connect(self.db)) as conn:
            old_branch=conn.execute("SELECT status FROM v2_branches WHERE id=?",(branch["id"],)).fetchone()[0]
        self.assertEqual("ARCHIVED",old_branch)
        old_write=self.request("POST",f"/api/v2/branches/{branch['id']}/worksheets",headers={**auth_header,"X-Research-Session":research_session["id"]},body={})
        self.assertIn(old_write[0],(403,409))
        delayed_upload=self.request("POST","/api/agent/conversation-sync/upload",headers=sync_headers,
            body={"thread_id":thread_id,"messages":offline_messages})
        self.assertEqual(409,delayed_upload[0])
        candidate=self.request("POST","/api/agent/conversation-sync/finalize",headers=sync_headers,body={
            "thread_id":thread_id,"boundary_message_id":offline_messages[-1]["id"],"boundary_ordinal":offline_messages[-1]["ordinal"]})
        self.assertEqual("confirmation_required",self.json_body(candidate)["status"])
        grant_id=self.json_body(approval)["id"]
        agent_cannot_confirm=self.request("POST",f"/api/agents/{agent_id}/sync-grants/{grant_id}/confirm-boundary",headers=auth_header,body={})
        self.assertEqual(403,agent_cannot_confirm[0],"only the student may confirm an offline history boundary")
        confirmed=self.request("POST",f"/api/agents/{agent_id}/sync-grants/{grant_id}/confirm-boundary",headers={"Cookie":cookie},body={})
        self.assertEqual(200,confirmed[0],confirmed[2])
        delayed_upload=self.request("POST","/api/agent/conversation-sync/upload",headers=sync_headers,
            body={"thread_id":thread_id,"messages":offline_messages})
        self.assertEqual(200,delayed_upload[0],delayed_upload[2])
        over_boundary=self.request("POST","/api/agent/conversation-sync/upload",headers=sync_headers,
            body={"thread_id":thread_id,"messages":[{"id":"later-stage-user","role":"user","text":"新阶段消息","time":"2026-12-07T10:04:00Z","ordinal":12}]})
        self.assertEqual(409,over_boundary[0])
        duplicate=self.request("POST","/api/agent/conversation-sync/upload",headers=sync_headers,body={"thread_id":thread_id,"messages":messages+offline_messages})
        self.assertEqual(0,self.json_body(duplicate)["inserted"])

        new_context, _ = mcp({"jsonrpc":"2.0","id":61,"method":"tools/call","params":{"name":"proposal_discover_research_context","arguments":{"project_id":project}}},transport_session)
        active_after_rollback=next(item for item in json.loads(new_context["result"]["content"][0]["text"])["branches"] if item["status"]=="ACTIVE")
        self.assertNotEqual(branch["id"],active_after_rollback["id"])
        archive = self.request("GET", f"/api/projects/{project}/discussions?branch_id={branch['id']}",
            headers={**auth_header, "X-Research-Session": research_session["id"]})
        self.assertEqual(200, archive[0], archive[2])
        synced_archive = self.json_body(archive)
        self.assertIn("visible-user-1", json.dumps(synced_archive, ensure_ascii=False))
        self.assertIn('"source": "codex"', json.dumps(synced_archive, ensure_ascii=False))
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
        changed_scope=self.request("POST",f"/api/agents/{agent_id}/sync-requests/{self.json_body(re_registration)['request_id']}/approve",headers={"Cookie":cookie},body={
            "project_id":project,"branch_id":active_after_rollback["id"],"stage_instance_id":active_after_rollback["stages"][0]["id"]})
        self.assertEqual(409,changed_scope[0])
        re_approval = self.request("POST", f"/api/agents/{agent_id}/sync-requests/{self.json_body(re_registration)['request_id']}/approve",
            headers={"Cookie": cookie}, body={"project_id": project, "branch_id": branch["id"], "stage_instance_id": current_stage["id"]})
        self.assertEqual(grant_id, self.json_body(re_approval)["id"])
        duplicate_after_regrant = self.request("POST", "/api/agent/conversation-sync/upload", headers=sync_headers,
                                               body={"thread_id": thread_id, "messages": messages+offline_messages})
        self.assertEqual(0, self.json_body(duplicate_after_regrant)["inserted"])
        with closing(server.connect(self.db)) as conn, conn:
            conn.execute("UPDATE users SET role='teacher' WHERE id='U2'")
        role_changed=self.request("POST","/mcp",headers={"Authorization":"Bearer "+access,
            "Accept":"application/json, text/event-stream","Content-Type":"application/json"},body={"jsonrpc":"2.0","id":99,"method":"tools/list"})
        self.assertEqual(401,role_changed[0])
        sync_role_changed=self.request("POST","/api/agent/conversation-sync/upload",headers=sync_headers,
            body={"thread_id":thread_id,"messages":messages})
        self.assertEqual(401,sync_role_changed[0])
        with closing(server.connect(self.db)) as conn, conn:
            conn.execute("UPDATE users SET role='student' WHERE id='U2'")
            conn.execute("UPDATE v2_user_status SET enabled=0 WHERE user='U2'")
        disabled_account=self.request("POST","/api/agent/conversation-sync/upload",headers=sync_headers,
            body={"thread_id":thread_id,"messages":messages})
        self.assertEqual(401,disabled_account[0])
        with closing(server.connect(self.db)) as conn, conn:
            conn.execute("UPDATE v2_user_status SET enabled=1 WHERE user='U2'")

        # The MCP SDK rejects a token whose OAuth resource does not match /mcp.
        with closing(server.connect(self.db)) as conn, conn:
            token_hash = hashlib.sha256(access.encode()).hexdigest()
            conn.execute("UPDATE agent_tokens SET resource='https://wrong.example/mcp' WHERE token_hash=?", (token_hash,))
        wrong_audience = self.request("POST", "/mcp", headers={"Authorization": "Bearer " + access,
            "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}, body={"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
        self.assertEqual(401, wrong_audience[0])
        expired=next(a for a in self.json_body(self.request("GET","/api/agents",headers={"Cookie":cookie})) if a["id"]==agent_id)
        self.assertEqual([], expired["scopes"])
        self.assertTrue(expired["renewable"])
        self.assertEqual(401,self.request("GET","/api/home",headers=auth_header)[0])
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


class AgentConnectionMigration(unittest.TestCase):
    def test_sync_boundary_upgrade_is_repeatable_and_preserves_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path=str(Path(directory)/"legacy.sqlite3")
            server.init_db(path)
            with closing(server.connect(path)) as conn, conn:
                conn.execute("INSERT INTO agent_clients(id,metadata,created) VALUES('legacy-client','{}',1)")
                conn.execute("INSERT INTO agent_identities(id,user_id,client_id,name,created) VALUES('legacy-agent','U2','legacy-client','Legacy',1)")
                conn.execute("INSERT INTO agent_sync_grants(id,agent_id,user_id,project_id,branch_id,stage_instance_id,thread_id,granted,revoked,research_session_id) VALUES('legacy-grant','legacy-agent','U2',(SELECT id FROM projects WHERE student='U2' LIMIT 1),(SELECT id FROM v2_branches WHERE project=(SELECT id FROM projects WHERE student='U2' LIMIT 1) LIMIT 1),'legacy-stage','legacy-thread',1,NULL,NULL)")
                conn.execute("INSERT INTO agent_sync_messages(grant_id,message_id,role,text,source_time,ordinal,source) VALUES('legacy-grant','legacy-visible-8','user','旧对话保留','2026-01-01T00:00:00Z',8,'codex')")
                for table,column in (("agent_sync_grants","boundary_message_id"),("agent_sync_grants","boundary_ordinal"),
                                     ("agent_sync_requests","boundary_message_id"),("agent_sync_requests","boundary_ordinal"),
                                     ("agent_authorizations","consent_csrf_hash")):
                    conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
            server.init_db(path)
            with closing(server.connect(path)) as conn:
                grant=conn.execute("SELECT boundary_message_id,boundary_ordinal FROM agent_sync_grants WHERE id='legacy-grant'").fetchone()
                self.assertEqual(("legacy-visible-8",8),tuple(grant))
                self.assertEqual(1,conn.execute("SELECT COUNT(*) FROM agent_sync_messages WHERE grant_id='legacy-grant'").fetchone()[0])
            server.init_db(path)
            with closing(server.connect(path)) as conn:
                self.assertEqual(1,conn.execute("SELECT COUNT(*) FROM agent_sync_grants WHERE id='legacy-grant'").fetchone()[0])
                self.assertEqual(1,conn.execute("SELECT COUNT(*) FROM agent_sync_messages WHERE grant_id='legacy-grant'").fetchone()[0])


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
                 patch.object(codex_sync_hook, "call", side_effect=lambda *args: calls.append(args)):
                for opt_in in (False, True):
                    calls.clear()
                    write_transcript(opt_in)
                    stdin.read = lambda: json.dumps(event)
                    self.assertEqual(0, codex_sync_hook.main())
                    registrations = [call for call in calls if call[2].endswith("/register")]
                    self.assertEqual(opt_in, bool(registrations))
                    if opt_in:
                        self.assertEqual({"thread_id":thread},registrations[0][3])
                    visible = codex_sync_hook.visible_messages(transcript, thread)
                    self.assertEqual(["user-1", "assistant-1"], [message["id"] for message in visible])
                    self.assertNotIn("hidden", json.dumps(visible))
                calls.clear()
                stdin.read=lambda:json.dumps({"hook_event_name":"SessionEnd","session_id":thread,"transcript_path":str(transcript),"reason":"other"})
                self.assertEqual(0,codex_sync_hook.main())
                finalizers=[call for call in calls if call[2].endswith('/finalize')]
                self.assertEqual(1,len(finalizers))
                self.assertEqual({"thread_id":thread,"boundary_message_id":"assistant-1","boundary_ordinal":1},finalizers[0][3])
                sends=[]
                grant={"thread_id":thread,"last_ordinal":0,"closed_at":None,"revoked":None}
                self.assertEqual([0,1],[message["ordinal"] for message in visible])
                self.assertTrue(transcript.is_file())
                with patch.object(codex_sync_hook,"call",side_effect=lambda *args:{"grants":[grant]}), \
                     patch.object(codex_sync_hook,"visible_messages",return_value=visible), \
                     patch.object(codex_sync_hook,"upload_messages",side_effect=lambda *args:sends.append(args)):
                    codex_sync_hook.sync_approved("https://research.example","t"*48,thread,str(transcript))
                self.assertEqual(["assistant-1"],[m["id"] for m in sends[0][3]])


if __name__ == "__main__":
    unittest.main()
