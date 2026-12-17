"""Remote MCP OAuth and long-lived Agent identities.

OAuth wire handling and Streamable HTTP transport are provided by the official MCP
Python SDK. This module owns only the application records and consent decision.
"""
from __future__ import annotations

import hashlib
import html
import json
import secrets
import sqlite3
import time
from contextlib import closing
from urllib.parse import quote, urlencode, urlsplit

from mcp.server.auth.provider import (
    AccessToken, AuthorizationCode, AuthorizationParams, AuthorizeError,
    OAuthAuthorizationServerProvider, ProviderTokenVerifier, RefreshToken, RegistrationError, TokenError,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.lowlevel import Server
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.requests import Request
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route, request_response

RESEARCH_SCOPES = {"research:read", "research:write"}
ACCESS_SECONDS = 3600
REFRESH_SECONDS = 60 * 60 * 24 * 30


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class AgentAccessToken(AccessToken):
    agent_id: str


class AgentRefreshToken(RefreshToken):
    agent_id: str
    family: str


class AgentAuthorizationCode(AuthorizationCode):
    agent_id: str


class Provider(OAuthAuthorizationServerProvider):
    def __init__(self, db_path: str, origin: str):
        self.db_path, self.origin = db_path, origin.rstrip("/")

    def db(self):
        c = sqlite3.connect(self.db_path, timeout=12)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    async def get_client(self, client_id):
        with closing(self.db()) as c:
            row = c.execute("SELECT metadata FROM agent_clients WHERE id=?", (client_id,)).fetchone()
        return OAuthClientInformationFull.model_validate_json(row[0]) if row else None

    async def register_client(self, client_info):
        if not client_info.redirect_uris or not client_info.client_id:
            raise ValueError("OAuth client must register redirect URIs.")
        # Public MCP clients use PKCE and must not receive a client secret.
        if client_info.token_endpoint_auth_method != "none" or client_info.client_secret:
            raise RegistrationError("invalid_client_metadata", "Remote Agent clients must be public clients using PKCE.")
        with closing(self.db()) as c, c:
            c.execute("INSERT INTO agent_clients VALUES(?,?,?)", (client_info.client_id, client_info.model_dump_json(), time.time()))

    async def authorize(self, client, params: AuthorizationParams) -> str:
        if params.resource != self.origin + "/mcp":
            raise AuthorizeError("invalid_target", "The resource indicator must identify this MCP server.")
        requested = set(params.scopes or [])
        if requested - RESEARCH_SCOPES:
            raise AuthorizeError("invalid_scope", "One or more requested scopes are unsupported.")
        # Discovery clients sometimes omit scope; require a user-visible minimum.
        if not requested:
            requested = {"research:read", "research:write"}
        rid = secrets.token_urlsafe(32)
        with closing(self.db()) as c, c:
            c.execute("INSERT INTO agent_authorizations(id,client_id,redirect_uri,redirect_explicit,code_challenge,state,scopes,resource,created,expires) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (rid, client.client_id, str(params.redirect_uri), int(params.redirect_uri_provided_explicitly), params.code_challenge, params.state, json.dumps(sorted(requested)), params.resource, time.time(), time.time()+600))
        return self.origin + "/oauth/consent?" + urlencode({"request": rid})

    async def load_authorization_code(self, client, authorization_code):
        with closing(self.db()) as c:
            row = c.execute("SELECT * FROM agent_authorizations WHERE code_hash=? AND client_id=? AND approved=1 AND code_expires>?", (digest(authorization_code), client.client_id, time.time())).fetchone()
        if not row:
            return None
        return AgentAuthorizationCode(code=authorization_code, scopes=json.loads(row["scopes"]), expires_at=row["code_expires"], client_id=client.client_id, code_challenge=row["code_challenge"], redirect_uri=row["redirect_uri"], redirect_uri_provided_explicitly=bool(row["redirect_explicit"]), resource=row["resource"], subject=row["user_id"], agent_id=row["agent_id"])

    def _issue(self, c, *, client_id, user_id, agent_id, scopes, resource, family):
        access, refresh = secrets.token_urlsafe(40), secrets.token_urlsafe(48)
        now = time.time()
        c.execute("INSERT INTO agent_tokens VALUES(?,?,?,?,?,?,?,?,?,NULL)", (digest(access), family, "access", client_id, user_id, agent_id, json.dumps(scopes), resource, now+ACCESS_SECONDS))
        c.execute("INSERT INTO agent_tokens VALUES(?,?,?,?,?,?,?,?,?,NULL)", (digest(refresh), family, "refresh", client_id, user_id, agent_id, json.dumps(scopes), resource, now+REFRESH_SECONDS))
        c.execute("UPDATE agent_identities SET last_used=? WHERE id=?", (now, agent_id))
        return OAuthToken(access_token=access, expires_in=ACCESS_SECONDS, refresh_token=refresh, scope=" ".join(scopes))

    async def exchange_authorization_code(self, client, authorization_code):
        if not isinstance(authorization_code, AgentAuthorizationCode):
            raise TokenError("invalid_grant", "Authorization code is invalid.")
        with closing(self.db()) as c, c:
            row = c.execute("SELECT * FROM agent_authorizations WHERE code_hash=? AND approved=1 AND code_expires>?", (digest(authorization_code.code), time.time())).fetchone()
            if not row or row["client_id"] != client.client_id:
                raise TokenError("invalid_grant", "Authorization code has already been used or expired.")
            consumed=c.execute("UPDATE agent_authorizations SET approved=2 WHERE id=? AND approved=1", (row["id"],))
            if consumed.rowcount != 1:
                raise TokenError("invalid_grant", "Authorization code has already been used.")
            return self._issue(c, client_id=client.client_id, user_id=row["user_id"], agent_id=row["agent_id"], scopes=json.loads(row["scopes"]), resource=row["resource"], family=secrets.token_urlsafe(24))

    async def load_refresh_token(self, client, refresh_token):
        with closing(self.db()) as c:
            row = c.execute("SELECT * FROM agent_tokens WHERE token_hash=? AND kind='refresh' AND client_id=?", (digest(refresh_token), client.client_id)).fetchone()
        if not row or row["expires"] <= time.time():
            return None
        return AgentRefreshToken(token=refresh_token, client_id=row["client_id"], scopes=json.loads(row["scopes"]), expires_at=int(row["expires"]), resource=row["resource"], subject=row["user_id"], agent_id=row["agent_id"], family=row["family"])

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        with closing(self.db()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM agent_tokens WHERE token_hash=?", (digest(refresh_token.token),)).fetchone()
            if not row or row["expires"] <= time.time():
                raise TokenError("invalid_grant", "Refresh token is invalid or revoked.")
            if row["client_id"] != client.client_id:
                raise TokenError("invalid_grant", "Refresh token belongs to another client.")
            if row["revoked"]:
                c.execute("UPDATE agent_tokens SET revoked=? WHERE family=?", (time.time(), row["family"]))
                c.commit()
                raise TokenError("invalid_grant", "Refresh token reuse detected; this token family was revoked.")
            if scopes and ("research:read" not in scopes or not set(scopes).issubset(json.loads(row["scopes"]))):
                raise TokenError("invalid_scope", "Refresh cannot expand the granted scope.")
            c.execute("UPDATE agent_tokens SET revoked=? WHERE family=?", (time.time(), row["family"]))
            user = c.execute("SELECT s.enabled,u.role FROM v2_user_status s JOIN users u ON u.id=s.user WHERE s.user=?", (row["user_id"],)).fetchone()
            agent = c.execute("SELECT revoked FROM agent_identities WHERE id=?", (row["agent_id"],)).fetchone()
            if not user or not user["enabled"] or user["role"] != "student" or not agent or agent[0]:
                raise TokenError("invalid_grant", "The account or Agent authorization is no longer active.")
            return self._issue(c, client_id=client.client_id, user_id=row["user_id"], agent_id=row["agent_id"], scopes=scopes or json.loads(row["scopes"]), resource=row["resource"], family=row["family"])

    async def load_access_token(self, token):
        with closing(self.db()) as c, c:
            row = c.execute("SELECT t.*,a.revoked AS agent_revoked,s.enabled,u.role FROM agent_tokens t JOIN agent_identities a ON a.id=t.agent_id JOIN v2_user_status s ON s.user=t.user_id JOIN users u ON u.id=t.user_id WHERE t.token_hash=? AND t.kind='access'", (digest(token),)).fetchone()
        if not row or row["revoked"] or row["agent_revoked"] or not row["enabled"] or row["role"] != "student" or row["expires"] <= time.time():
            return None
        with closing(self.db()) as c, c:
            c.execute("UPDATE agent_identities SET last_used=? WHERE id=? AND revoked IS NULL", (time.time(), row["agent_id"]))
        return AgentAccessToken(token=token, client_id=row["client_id"], scopes=json.loads(row["scopes"]), expires_at=int(row["expires"]), resource=row["resource"], subject=row["user_id"], agent_id=row["agent_id"])

    async def revoke_token(self, token):
        with closing(self.db()) as c, c:
            row = c.execute("SELECT family FROM agent_tokens WHERE token_hash=?", (digest(token.token),)).fetchone()
            if row:
                c.execute("UPDATE agent_tokens SET revoked=? WHERE family=?", (time.time(), row["family"]))


def make_consent_handler(provider: Provider):
    def csrf_cookie_name(rid):
        return "agent_consent_" + hashlib.sha256(rid.encode()).hexdigest()[:20]

    def csrf_binding(rid, session_token, csrf):
        return digest(rid + "\0" + digest(session_token) + "\0" + csrf)

    async def consent(request: Request):
        rid = request.query_params.get("request", "")
        with closing(provider.db()) as c:
            row = c.execute("SELECT r.*,c.metadata FROM agent_authorizations r JOIN agent_clients c ON c.id=r.client_id WHERE r.id=? AND r.expires>? AND r.approved=0", (rid, time.time())).fetchone()
            raw = request.cookies.get("coach_session", "")
            user = None
            if raw:
                user = c.execute("SELECT u.id,u.name,u.role FROM sessions s JOIN users u ON u.id=s.user JOIN v2_user_status x ON x.user=u.id AND x.enabled=1 WHERE s.token=? AND s.expires>?", (digest(raw), time.time())).fetchone()
        if not row:
            return HTMLResponse("授权请求已过期或已处理，请回到 Agent 重试。", status_code=410)
        client = json.loads(row["metadata"])
        agent_name = html.escape(client.get("client_name") or "科研助理")
        if request.method == "POST":
            if not user:
                return HTMLResponse("请先登录教学网站，再重新打开授权链接。", status_code=401)
            if user["role"] != "student":
                return HTMLResponse("Agent 目前只允许绑定学生账号。", status_code=403)
            form = await request.form()
            csrf = request.cookies.get(csrf_cookie_name(rid), "")
            supplied = form.get("csrf", "")
            if (not csrf or not supplied or not secrets.compare_digest(csrf, supplied) or
                not secrets.compare_digest(row["consent_csrf_hash"] or "", csrf_binding(rid, raw, csrf))):
                return HTMLResponse("授权页面已失效或请求来源无法验证，请重新打开授权页面。", status_code=403)
            decision = form.get("decision")
            if decision not in ("approve", "deny"):
                return HTMLResponse("授权操作无效。", status_code=400)
            requested = set(json.loads(row["scopes"]))
            approved = requested & {scope for scope in RESEARCH_SCOPES if form.get("scope_" + scope) == "on"}
            if decision == "approve" and "research:read" not in approved:
                return HTMLResponse("必须至少授权研究只读范围。", status_code=400)
            agent_id = "AG" + secrets.token_hex(16) if decision == "approve" else None
            code = secrets.token_urlsafe(32) if decision == "approve" else None
            now = time.time()
            with closing(provider.db()) as c, c:
                c.execute("BEGIN IMMEDIATE")
                current = c.execute("""SELECT u.id,u.role FROM sessions s JOIN users u ON u.id=s.user
                    JOIN v2_user_status x ON x.user=u.id AND x.enabled=1 WHERE s.token=? AND s.expires>?""", (digest(raw), now)).fetchone()
                current_request = c.execute("SELECT * FROM agent_authorizations WHERE id=? AND expires>? AND approved=0", (rid, now)).fetchone()
                valid = bool(current_request and current and current["role"] == "student" and
                    secrets.compare_digest(current_request["consent_csrf_hash"] or "", csrf_binding(rid, raw, csrf)))
                if not valid:
                    return HTMLResponse("授权请求已过期、已处理或当前账号已失效，请重新连接。", status_code=409)
                if decision == "deny":
                    changed = c.execute("UPDATE agent_authorizations SET user_id=?,approved=3,consent_csrf_hash=NULL WHERE id=? AND approved=0 AND expires>?", (current["id"], rid, now))
                else:
                    changed = c.execute("UPDATE agent_authorizations SET user_id=?,agent_id=?,scopes=?,code_hash=?,code_expires=?,approved=1,consent_csrf_hash=NULL WHERE id=? AND approved=0 AND expires>?", (current["id"], agent_id, json.dumps(sorted(approved)), digest(code), now+120, rid, now))
                    if changed.rowcount == 1:
                        c.execute("INSERT INTO agent_identities(id,user_id,client_id,name,created) VALUES(?,?,?,?,?)", (agent_id, current["id"], row["client_id"], client.get("client_name") or "科研助理", now))
            if changed.rowcount != 1:
                return HTMLResponse("授权请求已被处理，请回到 Agent 重试。", status_code=409)
            params = {"error":"access_denied"} if decision == "deny" else {"code":code}
            if row["state"] is not None:
                params["state"] = row["state"]
            callback = str(row["redirect_uri"]) + ("&" if "?" in row["redirect_uri"] else "?") + urlencode(params)
            result = "授权已完成" if decision == "approve" else "你已拒绝授权"
            target = urlsplit(row["redirect_uri"])
            auto = target.scheme == "http" and target.hostname in ("localhost", "127.0.0.1", "::1") and target.username is None
            refresh = f'<meta http-equiv="refresh" content="1;url={html.escape(callback, quote=True)}">' if auto else ""
            detail = "正在返回 Codex。若没有自动跳转，请点下方按钮。" if auto else "请返回客户端完成本次操作。"
            content = f'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{result} · 开题手记</title>{refresh}<main style="font:16px system-ui;max-width:620px;margin:8vh auto;padding:28px;border:1px solid #ddd;border-radius:16px"><h1 role="status">{result}</h1><p>客户端：<b>{agent_name}</b></p><p>{detail}</p><p><a href="{html.escape(callback, quote=True)}" rel="noreferrer" style="display:inline-block;padding:10px 16px;border-radius:8px;background:#155eef;color:white;text-decoration:none">返回 Codex</a></p></main>'''
            response = HTMLResponse(content, headers={"Cache-Control":"no-store", "Pragma":"no-cache",
                "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
                "X-Content-Type-Options":"nosniff", "X-Frame-Options":"DENY", "Referrer-Policy":"no-referrer"})
            response.delete_cookie(csrf_cookie_name(rid), path="/oauth/consent")
            return response

        scopes = json.loads(row["scopes"])
        labels = {"research:read":"查看我的研究任务和进度", "research:write":"协助记录和修改研究草稿"}
        scope_inputs = "".join(f'<label><input type="checkbox" name="scope_{html.escape(scope)}" checked> {html.escape(labels.get(scope,scope))}</label><br>' for scope in scopes)
        login = "" if user else '''<form id="site-login"><label>教学网站账号<input name="username" autocomplete="username" required></label><label>密码<input name="password" type="password" autocomplete="current-password" required></label><button>登录后继续授权</button></form><p>密码只提交到此官方教学网站，不会交给 Agent。</p>'''
        display = html.escape(user["name"]) if user else "未登录"
        csrf = ""
        cookie_header = None
        if user:
            csrf = secrets.token_urlsafe(32)
            with closing(provider.db()) as c, c:
                changed = c.execute("UPDATE agent_authorizations SET consent_csrf_hash=? WHERE id=? AND approved=0 AND expires>?", (csrf_binding(rid, raw, csrf), rid, time.time()))
                if changed.rowcount != 1:
                    return HTMLResponse("授权请求已过期或已处理。", status_code=410)
            cookie = f"{csrf_cookie_name(rid)}={csrf}; HttpOnly; SameSite=Strict; Path=/oauth/consent; Max-Age=600"
            if provider.origin.startswith("https://"):
                cookie += "; Secure"
            cookie_header = cookie
        consent_form = (f'<form method="post"><input type="hidden" name="csrf" value="{html.escape(csrf)}">{scope_inputs}<p><button name="decision" value="approve">授权</button> <button name="decision" value="deny">拒绝</button></p></form>' if user else "")
        content = f'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>授权 Agent · 开题手记</title><main style="font:16px system-ui;max-width:620px;margin:8vh auto;padding:28px;border:1px solid #ddd;border-radius:16px"><h1>连接科研助理</h1>{login}<p id="message"></p><p>客户端：<b>{agent_name}</b></p><p>当前账号：{display}（仅学生账号可授权）</p>{consent_form}</main><script>const f=document.querySelector('#site-login');if(f)f.onsubmit=async e=>{{e.preventDefault();const d=Object.fromEntries(new FormData(f));const r=await fetch('/api/login',{{method:'POST',credentials:'same-origin',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(d)}});if(r.ok)location.reload();else document.querySelector('#message').textContent='账号或密码不正确。'}}</script>'''
        headers = {"Cache-Control":"no-store", "Content-Security-Policy":"default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'", "X-Content-Type-Options":"nosniff", "X-Frame-Options":"DENY", "Referrer-Policy":"no-referrer"}
        if cookie_header:
            headers["Set-Cookie"] = cookie_header
        return HTMLResponse(content, headers=headers)
    return consent

def create_mcp_app(db_path, origin):
    provider = Provider(db_path, origin)
    if __package__:
        from . import coach_mcp
    else:
        import coach_mcp
    from mcp import types

    remote_excluded={"proposal_recheck","proposal_search_project_files","proposal_read_project_file","proposal_guide","proposal_read_project","proposal_submit","proposal_revise","proposal_reflect","proposal_reply","proposal_upload","proposal_open_material","proposal_pending","proposal_read_pending","proposal_discard_pending","proposal_retry"}

    async def list_tools(ctx, params):
        rows = []
        for row in coach_mcp.TOOLS:
            if row["name"] in remote_excluded:
                continue
            schema = json.loads(json.dumps(row["inputSchema"]))
            schema["properties"].pop("stage_session", None)
            if "project_id" in schema["properties"]:
                schema["properties"]["research_session_id"] = {"type": "string", "description": "由 proposal_open_research_session 返回的会话编号"}
                schema["required"] = [key for key in schema.get("required", []) if key != "stage_session"] + ["research_session_id"]
            rows.append(types.Tool.model_validate({"name": row["name"], "description": row["description"], "inputSchema": schema, "annotations": row.get("annotations")}))
        rows.extend([
            types.Tool(name="proposal_discover_research_context", description="查看学生项目中的研究分支及各分支当前阶段，供学生选择后开启有明确作用域的 Research Session。", inputSchema={"type":"object","properties":{"project_id":{"type":"string"}},"required":["project_id"],"additionalProperties":False}),
            types.Tool(name="proposal_open_research_session", description="为当前 Agent 创建绑定到学生项目、研究分支和当前阶段的研究会话。", inputSchema={"type":"object","properties":{"project_id":{"type":"string"},"branch_id":{"type":"string"},"stage_instance_id":{"type":"string"}},"required":["project_id","branch_id","stage_instance_id"],"additionalProperties":False}),
            types.Tool(name="proposal_agent_status", description="验证当前真实 Agent Identity、学生账号及授权范围。", inputSchema={"type":"object","properties":{},"additionalProperties":False}),
        ])
        return types.ListToolsResult(tools=rows)

    async def call_tool(ctx, params):
        from mcp.server.auth.middleware.auth_context import get_access_token
        token = get_access_token()
        if not isinstance(token, AgentAccessToken):
            raise ValueError("Agent identity is unavailable.")
        name, arguments = params.name, params.arguments or {}
        if name == "proposal_agent_status":
            with closing(provider.db()) as c, c:
                c.execute("UPDATE agent_identities SET verified_at=? WHERE id=? AND user_id=? AND revoked IS NULL",(time.time(),token.agent_id,token.subject))
                row = c.execute("SELECT a.id,a.name,a.user_id,u.name AS student,u.role,a.last_used,a.revoked FROM agent_identities a JOIN users u ON u.id=a.user_id WHERE a.id=?", (token.agent_id,)).fetchone()
            result = dict(row) if row else {}
            result["scopes"] = token.scopes
            result["identity_verified"] = bool(row and row["user_id"] == token.subject and row["role"] == "student" and not row["revoked"])
            return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))])
        if name == "proposal_open_research_session":
            remote = RemoteClient(origin, token.token)
            result = remote.request("/api/agent/research-sessions", {k:v for k,v in arguments.items()})
            return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))])
        if name == "proposal_discover_research_context":
            remote = RemoteClient(origin, token.token)
            project=arguments.get('project_id','')
            result=remote.request('/api/v2/projects/'+quote(project,safe='')+'/context')
            return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))])
        if name in remote_excluded or name not in coach_mcp.SCHEMAS:
            raise ValueError("Unknown teaching tool.")
        try:
            args = dict(arguments)
            research_session_id = args.pop("research_session_id", "")
            if "project_id" in args:
                args["stage_session"] = "remote"
            result = coach_mcp.run_tool(name, args, client=RemoteClient(origin, token.token, research_session_id))
            return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))])
        except coach_mcp.ToolError as exc:
            return types.CallToolResult(content=[types.TextContent(type="text", text=str(exc))], isError=True)
        except Exception:
            return types.CallToolResult(content=[types.TextContent(type="text", text="操作未确认，请重新读取项目状态。")], isError=True)

    server = Server("proposal-research-tutor", on_list_tools=list_tools, on_call_tool=call_tool)
    origin_url = origin.rstrip("/")
    client_options = ClientRegistrationOptions(enabled=True, valid_scopes=sorted(RESEARCH_SCOPES), default_scopes=sorted(RESEARCH_SCOPES))
    revocation_options = RevocationOptions(enabled=True)
    auth_settings = AuthSettings(issuer_url=origin_url, resource_server_url=origin_url+"/mcp", validate_token_resource=True,
        required_scopes=["research:read"], client_registration_options=client_options, revocation_options=revocation_options)
    app = server.streamable_http_app(streamable_http_path="/mcp", host="127.0.0.1", auth=auth_settings,
        token_verifier=ProviderTokenVerifier(provider), auth_server_provider=provider,
        custom_starlette_routes=[Route("/oauth/consent", make_consent_handler(provider), methods=["GET", "POST"])])
    # The SDK advertises only required_scopes. Writing drafts is optional, so
    # expose it for native first login without requiring it for read-only clients.
    from mcp.server.auth.routes import create_protected_resource_routes
    resource_routes = create_protected_resource_routes(
        auth_settings.resource_server_url, [auth_settings.issuer_url], sorted(RESEARCH_SCOPES))
    for route in resource_routes:
        app.routes[:] = [r for r in app.routes if getattr(r, "path", None) != route.path]
        app.routes.append(route)
    revoke_route = next((route for route in app.routes if getattr(route, "path", None) == "/revoke"), None)
    if revoke_route:
        async def public_client_revoke(request):
            form = await request.form()
            client_id, raw_token = form.get("client_id"), form.get("token")
            client = await provider.get_client(client_id) if client_id else None
            if not client or client.token_endpoint_auth_method != "none" or not raw_token:
                return JSONResponse({"error":"invalid_request"}, status_code=400, headers={"Cache-Control":"no-store"})
            credential = await provider.load_access_token(raw_token)
            if credential is None:
                credential = await provider.load_refresh_token(client, raw_token)
            if credential and credential.client_id == client.client_id:
                await provider.revoke_token(credential)
            from starlette.responses import Response
            return Response(status_code=200, headers={"Cache-Control":"no-store", "Pragma":"no-cache"})
        app.routes.remove(revoke_route)
        revoke_asgi = CORSMiddleware(request_response(public_client_revoke), allow_origins=["*"], allow_methods=["POST", "OPTIONS"], allow_headers=["*"])
        app.routes.append(Route("/revoke", revoke_asgi, methods=["POST", "OPTIONS"]))
    # MCP SDK 2.3.0's public metadata omits the public-client "none" method even
    # though its DCR and token handlers support it. Keep the SDK handlers, and
    # correct only this discovery field so native PKCE clients can select DCR.
    metadata_route = next((route for route in app.routes if getattr(route, "path", None) == "/.well-known/oauth-authorization-server"), None)
    if metadata_route:
        from mcp.server.auth.routes import build_metadata
        metadata = build_metadata(auth_settings.issuer_url, auth_settings.service_documentation_url, client_options, revocation_options)
        metadata.token_endpoint_auth_methods_supported = ["none"]
        metadata.revocation_endpoint_auth_methods_supported = ["none"]
        async def public_metadata(request):
            return JSONResponse(metadata.model_dump(mode="json", exclude_none=True), headers={"Cache-Control": "no-store", "Access-Control-Allow-Origin": "*"})
        app.routes.remove(metadata_route)
        app.routes.insert(0, Route("/.well-known/oauth-authorization-server", public_metadata, methods=["GET", "OPTIONS"]))
    return app


class RemoteClient:
    """Small adapter that reuses coach_mcp tool semantics over the first-party API."""
    def __init__(self, origin, access_token, research_session_id=""):
        if __package__:
            from .coach_mcp import Client
        else:
            from coach_mcp import Client
        self._client = Client(origin, access_token)
        self.research_session_id = research_session_id
        self.remote_agent = True
    def request(self, path, body=None, binary=False):
        return self._client.request(path, body, binary=binary, research_session_id=self.research_session_id)
    def write(self, path, body):
        # No shared desktop retry journal on the server. Retry with the original request_id.
        if __package__:
            from . import context_archive
        else:
            import context_archive
        result = self.request(path, body)
        receipt = context_archive.receipt(result)
        if isinstance(receipt, dict) and 'next_read' in receipt:
            receipt['next_read'] = '请使用 proposal_get_context 核对当前研究阶段。'
        return receipt
    def session_scope(self, project):
        return self.request("/api/agent/research-sessions/" + quote(self.research_session_id,safe=""))
    def __getattr__(self, name):
        return getattr(self._client, name)
