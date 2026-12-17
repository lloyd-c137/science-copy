"""Local research coaching service. Run with python proposal_app/server.py."""
import argparse
import base64
import binascii
import hashlib
import hmac
import http.client
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import socket
import time
import uuid
from threading import Thread
from contextlib import closing
from datetime import date, datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
if __package__:
    from .coach_launcher import CoachLauncher
    from .review_launcher import ReviewLauncher
    from .project_archive import ProjectArchive
    from .workspace_store import WorkspaceStore
    from . import project_files, plugin_site, context_archive, runtime_config
    from . import skill_distribution
    from . import v2_platform
    from . import quality_records, research_service, workflow, research_export
else:
    from coach_launcher import CoachLauncher
    from review_launcher import ReviewLauncher
    from project_archive import ProjectArchive
    from workspace_store import WorkspaceStore
    import project_files, plugin_site, context_archive, runtime_config
    import skill_distribution
    import v2_platform
    import quality_records, research_service, workflow, research_export

ROOT = Path(__file__).resolve().parent
MAX_FILE = 12 * 1024 * 1024

TASKS = workflow.TASKS
NEXT = workflow.NEXT
VALUE_OPTIONS = {
    "path":"项目路径","tier":"本人确认的目标档位","subject":"拟报学科",
    "competitiveness":"目前的竞争力及判断依据","award_evidence":"什么证据会改变这个判断",
    "retained":"即使没有获奖，我仍想保留什么",
}
AWARD_FIELDS = {"subject","competitiveness","award_evidence","retained"}

class Problem(Exception):
    def __init__(self, status, message, missing=None):
        super().__init__(message)
        self.status, self.missing = status, missing

def uid(prefix):
    return prefix + uuid.uuid4().hex[:14]

def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")

def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",",":"), sort_keys=True)

def clean(value):
    return value.strip() if isinstance(value, str) else ""

def required(body, keys):
    missing = [k for k in keys if not clean(body.get(k))]
    if missing:
        raise Problem(422, "请补全必填内容。", missing)

def step_number(value):
    if type(value) is not int or value < 1:
        raise Problem(422, "任务编号超出范围。")
    return value

def valid_date(value):
    try:
        date.fromisoformat(value)
    except (TypeError, ValueError):
        raise Problem(422, "请填写有效的日期。")

def connect(path):
    conn = sqlite3.connect(path, timeout=12)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def make_card(project, activity, student, name):
    return dict(id=project, activity_id=activity, student_id=student, student_name=name,
        title="正在探索的方向", workflow_version="tanyue-v1", tutor_mode="observation", current_step=1, status="active", version=1, next_action=NEXT[0],
        steps=[dict(number=i+1,title=t,goal=g,output=o,
            fields=[dict(key=k,label=l) for k,l in fields],data={},status="active" if i==0 else "pending")
            for i,(t,g,o,fields) in enumerate(TASKS)], review=None, files=[],comments=[],history=[])

def insert_card(conn, activity, student, demo=False):
    pid = uid("P")
    card = make_card(pid, activity, student["id"], student["name"])
    conn.execute("INSERT INTO projects VALUES(?,?,?,?)",(pid,activity,student["id"],dump(card)))

def init_db(path, demo=True):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    # Refuse incompatible legacy databases before WAL mode or schema creation
    # can alter the file. In particular, do not partially migrate old cards.
    with closing(connect(path)) as probe:
        exists=probe.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='projects'").fetchone()
        if exists:
            columns={row['name'] for row in probe.execute('PRAGMA table_info(projects)')}
            if not {'id','activity','student','card'}.issubset(columns):
                raise ValueError('检测到旧六阶段数据库结构；请先按迁移指南备份并转换，数据库未修改。')
    with closing(connect(path)) as c, c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
          CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,username TEXT UNIQUE,name TEXT,role TEXT,salt BLOB,pw BLOB);
          CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user TEXT REFERENCES users(id),expires REAL);
          CREATE TABLE IF NOT EXISTS activities(id TEXT PRIMARY KEY,teacher TEXT REFERENCES users(id),title TEXT,requirements TEXT,deadline TEXT,version INTEGER);
          CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,activity TEXT REFERENCES activities(id),student TEXT REFERENCES users(id),card TEXT,UNIQUE(activity,student));
          CREATE TABLE IF NOT EXISTS review_drafts(project TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,draft TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS scoped_sessions(token TEXT PRIMARY KEY REFERENCES sessions(token) ON DELETE CASCADE,project TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS coach_sessions(token TEXT PRIMARY KEY REFERENCES sessions(token) ON DELETE CASCADE,project TEXT NOT NULL,step INTEGER NOT NULL,cycle INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS revisions(project TEXT,version INTEGER,card TEXT,PRIMARY KEY(project,version));
          CREATE TABLE IF NOT EXISTS requests(project TEXT,actor TEXT,key TEXT,digest TEXT,result TEXT,PRIMARY KEY(project,actor,key));
          CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,project TEXT REFERENCES projects(id),name TEXT,content BLOB);
          CREATE TABLE IF NOT EXISTS activity_versions(activity TEXT,version INTEGER,record TEXT,PRIMARY KEY(activity,version));
          CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
          CREATE TABLE IF NOT EXISTS project_resets(id TEXT PRIMARY KEY,owner TEXT,created TEXT,snapshot TEXT);
        """)
        research_service.init_schema(c)
        c.execute("CREATE TABLE IF NOT EXISTS activity_config(activity TEXT PRIMARY KEY REFERENCES activities(id), budget TEXT NOT NULL)")
        coach_columns={r['name'] for r in c.execute('PRAGMA table_info(coach_sessions)')}
        if 'branch_id' not in coach_columns: c.execute('ALTER TABLE coach_sessions ADD COLUMN branch_id TEXT')
        if 'stage_instance_id' not in coach_columns: c.execute('ALTER TABLE coach_sessions ADD COLUMN stage_instance_id TEXT')
        c.execute("BEGIN IMMEDIATE")
        if demo and not c.execute("SELECT 1 FROM users").fetchone():
            c.execute("INSERT OR REPLACE INTO settings VALUES('demo','1')")
            for key,login,name,role in [("U1","teacher","周老师","teacher"),("U2","student","林知遥","student"),("U3","student2","陈以安","student")]:
                salt = secrets.token_bytes(16)
                pw = hashlib.pbkdf2_hmac("sha256", b"yanjiu123", salt, 240000)
                c.execute("INSERT INTO users VALUES(?,?,?,?,?,?)",(key,login,name,role,salt,pw))
            c.execute("INSERT INTO activities VALUES(?,?,?,?,?,?)",("A001","U1","高二科研开题","从自己的兴趣或老师给的方向出发，选择一个值得投入一年的问题。用文献和小试说明你的选择、价值与限制。","2026-12-04",1))
            for s in c.execute("SELECT * FROM users WHERE role='student'").fetchall():
                insert_card(c,"A001",s,True)
        v2_platform.migrate(c)
        c.executescript("""
          CREATE TABLE IF NOT EXISTS agent_clients(id TEXT PRIMARY KEY,metadata TEXT NOT NULL,created REAL NOT NULL);
          CREATE TABLE IF NOT EXISTS agent_identities(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),client_id TEXT NOT NULL,name TEXT NOT NULL,created REAL NOT NULL,last_used REAL,revoked REAL);
          CREATE TABLE IF NOT EXISTS agent_authorizations(id TEXT PRIMARY KEY,client_id TEXT NOT NULL,user_id TEXT,agent_id TEXT,redirect_uri TEXT NOT NULL,redirect_explicit INTEGER NOT NULL,code_challenge TEXT NOT NULL,state TEXT,scopes TEXT NOT NULL,resource TEXT,created REAL NOT NULL,expires REAL NOT NULL,code_hash TEXT UNIQUE,code_expires REAL,approved INTEGER NOT NULL DEFAULT 0,consent_csrf_hash TEXT);
          CREATE TABLE IF NOT EXISTS agent_tokens(token_hash TEXT PRIMARY KEY,family TEXT NOT NULL,kind TEXT NOT NULL,client_id TEXT NOT NULL,user_id TEXT NOT NULL REFERENCES users(id),agent_id TEXT NOT NULL REFERENCES agent_identities(id),scopes TEXT NOT NULL,resource TEXT NOT NULL,expires REAL NOT NULL,revoked REAL);
          CREATE INDEX IF NOT EXISTS agent_tokens_family ON agent_tokens(family);
          CREATE TABLE IF NOT EXISTS research_sessions(id TEXT PRIMARY KEY,agent_id TEXT NOT NULL REFERENCES agent_identities(id),user_id TEXT NOT NULL REFERENCES users(id),project_id TEXT NOT NULL REFERENCES projects(id),branch_id TEXT NOT NULL,stage_instance_id TEXT NOT NULL,created REAL NOT NULL,last_used REAL,ended REAL);
          CREATE TABLE IF NOT EXISTS agent_sync_grants(id TEXT PRIMARY KEY,agent_id TEXT NOT NULL REFERENCES agent_identities(id),user_id TEXT NOT NULL REFERENCES users(id),project_id TEXT NOT NULL REFERENCES projects(id),branch_id TEXT NOT NULL,stage_instance_id TEXT NOT NULL,thread_id TEXT NOT NULL,granted REAL NOT NULL,revoked REAL,research_session_id TEXT,boundary_message_id TEXT,boundary_ordinal INTEGER,UNIQUE(agent_id,thread_id));
          CREATE TABLE IF NOT EXISTS agent_sync_credentials(id TEXT PRIMARY KEY,agent_id TEXT NOT NULL REFERENCES agent_identities(id),user_id TEXT NOT NULL REFERENCES users(id),token_hash TEXT NOT NULL UNIQUE,created REAL NOT NULL,revoked REAL);
          CREATE TABLE IF NOT EXISTS agent_sync_requests(id TEXT PRIMARY KEY,agent_id TEXT NOT NULL REFERENCES agent_identities(id),user_id TEXT NOT NULL REFERENCES users(id),thread_id TEXT NOT NULL,created REAL NOT NULL,status TEXT NOT NULL DEFAULT 'PENDING',project_id TEXT,branch_id TEXT,stage_instance_id TEXT,boundary_message_id TEXT,boundary_ordinal INTEGER,UNIQUE(agent_id,thread_id));
          CREATE TABLE IF NOT EXISTS agent_sync_messages(grant_id TEXT NOT NULL REFERENCES agent_sync_grants(id),message_id TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('user','assistant')),text TEXT NOT NULL,source_time TEXT NOT NULL,ordinal INTEGER NOT NULL,source TEXT NOT NULL DEFAULT 'codex',project_id TEXT,branch_id TEXT,stage_instance_id TEXT,research_session_id TEXT,PRIMARY KEY(grant_id,message_id));
        """)
        user_columns={r['name'] for r in c.execute('PRAGMA table_info(users)')}
        if 'avatar' not in user_columns: c.execute('ALTER TABLE users ADD COLUMN avatar TEXT')
        if 'verified_at' not in {r['name'] for r in c.execute('PRAGMA table_info(agent_identities)')}:
            c.execute('ALTER TABLE agent_identities ADD COLUMN verified_at REAL')
        grant_columns={r['name'] for r in c.execute('PRAGMA table_info(agent_sync_grants)')}
        if 'last_sync' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN last_sync REAL')
        if 'synced_count' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN synced_count INTEGER NOT NULL DEFAULT 0')
        if 'research_session_id' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN research_session_id TEXT')
        if 'boundary_message_id' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN boundary_message_id TEXT')
        if 'boundary_ordinal' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN boundary_ordinal INTEGER')
        if 'closed_at' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN closed_at REAL')
        if 'candidate_message_id' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN candidate_message_id TEXT')
        if 'candidate_ordinal' not in grant_columns: c.execute('ALTER TABLE agent_sync_grants ADD COLUMN candidate_ordinal INTEGER')
        request_columns={r['name'] for r in c.execute('PRAGMA table_info(agent_sync_requests)')}
        if 'boundary_message_id' not in request_columns: c.execute('ALTER TABLE agent_sync_requests ADD COLUMN boundary_message_id TEXT')
        if 'boundary_ordinal' not in request_columns: c.execute('ALTER TABLE agent_sync_requests ADD COLUMN boundary_ordinal INTEGER')
        auth_columns={r['name'] for r in c.execute('PRAGMA table_info(agent_authorizations)')}
        if 'consent_csrf_hash' not in auth_columns: c.execute('ALTER TABLE agent_authorizations ADD COLUMN consent_csrf_hash TEXT')
        message_columns={r['name'] for r in c.execute('PRAGMA table_info(agent_sync_messages)')}
        if 'source' not in message_columns: c.execute("ALTER TABLE agent_sync_messages ADD COLUMN source TEXT NOT NULL DEFAULT 'codex'")
        for name in ('project_id','branch_id','stage_instance_id','research_session_id'):
            if name not in message_columns: c.execute(f'ALTER TABLE agent_sync_messages ADD COLUMN {name} TEXT')
        c.execute('''UPDATE agent_sync_messages SET
            project_id=COALESCE(project_id,(SELECT project_id FROM agent_sync_grants WHERE id=grant_id)),
            branch_id=COALESCE(branch_id,(SELECT branch_id FROM agent_sync_grants WHERE id=grant_id)),
            stage_instance_id=COALESCE(stage_instance_id,(SELECT stage_instance_id FROM agent_sync_grants WHERE id=grant_id)),
            research_session_id=COALESCE(research_session_id,(SELECT research_session_id FROM agent_sync_grants WHERE id=grant_id))''')
        # An active grant's original approval-time boundary was only a snapshot,
        # not its lifetime scope. Keep that boundary only for grants whose
        # research context has already ended; active grants now use a server
        # receipt cursor and acquire a final boundary only on close.
        c.execute('''UPDATE agent_sync_grants SET
            boundary_ordinal=(SELECT MAX(ordinal) FROM agent_sync_messages WHERE grant_id=agent_sync_grants.id),
            boundary_message_id=(SELECT message_id FROM agent_sync_messages WHERE grant_id=agent_sync_grants.id ORDER BY ordinal DESC,message_id LIMIT 1)
            WHERE boundary_ordinal IS NULL AND EXISTS(SELECT 1 FROM agent_sync_messages WHERE grant_id=agent_sync_grants.id)''')
        c.execute('''UPDATE agent_sync_grants SET boundary_ordinal=NULL,boundary_message_id=NULL
            WHERE closed_at IS NULL AND EXISTS(SELECT 1 FROM v2_branches b WHERE b.id=agent_sync_grants.branch_id
            AND b.project=agent_sync_grants.project_id AND b.status='ACTIVE'
            AND b.current_stage=(SELECT stage FROM v2_stage_instances si WHERE si.id=agent_sync_grants.stage_instance_id AND si.branch=b.id))''')
        c.execute('''UPDATE agent_sync_grants SET closed_at=granted
            WHERE closed_at IS NULL
            AND NOT EXISTS(SELECT 1 FROM v2_branches b WHERE b.id=agent_sync_grants.branch_id
            AND b.project=agent_sync_grants.project_id AND b.status='ACTIVE'
            AND b.current_stage=(SELECT stage FROM v2_stage_instances si WHERE si.id=agent_sync_grants.stage_instance_id AND si.branch=b.id))''')

def close_sync_grants(conn, *, branch_id, stage_instance_id=None):
    """Close sync at the last server-acknowledged message when scope ends."""
    where = "branch_id=? AND closed_at IS NULL"
    params = [branch_id]
    if stage_instance_id:
        where += " AND stage_instance_id=?"
        params.append(stage_instance_id)
    now = time.time()
    conn.execute(f'''UPDATE agent_sync_grants SET
        boundary_ordinal=COALESCE((SELECT MAX(ordinal) FROM agent_sync_messages m WHERE m.grant_id=agent_sync_grants.id),-1),
        boundary_message_id=(SELECT message_id FROM agent_sync_messages m WHERE m.grant_id=agent_sync_grants.id ORDER BY ordinal DESC,message_id LIMIT 1),
        closed_at=? WHERE {where}''', [now, *params])

def public_user(row):
    d={k:row[k] for k in ("id","name","role","username")}
    d["avatar"]=row["avatar"] if "avatar" in row.keys() else None
    return d

def activity_budget(c, aid, supplied=None):
    row=c.execute('SELECT budget FROM activity_config WHERE activity=?',(aid,)).fetchone()
    prior=json.loads(row[0]) if row else dict(workflow.BUDGET)
    if supplied is None: return prior
    if not isinstance(supplied,dict) or set(supplied)!=set(workflow.BUDGET):
        raise Problem(422,'请提供完整的课程工时配置。')
    if any(type(v) not in (int,float) or not 0 < v <= 10000 for v in supplied.values()):
        raise Problem(422,'课程工时必须为有效正数。')
    if abs(supplied['student_hours']-supplied['teacher_hours']-supplied['research_hours'])>0.001:
        raise Problem(422,'总工时应等于自主研究加师生指导，指导工时不重复相加。')
    if abs(supplied['weeks']*supplied['weekly_minutes']/60-supplied['student_hours'])>0.001:
        raise Problem(422,'周数、每周分钟数与学生总工时不一致。')
    c.execute('INSERT INTO activity_config VALUES(?,?) ON CONFLICT(activity) DO UPDATE SET budget=excluded.budget',(aid,dump(supplied)))
    return supplied


def project_for(c, user, pid, branch_id=None):
    row = c.execute("SELECT p.card,a.* FROM projects p JOIN activities a ON p.activity=a.id WHERE p.id=? AND ((p.student=? AND EXISTS(SELECT 1 FROM v2_activity_students x WHERE x.activity=p.activity AND x.student=p.student)) OR a.teacher=?)",(pid,user["id"],user["id"])).fetchone()
    if not row:
        raise Problem(404,"找不到这个项目，或当前账号没有访问权限。")
    card=json.loads(row["card"])
    card["activity"]={k:row[k] for k in ("id","title","requirements","deadline","version")}
    budget_row=c.execute('SELECT budget FROM activity_config WHERE activity=?',(card['activity_id'],)).fetchone()
    card["budget"] = json.loads(budget_row[0]) if budget_row else dict(workflow.BUDGET)
    card["stage_contract"] = {"active_step": card["current_step"], "save_drafts_ahead": True,
        "completion": "阶段推进须提交 v2 学生反思并由教师审查批准。"}
    card.setdefault('quality', {'records': []})
    card['teaching_skill_version'] = skill_distribution.version()
    if branch_id:
        v2branch=c.execute("SELECT * FROM v2_branches WHERE project=? AND id=?",(pid,branch_id)).fetchone()
        if not v2branch: raise Problem(404,'研究分支不存在或不属于当前项目。')
    else:
        v2branch=c.execute("SELECT * FROM v2_branches WHERE project=? AND status='ACTIVE' ORDER BY created LIMIT 1",(pid,)).fetchone()
    if v2branch:
        card['_research_scope_id']=pid if not v2branch['parent'] else f"{pid}::branch::{v2branch['id']}"
        stage=c.execute('SELECT si.*,s.name,s.description,s.requirements FROM v2_stage_instances si JOIN v2_stages s ON s.id=si.stage WHERE si.branch=? AND si.stage=?',(v2branch['id'],v2branch['current_stage'])).fetchone() if v2branch['current_stage'] else None
        card['_v2_context']={'branch_id':v2branch['id'],'branch_status':v2branch['status'],'stage_instance_id':stage['id'] if stage else None,'stage_id':stage['stage'] if stage else None,'stage_version':stage['definition_version'] if stage else None,'stage_name':stage['name'] if stage else None}
    research_service.enrich(c,card)
    return card

def assert_role(user, role):
    if user["role"] != role:
        raise Problem(403,"当前账号不能执行此操作。")

def validate_papers(papers, file_ids):
    if not isinstance(papers,list) or any(not isinstance(p,dict) for p in papers):
        raise Problem(422,"请按篇记录论文。")
    studies=set()
    used_titles=set()
    used_refs=set()
    for paper in papers:
        ref=clean(paper.get("file_id"))
        if ref and ref not in file_ids:
            raise Problem(422,"论文引用的材料不属于本项目。")
        source=clean(paper.get("source"))
        try:
            address=urlsplit(source)
            shared_link=address.scheme.lower() in ("http","https") and bool(address.hostname)
        except ValueError:
            shared_link=False
        reference=ref or (source.partition("#")[0].casefold() if shared_link else "")
        if not all(clean(paper.get(k)) for k in ("title","study","location","finding","limit")) or not reference:
            continue
        study=clean(paper["study"]).casefold()
        title=clean(paper["title"]).casefold()
        if title not in used_titles and reference not in used_refs:
            studies.add(study)
            used_titles.add(title)
            used_refs.add(reference)
    return len(studies)>=2

def current(card, step):
    workflow.set_navigation_stage(card,step)
    card["status"]="active"
    card["steps"][step-1]["status"]="active"
    card["next_action"]=NEXT[step-1]

def reopen(card, step, through=6):
    for s in card["steps"][step-1:through]:
        s["status"]="pending"
        s["cycle"]=s.get("cycle",1)+1
    card.pop("milestone",None)
    current(card,step)

def save_progress(card,b,user):
    assert_role(user,"student")
    if quality_records.unresolved_calculations(card,b.get('step',6)) and b.get('complete'):
        raise Problem(422,'仍有算式复算不一致的关键判断，请更正依据后再完成。')
    try:
        return workflow.save_progress(card,b,user)
    except research_service.Conflict as error:
        raise Problem(409,str(error)) from error
    except ValueError as error:
        raise Problem(422,str(error)) from error


def revision(card,b,user):
    raise Problem(422,'请对具体研究对象保存修改建议，再由学生在网站决定；不直接改写题目。')


def review(card,b,user):
    assert_role(user,'teacher')
    refs=b.get('object_refs',[])
    if not isinstance(refs,list): raise Problem(422,'请使用对象版本列表定位审阅。')
    for ref in refs:
        if not isinstance(ref,dict) or not any(o['id']==ref.get('id') and o['revision']==ref.get('revision') for o in card.get('research',{}).get('objects',[])):
            raise Problem(409,'审阅对象版本已变化。')
    try:
        result=workflow.review(card,b,user)
    except research_service.Conflict as error: raise Problem(409,str(error)) from error
    except ValueError as error: raise Problem(422,str(error)) from error
    return result


def read_review_draft(c,pid):
    row=c.execute("SELECT draft FROM review_drafts WHERE project=?",(pid,)).fetchone()
    draft=json.loads(row[0]) if row else None
    if draft:
        # Older local drafts get a stable revision without changing state on GET.
        draft.setdefault("revision",str(uuid.uuid5(uuid.NAMESPACE_URL,dump(draft))))
    return draft


def check_draft_revision(c,pid,revision):
    if revision is not None and not isinstance(revision,str):
        raise Problem(422,"草稿版本应为字符串或 null。")
    draft=read_review_draft(c,pid)
    expected=draft["revision"] if draft else ""
    if (revision or "")!=expected:
        raise Problem(409,"审阅草稿已有更新，请重新读取后核对，避免覆盖老师的修改。")


def review_draft(c,user,card,b=None):
    assert_role(user,"teacher")
    draft=read_review_draft(c,card["id"])
    if b is not None:
        if "draft_revision" not in b or (b["draft_revision"] is not None and not isinstance(b["draft_revision"],str)):
            raise Problem(422,"保存草稿需要读取时的草稿版本；首次保存请传 null。")
        check_draft_revision(c,card["id"],b["draft_revision"])
        if (type(b.get("project_version")) is not int or type(b.get("requirement_version")) is not int):
            raise Problem(422,"草稿需要当前项目版本和要求版本。")
        if b["project_version"]!=card["version"] or b["requirement_version"]!=card["activity"]["version"]:
            raise Problem(409,"项目或老师的要求已有更新，请重新读取后核对。")
        if b.get("decision")=="supplement":
            step_number(b.get("step"),5)
        # Reuse the publishing validation on a copy; drafts never mutate the card.
        review(json.loads(dump(card)),b,user)
        if b.get("due"):
            valid_date(b["due"])
        for key in ("evidence","gaps"):
            if key in b and (not isinstance(b[key],str) or len(b[key])>4000):
                raise Problem(422,"依据和缺口应为简短文字。")
        fields=("decision","value","feasibility","annual_acceptance","deliverable","standard","owner","due","evidence","gaps")
        draft={key:clean(b.get(key)) for key in fields}
        draft['deliverable_version']=card.get('submitted_deliverable') or card.get('submitted_deliverable_id')
        draft['object_refs']=b.get('object_refs',[])
        draft.update(step=b.get("step") if b["decision"]=="supplement" else (1 if b["decision"]=="redirect" else None),
                     project_version=card["version"],requirement_version=card["activity"]["version"],updated=now(),revision=str(uuid.uuid4()))
        c.execute("INSERT INTO review_drafts VALUES(?,?) ON CONFLICT(project) DO UPDATE SET draft=excluded.draft",(card["id"],dump(draft)))
    stale=bool(draft and (draft["project_version"]!=card["version"] or draft["requirement_version"]!=card["activity"]["version"] or card["status"]!="review"))
    return dict(draft=draft,stale=stale)


def attachment(c,card,b):
    required(b,["name","content_base64"])
    name=Path(b["name"].replace("\\","/")).name
    if not name or len(name)>240 or any(ord(x)<32 for x in name):
        raise Problem(422,"文件名无效。")
    try:
        content=base64.b64decode(b["content_base64"],validate=True)
    except (binascii.Error,ValueError):
        raise Problem(422,"文件内容无法读取，请重新选择。")
    if not content or len(content)>MAX_FILE:
        raise Problem(413,"单份材料需大于零字节且不超过 12 MiB。")
    fid=uid("F")
    c.execute("INSERT INTO files VALUES(?,?,?,?)",(fid,card["id"],name,content))
    origin=b.get('material_origin', 'unspecified')
    if origin not in ('ai_generated','student_selected','unspecified'): origin='unspecified'
    card["files"].append(dict(id=fid,name=name,size=len(content),url="/api/files/"+fid,created=now(),material_origin=origin,sha256=hashlib.sha256(content).hexdigest()))
    return "添加材料："+name

def write_card(c,user,card,action,b,student_messages=None,coach=False):
    key=clean(b.get("request_id"))
    if (action in ("revise","progress","quality","quality-decision") or action.startswith("research-")) and (not key or type(b.get("version")) is not int):
        raise Problem(422,"提交需要当前项目版本和写入编号。")
    digest=hashlib.sha256((action+dump(b)).encode()).hexdigest()
    if key:
        prior=c.execute("SELECT * FROM requests WHERE project=? AND actor=? AND key=?",(card["id"],user["id"],key)).fetchone()
        if prior:
            if prior["digest"]!=digest:
                raise Problem(409,"这个写入编号已经用于不同的提交。")
            saved=json.loads(prior['result']) if prior['result'].startswith('{') else None
            return dict(saved or card,result_id=(saved or {}).get('result_id',prior['result']))
    if b.get("version",card["version"])!=card["version"] or b.get("requirement_version",card["activity"]["version"])!=card["activity"]["version"]:
        raise Problem(409,"项目或老师的要求已有更新，请重新读取后核对。")
    before=dump({k:v for k,v in card.items() if k not in ("history","_student_messages","student_message_ids","_research_scope_id","_v2_context")})
    if action.startswith('research-'):
        assert_role(user,'student')
        if card['status'] != 'active': raise Problem(409,'当前项目不在讨论阶段。')
        reason=research_service.mutate(c,card,action,b,user,coach=coach,student_messages=student_messages)
    elif action=="progress":
        if b.get('complete') is True:
            raise Problem(409,'阶段批准已迁移到统一审查流程，请在动态工作台提交阶段反思并申请教师审查。')
        if b.get('confirmed') is True:
            b=dict(b,confirmed=False)
        card['_student_messages']=student_messages or {}
        reason=save_progress(card,b,user)
        if b.get('step')==3 and b.get('complete') is True:
            research_service.capture_reading_sources(c,card)
    elif action=="revise":
        reason=revision(card,b,user)
    elif action=="review":
        raise Problem(409,'阶段推进、回退与分支审批已迁移到统一审查中心。')
        if "draft_revision" in b:
            check_draft_revision(c,card["id"],b["draft_revision"])
        reason=review(card,b,user)
        c.execute("DELETE FROM review_drafts WHERE project=?",(card["id"],))
    elif action=="files":
        reason=attachment(c,card,b)
    elif action=="comments":
        required(b,["text"])
        n=step_number(b.get("step",card["current_step"]))
        card["comments"].append(dict(id=uid("C"),step=n,name=user["name"],role=user["role"],text=b["text"].strip(),created=now()))
        comment=card['comments'][-1]
        if b.get('object_id'):
            if not any(o['id']==b['object_id'] and o['revision']==b.get('object_revision') for o in card.get('research',{}).get('objects',[])):
                raise Problem(409,'批注对象已有新版本，请刷新核对。')
            comment.update(object_id=b['object_id'],object_revision=b['object_revision'])
        if b.get('peer_name'):
            comment.update(peer_name=clean(b['peer_name'])[:100],recorded_by=user['name'],feedback_type='peer_recorded')
        reason="老师批注" if user["role"]=="teacher" else "学生回应"
    elif action in ('quality', 'quality-decision'):
        assert_role(user, 'student')
        if card['status'] != 'active':
            raise Problem(409, '当前项目不在讨论阶段，请先回网站查看老师决定。')
        try:
            if action == 'quality' and b.get('kind') == 'proposal' and b.get('record',{}).get('target_object_id'):
                row=research_service.object_proposal(card,b,dict(user,name='AI 导师' if coach else user['name'],actor_type='ai' if coach else 'student'),student_messages=student_messages)
                for previous in card.get('quality',{}).get('records',[]):
                    if previous['id'] in row.get('supersedes_proposals',[]):previous.update(status='superseded',superseded_by=row['id'])
                card.setdefault('quality',{}).setdefault('records',[]).append(row)
            elif action == 'quality-decision' and any(r.get('id')==b.get('record_id') and r.get('target_object_id') for r in card.get('quality',{}).get('records',[])):
                row=research_service.decide(c,card,b,user,student_messages=student_messages)
            else:
                row = quality_records.add(card, b, 'AI 导师' if coach else user['name'], student_messages) if action == 'quality' else quality_records.decide(card, b)
        except (quality_records.StaleProposal,research_service.Conflict) as error:
            raise Problem(409, str(error))
        except ValueError as error:
            raise Problem(422, str(error))
        reason = '保存依据与选择：' + row['kind'] if action == 'quality' else '学生决定：' + row['status']
    else:
        raise Problem(404,"没有这项操作。")
    c.execute("INSERT INTO revisions VALUES(?,?,?)",(card["id"],card["version"],before))
    card["version"]+=1
    result=uid("R")
    card["history"].append(dict(version=card["version"],title=card["title"],reason=reason,created=now(),author=user["name"],result_id=result))
    card["result_id"]=result
    card.pop("_student_messages",None)
    research_service.enrich(c,card)
    c.execute("UPDATE projects SET card=? WHERE id=?",(dump({k:v for k,v in card.items() if k not in ("activity","research","materials","learning_profile","learning_support","reading_items","opening_text","teaching_brief","handoff_notes","_student_messages","student_message_ids","_research_scope_id","_v2_context")}),card["id"]))
    if key:
        c.execute("INSERT INTO requests VALUES(?,?,?,?,?)",(card["id"],user["id"],key,digest,dump(card)))
    return card

class Handler(BaseHTTPRequestHandler):
    server_version="ResearchCoach/1"
    protocol_version="HTTP/1.1"
    def log_request(self, code='-', size='-'):
        # Never persist OAuth parameters, private identifiers or filenames.
        route=self.path.split('?',1)[0].split('/')[1:2]
        group=route[0] if route and route[0] in ('api','oauth','mcp','token','authorize','healthz','readyz') else 'web'
        self.log_message('%s %s %s', self.command, group, code)

    def respond(self, status, data, mime="application/json; charset=utf-8", headers=None):
        if not isinstance(data,bytes):
            data=dump(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","same-origin")
        if getattr(self.server,'agent_origin','').startswith('https://'):
            self.send_header("Strict-Transport-Security","max-age=31536000")
        for key,value in (headers or {}).items():
            self.send_header(key,value)
        self.end_headers()
        self.wfile.write(data)

    def get_user(self,c):
        token=""
        auth=self.headers.get("Authorization","")
        if auth.startswith("Bearer "):
            token=auth[7:]
        else:
            jar=SimpleCookie()
            jar.load(self.headers.get("Cookie",""))
            if jar.get("coach_session"):
                token=jar["coach_session"].value
        self.token_hash=hashlib.sha256(token.encode()).hexdigest()
        self.agent_access=None
        agent=c.execute("SELECT t.*,a.revoked AS agent_revoked FROM agent_tokens t JOIN agent_identities a ON a.id=t.agent_id JOIN v2_user_status x ON x.user=t.user_id AND x.enabled=1 WHERE t.token_hash=? AND t.kind='access' AND t.revoked IS NULL AND t.expires>? AND a.revoked IS NULL",(self.token_hash,time.time())).fetchone()
        if agent and (agent['resource']!=getattr(self.server,'agent_origin','')+'/mcp'
                      or 'research:read' not in json.loads(agent['scopes'])):
            raise Problem(401,'当前授权不适用于此服务。')
        if agent:
            self.agent_access=dict(agent)
            row=c.execute("SELECT u.* FROM users u WHERE u.id=?",(agent['user_id'],)).fetchone()
            if not row or row['role']!='student':
                self.agent_access=None
                row=None
        else:
            row=c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user JOIN v2_user_status x ON x.user=u.id AND x.enabled=1 WHERE s.token=? AND s.expires>?",(self.token_hash,time.time())).fetchone()
        return public_user(row) if row else None

    def agent_session(self,c,*,write=False,required=True):
        if not self.agent_access: return None
        sid=self.headers.get('X-Research-Session','')
        if not sid:
            if required: raise Problem(403,'请先通过 proposal_open_research_session 选择研究项目、分支和阶段。')
            return None
        row=c.execute("SELECT rs.*,b.status AS branch_status,b.current_stage,si.stage AS bound_stage,si.status AS stage_status,s.position AS stage_position FROM research_sessions rs JOIN v2_branches b ON b.id=rs.branch_id AND b.project=rs.project_id JOIN v2_stage_instances si ON si.id=rs.stage_instance_id AND si.branch=rs.branch_id JOIN v2_stages s ON s.id=si.stage WHERE rs.id=? AND rs.agent_id=? AND rs.user_id=? AND rs.ended IS NULL",(sid,self.agent_access['agent_id'],self.agent_access['user_id'])).fetchone()
        if not row: raise Problem(403,'研究会话不存在、已结束，或不属于当前 Agent。')
        try:
            v2_platform.project_scope(c,{'id':row['user_id'],'role':'student'},row['project_id'])
        except PermissionError as exc:
            raise Problem(403,'该项目已不在当前授权范围内。') from exc
        active=(row['branch_status']=='ACTIVE' and row['current_stage']==row['bound_stage'] and row['stage_status']=='IN_PROGRESS')
        if write and not active: raise Problem(409,'研究会话绑定的阶段或分支已失效；请读取新上下文并开启新会话。')
        if write and 'research:write' not in json.loads(self.agent_access['scopes']): raise Problem(403,'当前 Agent 没有研究写入授权。')
        c.execute('UPDATE research_sessions SET last_used=? WHERE id=?',(time.time(),sid))
        return dict(row,active=active)

    def body(self):
        try:
            size=int(self.headers.get("Content-Length","0"))
        except ValueError:
            raise Problem(400,"请求长度无效。")
        if not 0<=size<=MAX_FILE*4//3+1048576:
            raise Problem(413,"材料过大，每份上限 12 MiB。")
        if self.headers.get_content_type()!="application/json" and size:
            raise Problem(415,"请以 JSON 提交。")
        try:
            obj=json.loads(self.rfile.read(size)) if size else {}
        except (ValueError,UnicodeError):
            raise Problem(400,"无法读取提交内容。")
        if not isinstance(obj,dict):
            raise Problem(400,"提交内容应为对象。")
        return obj

    def login(self,c,b):
        row=c.execute("SELECT u.* FROM users u JOIN v2_user_status s ON s.user=u.id AND s.enabled=1 WHERE u.username=?",(clean(b.get("username")),)).fetchone()
        password = b.get("password")
        if not row or not isinstance(password, str) or not hmac.compare_digest(hashlib.pbkdf2_hmac("sha256",password.encode(),row["salt"],240000),row["pw"]):
            raise Problem(401,"账号或密码不正确。")
        token=secrets.token_urlsafe(32)
        c.execute("DELETE FROM sessions WHERE expires<=?",(time.time(),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),row["id"],time.time()+7*86400))
        secure = '; Secure' if (getattr(self.server,'agent_origin',None) or self.server.plugin_origin or '').startswith('https://') else ''
        self.extra_headers={"Set-Cookie":f"coach_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800{secure}"}
        # Browser sessions use the HttpOnly cookie. Retain the CLI login contract.
        if self.headers.get('Origin') or self.headers.get('Sec-Fetch-Site'):
            return dict(user=public_user(row))
        return dict(user=public_user(row),token=token)

    def project_url(self, pid):
        origin = getattr(self.server,'agent_origin',None) or self.server.plugin_origin or f'http://127.0.0.1:{self.server.server_port}'
        return f'{origin}/?project={pid}'

    def api(self,c,path,b,is_post):
        user=self.get_user(c)
        if path in ('/api/agent/conversation-sync/register','/api/agent/conversation-sync/grants','/api/agent/conversation-sync/upload','/api/agent/conversation-sync/finalize'):
            auth=self.headers.get('Authorization','')
            raw=auth[7:] if auth.startswith('Bearer ') else ''
            credential=c.execute("SELECT sc.agent_id,sc.user_id,a.revoked AS agent_revoked,x.enabled,u.role FROM agent_sync_credentials sc JOIN agent_identities a ON a.id=sc.agent_id JOIN v2_user_status x ON x.user=sc.user_id JOIN users u ON u.id=sc.user_id WHERE sc.token_hash=? AND sc.revoked IS NULL",(hashlib.sha256(raw.encode()).hexdigest(),)).fetchone() if raw else None
            if not credential or credential['agent_revoked'] or not credential['enabled'] or credential['role']!='student':
                raise Problem(401,'Codex 同步授权无效或已撤销。')
            aid,owner=credential['agent_id'],credential['user_id']
            if path.endswith('/register') and is_post:
                thread=clean(b.get('thread_id'))
                if not re.fullmatch(r'[A-Za-z0-9_-]{16,128}',thread): raise Problem(422,'Codex 会话 ID 无效。')
                existing=c.execute('''SELECT agent_id FROM agent_sync_requests WHERE thread_id=? UNION SELECT agent_id FROM agent_sync_grants WHERE thread_id=? LIMIT 1''',(thread,thread)).fetchone()
                if existing and existing['agent_id']!=aid:
                    raise Problem(409,'此 Codex Thread 已归属其他 Agent；请开启新的教学 Thread。')
                rid='SR'+hashlib.sha256((aid+'\0'+thread).encode()).hexdigest()[:32]
                c.execute("INSERT OR IGNORE INTO agent_sync_requests(id,agent_id,user_id,thread_id,created,status) VALUES(?,?,?,?,?,'PENDING')",(rid,aid,owner,thread,time.time()))
                request_row=c.execute('SELECT status FROM agent_sync_requests WHERE id=?',(rid,)).fetchone()
                if request_row['status']=='REJECTED': raise Problem(403,'学生已拒绝此教学对话同步。')
                if request_row['status']=='APPROVED':
                    grant=c.execute('SELECT revoked FROM agent_sync_grants WHERE agent_id=? AND thread_id=?',(aid,thread)).fetchone()
                    if grant and grant['revoked'] is not None:
                        c.execute("UPDATE agent_sync_requests SET status='PENDING',created=? WHERE id=? AND status='APPROVED'",(time.time(),rid))
                        request_row={'status':'PENDING'}
                detail=c.execute('SELECT project_id,branch_id,stage_instance_id FROM agent_sync_requests WHERE id=?',(rid,)).fetchone()
                return {'request_id':rid,'status':request_row['status'],**dict(detail)}
            if path.endswith('/grants') and not is_post:
                grants=[dict(r) for r in c.execute("SELECT g.id,g.thread_id,g.project_id,g.branch_id,g.stage_instance_id,g.research_session_id,g.boundary_message_id,g.boundary_ordinal,g.closed_at,g.candidate_message_id,g.candidate_ordinal,g.last_sync,g.synced_count,g.revoked,COALESCE((SELECT MAX(ordinal) FROM agent_sync_messages m WHERE m.grant_id=g.id),-1) AS last_ordinal FROM agent_sync_grants g WHERE g.agent_id=? AND g.revoked IS NULL ORDER BY g.granted DESC",(aid,))]
                return {'grants':grants}
            if path.endswith('/finalize') and is_post:
                thread=clean(b.get('thread_id')); mid=b.get('boundary_message_id'); ordinal=b.get('boundary_ordinal')
                if (not re.fullmatch(r'[A-Za-z0-9_-]{16,128}',thread) or not isinstance(mid,str) or not 1<=len(mid)<=256 or type(ordinal) is not int or ordinal<0):
                    raise Problem(422,'会话结束边界无效。')
                grant=c.execute("SELECT * FROM agent_sync_grants WHERE agent_id=? AND user_id=? AND thread_id=? AND revoked IS NULL",(aid,owner,thread)).fetchone()
                if not grant: raise Problem(403,'此 Codex Thread 没有有效同步授权。')
                if grant['closed_at'] is None:
                    scope=c.execute("SELECT b.status,b.current_stage,si.stage FROM v2_branches b JOIN v2_stage_instances si ON si.id=? AND si.branch=b.id WHERE b.id=? AND b.project=?",(grant['stage_instance_id'],grant['branch_id'],grant['project_id'])).fetchone()
                    if not scope or scope['status']!='ACTIVE' or scope['current_stage']!=scope['stage']:
                        raise Problem(409,'研究阶段已结束；请在网页明确确认需要补传的历史范围。')
                    cursor=c.execute('SELECT message_id,ordinal FROM agent_sync_messages WHERE grant_id=? ORDER BY ordinal DESC LIMIT 1',(grant['id'],)).fetchone()
                    cursor_ordinal=cursor['ordinal'] if cursor else -1
                    if ordinal!=cursor_ordinal or (cursor and mid!=cursor['message_id']) or (not cursor and ordinal!=-1):
                        raise Problem(409,'先同步服务端已收到的消息，再结束教学会话。')
                    c.execute('UPDATE agent_sync_grants SET boundary_message_id=?,boundary_ordinal=?,closed_at=? WHERE id=? AND closed_at IS NULL',(mid if cursor else None,ordinal,time.time(),grant['id']))
                    return {'status':'closed','boundary_ordinal':ordinal}
                current=grant['boundary_ordinal'] if grant['boundary_ordinal'] is not None else -1
                if ordinal<=current:
                    return {'status':'already_covered','boundary_ordinal':current}
                c.execute('UPDATE agent_sync_grants SET candidate_message_id=?,candidate_ordinal=? WHERE id=? AND revoked IS NULL',(mid,ordinal,grant['id']))
                return {'status':'confirmation_required','boundary_ordinal':ordinal}
            if path.endswith('/upload') and is_post:
                thread=clean(b.get('thread_id'));messages=b.get('messages')
                if not isinstance(messages,list) or len(messages)>2000: raise Problem(422,'同步消息列表无效。')
                grant=c.execute("""SELECT g.*,a.revoked AS agent_revoked,x.enabled,u.role,rs.agent_id AS rs_agent,rs.user_id AS rs_user,
                    rs.project_id AS rs_project,rs.branch_id AS rs_branch,rs.stage_instance_id AS rs_stage,
                    p.student AS project_student,vas.student AS assigned_student,b.status AS branch_status,b.current_stage,si.stage AS bound_stage
                    FROM agent_sync_grants g JOIN v2_branches b ON b.id=g.branch_id AND b.project=g.project_id
                    JOIN v2_stage_instances si ON si.id=g.stage_instance_id AND si.branch=g.branch_id
                    JOIN agent_identities a ON a.id=g.agent_id JOIN v2_user_status x ON x.user=g.user_id
                    JOIN users u ON u.id=g.user_id JOIN projects p ON p.id=g.project_id
                    JOIN v2_activity_students vas ON vas.activity=p.activity AND vas.student=p.student
                    JOIN research_sessions rs ON rs.id=g.research_session_id
                    WHERE g.agent_id=? AND g.user_id=? AND g.thread_id=? AND g.revoked IS NULL""",(aid,owner,thread)).fetchone()
                if (not grant or grant['agent_revoked'] or not grant['enabled'] or grant['role']!='student' or
                    grant['project_student']!=owner or grant['assigned_student']!=owner or grant['rs_agent']!=aid or
                    grant['rs_user']!=owner or grant['rs_project']!=grant['project_id'] or
                    grant['rs_branch']!=grant['branch_id'] or grant['rs_stage']!=grant['stage_instance_id']):
                    raise Problem(403,'此 Codex Thread 没有有效、明确范围的学生同步授权。')
                active=(grant['branch_status']=='ACTIVE' and grant['current_stage']==grant['bound_stage'])
                if grant['closed_at'] is None and not active:
                    raise Problem(409,'此研究阶段已结束；请在网页明确确认需要补传的历史范围。')
                before=c.total_changes
                cursor_row=c.execute('SELECT MAX(ordinal) AS ordinal FROM agent_sync_messages WHERE grant_id=?',(grant['id'],)).fetchone()
                cursor=cursor_row['ordinal'] if cursor_row['ordinal'] is not None else -1
                for ordinal,message in enumerate(messages):
                    if not isinstance(message,dict): raise Problem(422,'消息格式无效。')
                    mid,role,text,time_value=(message.get(k) for k in ('id','role','text','time'))
                    ordinal=message.get('ordinal')
                    if not isinstance(mid,str) or not 1<=len(mid)<=256 or role not in ('user','assistant') or not isinstance(text,str) or not text.strip() or len(text)>100000 or not isinstance(time_value,str) or len(time_value)>64 or type(ordinal) is not int or ordinal<0:
                        raise Problem(422,'同步消息只允许真实可见的用户和最终助理文本、消息 ID 与时间。')
                    if grant['closed_at'] is not None and (grant['boundary_ordinal'] is None or ordinal>grant['boundary_ordinal'] or
                        (ordinal==grant['boundary_ordinal'] and mid!=grant['boundary_message_id'])):
                        raise Problem(409,'消息超出已确认的教学会话结束边界。')
                    same_order=c.execute('SELECT message_id FROM agent_sync_messages WHERE grant_id=? AND ordinal=?',(grant['id'],ordinal)).fetchone()
                    same_id=c.execute('SELECT ordinal,role,text,source_time FROM agent_sync_messages WHERE grant_id=? AND message_id=?',(grant['id'],mid)).fetchone()
                    if ((same_order and same_order['message_id']!=mid) or (same_id and (same_id['ordinal']!=ordinal or same_id['role']!=role or same_id['text']!=text or same_id['source_time']!=time_value))):
                        raise Problem(409,'Codex 消息 ID 与原始顺序不一致，此 Thread 的历史归属保持不变。')
                    if not same_id and ordinal!=cursor+1:
                        raise Problem(409,'消息同步游标存在缺口，请从上次服务端回执继续补传。')
                    c.execute("INSERT OR IGNORE INTO agent_sync_messages(grant_id,message_id,role,text,source_time,ordinal,source,project_id,branch_id,stage_instance_id,research_session_id) VALUES(?,?,?,?,?,?,'codex',?,?,?,?)",(grant['id'],mid,role,text,time_value,ordinal,grant['project_id'],grant['branch_id'],grant['stage_instance_id'],grant['research_session_id']))
                    if not same_id: cursor=ordinal
                added=c.total_changes-before
                count=c.execute('SELECT COUNT(*) FROM agent_sync_messages WHERE grant_id=?',(grant['id'],)).fetchone()[0]
                c.execute('UPDATE agent_sync_grants SET last_sync=?,synced_count=? WHERE id=?',(time.time(),count,grant['id']))
                return {'status':'synced','inserted':added,'synced_messages':count,'thread_id':thread}
        if self.server.plugin_origin and is_post and path.startswith('/api/plugin/'):
            return plugin_site.handle(self, c, path.rsplit('/', 1)[-1], b, user)
        if self.server.plugin_origin:
            valid_lease = plugin_site.validate_lease(c, self.token_hash, is_post and not path.endswith('/plugin-context-file'))
            if path == '/api/plugin-lease' and not is_post:
                if not user or not valid_lease or not self.headers.get('Authorization'):
                    raise Problem(403, '请从已连接的 Codex 聊天使用本机资料。')
                return {'active': True}
        coach_scope=c.execute('SELECT project FROM coach_sessions WHERE token=?', (self.token_hash,)).fetchone()
        if coach_scope:
            base='/api/projects/'+coach_scope['project']
            allowed=path == base or path.startswith(base+'/')
            v2_project = re.match(r'^/api/v2/projects/([A-Za-z0-9_-]+)(?:/|$)', path)
            if v2_project and v2_project[1] == coach_scope['project']:
                allowed=True
            v2_branch = re.match(r'^/api/v2/branches/([A-Za-z0-9_-]+)(?:/|$)', path)
            if v2_branch:
                allowed=bool(c.execute('SELECT 1 FROM v2_branches WHERE id=? AND project=?',(v2_branch[1],coach_scope['project'])).fetchone())
            if not is_post and path.startswith('/api/files/'):
                allowed=bool(c.execute('SELECT 1 FROM files WHERE id=? AND project=?', (path.rsplit('/',1)[-1],coach_scope['project'])).fetchone())
            if not allowed:
                raise Problem(403, '导师凭证只能访问绑定的学生项目。')
            if is_post:
                raise Problem(403, '旧 Coach Session 已停用写入权限。请由学生本人在网页操作，Agent 需使用 Remote MCP Research Session。')
        scope=c.execute("SELECT project FROM scoped_sessions WHERE token=?",(self.token_hash,)).fetchone()
        if scope:
            pid=scope["project"]
            base="/api/projects/"+pid
            allowed=(path==base+"/review-draft" or (not is_post and (path in (base,base+"/discussions") or re.fullmatch(re.escape(base)+r"/versions/\d+",path))))
            if not is_post and re.fullmatch(r"/api/files/[A-Za-z0-9_-]+",path):
                allowed=bool(c.execute("SELECT 1 FROM files WHERE id=? AND project=?",(path.rsplit("/",1)[1],pid)).fetchone())
            if not allowed:
                raise Problem(403,"辅助审阅凭证只能读取指定项目和保存审阅草稿。")
        if path=="/api/me" and not is_post:
            demo=c.execute("SELECT 1 FROM settings WHERE key='demo' AND value='1'").fetchone()
            return dict(user=user,demo=bool(demo))
        if path == '/api/plugin-downloads' and not is_post:
            raise Problem(410, '本地插件连接已退役。请使用 /agent.md 配置 Remote MCP。')
        if path=="/api/login" and is_post:
            return self.login(c,b)
        if not user:
            raise Problem(401,"请先登录。")
        if path=="/api/profile" and is_post:
            if self.agent_access:
                raise Problem(403,"请由本人在网页中修改个人设置。")
            name=clean(b.get("name"))
            if not name or len(name)>60:
                raise Problem(422,"请填写 1 至 60 字的显示名称。")
            avatar=clean(b.get("avatar"))[:40] if b.get("avatar") is not None else ""
            c.execute("UPDATE users SET name=?,avatar=? WHERE id=?",(name,avatar or None,user["id"]))
            row=c.execute("SELECT * FROM users WHERE id=?",(user["id"],)).fetchone()
            return dict(user=public_user(row))
        if path=='/api/agents' and not is_post:
            if self.agent_access: raise Problem(403,'请由学生本人登录后管理 Agent 授权。')
            if user['role']!='student': raise Problem(403,'Agent Connections 仅限学生账号。')
            rows=c.execute("""
                WITH valid AS (
                    SELECT * FROM agent_tokens WHERE user_id=? AND resource=? AND revoked IS NULL AND expires>?
                )
                SELECT a.id,a.name,a.created,a.last_used,a.verified_at,a.revoked,
                    (SELECT json_group_array(DISTINCT value) FROM valid t,json_each(t.scopes)
                     WHERE t.agent_id=a.id AND t.kind='access' AND a.revoked IS NULL) AS scopes,
                    EXISTS(SELECT 1 FROM valid t WHERE t.agent_id=a.id AND t.kind='refresh' AND a.revoked IS NULL) AS renewable,
                    EXISTS(SELECT 1 FROM agent_authorizations z WHERE z.agent_id=a.id AND z.approved=1
                           AND z.code_expires>?) AS pending,
                    (SELECT COUNT(*) FROM agent_sync_grants g WHERE g.agent_id=a.id AND g.revoked IS NULL) AS sync_count
                FROM agent_identities a WHERE a.user_id=? ORDER BY a.created DESC
            """,(user['id'],self.server.agent_origin+'/mcp',time.time(),time.time(),user['id'])).fetchall()
            return [dict(r,scopes=json.loads(r['scopes'] or '[]')) for r in rows]
        sync_status_match=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-status',path)
        if sync_status_match and not is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'请由学生本人登录后查看对话同步授权。')
            aid=sync_status_match[1]
            if not c.execute('SELECT 1 FROM agent_identities WHERE id=? AND user_id=?',(aid,user['id'])).fetchone(): raise Problem(404,'找不到此 Agent。')
            pending=[dict(r) for r in c.execute("SELECT id,thread_id,created,project_id,branch_id,stage_instance_id FROM agent_sync_requests WHERE agent_id=? AND status='PENDING' ORDER BY created",(aid,))]
            grants=[dict(r) for r in c.execute("SELECT g.id,g.thread_id,g.project_id,g.branch_id,g.stage_instance_id,g.boundary_message_id,g.boundary_ordinal,g.closed_at,g.candidate_message_id,g.candidate_ordinal,g.granted,g.last_sync,g.synced_count,g.revoked,COALESCE((SELECT MAX(ordinal) FROM agent_sync_messages m WHERE m.grant_id=g.id),-1) AS last_ordinal FROM agent_sync_grants g WHERE g.agent_id=? ORDER BY g.granted DESC",(aid,))]
            enabled=c.execute('SELECT 1 FROM agent_sync_credentials WHERE agent_id=? AND revoked IS NULL',(aid,)).fetchone()
            return {'enabled':bool(enabled),'pending':pending,'grants':grants}
        sync_credential_match=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-credential',path)
        if sync_credential_match and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'请由学生本人登录后启用 Codex 对话同步。')
            aid=sync_credential_match[1]
            if not c.execute('SELECT 1 FROM agent_identities WHERE id=? AND user_id=? AND revoked IS NULL',(aid,user['id'])).fetchone(): raise Problem(404,'找不到可用的 Agent。')
            raw=secrets.token_urlsafe(40)
            c.execute('UPDATE agent_sync_credentials SET revoked=? WHERE agent_id=? AND revoked IS NULL',(time.time(),aid))
            c.execute('INSERT INTO agent_sync_credentials(id,agent_id,user_id,token_hash,created) VALUES(?,?,?,?,?)',('SC'+secrets.token_hex(18),aid,user['id'],hashlib.sha256(raw.encode()).hexdigest(),time.time()))
            return {'enabled':True,'sync_token':raw,'message':'此令牌仅显示一次；只写入 Codex Hook 本地权限受限的配置文件。'}
        sync_credential_revoke=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-credential/revoke',path)
        if sync_credential_revoke and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'请由学生本人登录后撤销对话同步。')
            aid=sync_credential_revoke[1]
            if not c.execute('SELECT 1 FROM agent_identities WHERE id=? AND user_id=?',(aid,user['id'])).fetchone(): raise Problem(404,'找不到此 Agent。')
            c.execute('UPDATE agent_sync_credentials SET revoked=? WHERE agent_id=? AND revoked IS NULL',(time.time(),aid))
            c.execute('UPDATE agent_sync_grants SET revoked=? WHERE agent_id=? AND revoked IS NULL',(time.time(),aid))
            return {'id':aid,'sync_revoked':True}
        sync_approve_match=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-requests/([A-Za-z0-9_-]+)/approve',path)
        if sync_approve_match and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'只有学生本人可以授权对话同步。')
            aid,rid=sync_approve_match.groups()
            request_row=c.execute("SELECT * FROM agent_sync_requests WHERE id=? AND agent_id=? AND user_id=? AND status='PENDING'",(rid,aid,user['id'])).fetchone()
            if not request_row: raise Problem(404,'找不到待授权的 Codex 会话。')
            pid,bid,iid=(clean(b.get(k)) for k in ('project_id','branch_id','stage_instance_id'))
            owned=c.execute("SELECT 1 FROM projects p JOIN v2_activity_students x ON x.activity=p.activity AND x.student=p.student WHERE p.id=? AND p.student=?",(pid,user['id'])).fetchone()
            branch=c.execute("SELECT * FROM v2_branches WHERE id=? AND project=?",(bid,pid)).fetchone()
            instance=c.execute("SELECT * FROM v2_stage_instances WHERE id=? AND branch=?",(iid,bid)).fetchone()
            if not owned or not branch or not instance: raise Problem(404,'所选项目、分支或阶段不存在。')
            prior=c.execute('SELECT * FROM agent_sync_grants WHERE thread_id=?',(request_row['thread_id'],)).fetchone()
            if prior and (prior['agent_id']!=aid or prior['user_id']!=user['id']):
                raise Problem(409,'此 Codex Thread 已归属其他 Agent 或学生；请开启新的教学 Thread。')
            stamp=time.time()
            if prior:
                if prior['revoked'] is None: raise Problem(409,'此 Codex 会话已经处于同步授权状态。')
                if (prior['project_id'],prior['branch_id'],prior['stage_instance_id'])!=(pid,bid,iid):
                    raise Problem(409,'恢复授权只能沿用原项目、分支和阶段；请为新研究上下文开启新的教学 Thread。')
                if (request_row['project_id'],request_row['branch_id'],request_row['stage_instance_id'])!=(pid,bid,iid):
                    raise Problem(409,'恢复授权请求与原研究归属不一致。')
                gid=prior['id'];sid=prior['research_session_id']
                c.execute('UPDATE agent_sync_grants SET revoked=NULL WHERE id=? AND revoked IS NOT NULL',(gid,))
            else:
                conflict=c.execute('SELECT 1 FROM agent_sync_requests WHERE thread_id=? AND agent_id<>? LIMIT 1',(request_row['thread_id'],aid)).fetchone()
                if conflict: raise Problem(409,'此 Codex Thread 已登记给其他 Agent；请开启新的教学 Thread。')
                if branch['status']!='ACTIVE' or branch['current_stage']!=instance['stage'] or instance['status']!='IN_PROGRESS':
                    raise Problem(409,'新教学会话必须绑定当前活动分支的进行中阶段。')
                if request_row['project_id'] and (request_row['project_id'],request_row['branch_id'],request_row['stage_instance_id'])!=(pid,bid,iid):
                    raise Problem(409,'此 Codex Thread 的研究归属已冻结；请为新研究上下文开启新的教学 Thread。')
                sid='RS'+secrets.token_urlsafe(24);gid='SG'+secrets.token_hex(18)
                c.execute("INSERT INTO research_sessions(id,agent_id,user_id,project_id,branch_id,stage_instance_id,created,last_used) VALUES(?,?,?,?,?,?,?,?)",(sid,aid,user['id'],pid,bid,iid,stamp,stamp))
                c.execute("INSERT INTO agent_sync_grants(id,agent_id,user_id,project_id,branch_id,stage_instance_id,thread_id,granted,research_session_id) VALUES(?,?,?,?,?,?,?,?,?)",(gid,aid,user['id'],pid,bid,iid,request_row['thread_id'],stamp,sid))
            c.execute("UPDATE agent_sync_requests SET status='APPROVED',project_id=?,branch_id=?,stage_instance_id=? WHERE id=? AND status='PENDING'",(pid,bid,iid,rid))
            return {'id':gid,'thread_id':request_row['thread_id'],'project_id':pid,'branch_id':bid,'stage_instance_id':iid,'research_session_id':sid,'approved':True}
        sync_boundary_match=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-grants/([A-Za-z0-9_-]+)/confirm-boundary',path)
        if sync_boundary_match and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'只有学生本人可以确认历史对话补传范围。')
            aid,gid=sync_boundary_match.groups()
            grant=c.execute("SELECT * FROM agent_sync_grants WHERE id=? AND agent_id=? AND user_id=? AND revoked IS NULL",(gid,aid,user['id'])).fetchone()
            if not grant or not grant['closed_at'] or grant['candidate_ordinal'] is None:
                raise Problem(409,'没有待确认的历史对话范围。')
            if grant['boundary_ordinal'] is not None and grant['candidate_ordinal']<=grant['boundary_ordinal']:
                raise Problem(409,'待确认范围没有新增消息。')
            c.execute('UPDATE agent_sync_grants SET boundary_message_id=candidate_message_id,boundary_ordinal=candidate_ordinal,candidate_message_id=NULL,candidate_ordinal=NULL WHERE id=? AND revoked IS NULL',(gid,))
            return {'id':gid,'confirmed':True,'boundary_ordinal':grant['candidate_ordinal']}
        sync_boundary_discard_match=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-grants/([A-Za-z0-9_-]+)/discard-boundary',path)
        if sync_boundary_discard_match and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'只有学生本人可以处理历史对话范围。')
            aid,gid=sync_boundary_discard_match.groups()
            changed=c.execute('UPDATE agent_sync_grants SET candidate_message_id=NULL,candidate_ordinal=NULL WHERE id=? AND agent_id=? AND user_id=? AND revoked IS NULL AND closed_at IS NOT NULL AND candidate_ordinal IS NOT NULL',(gid,aid,user['id']))
            if changed.rowcount!=1: raise Problem(409,'没有待处理的历史对话范围。')
            return {'id':gid,'discarded':True}
        sync_reject_match=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-requests/([A-Za-z0-9_-]+)/reject',path)
        if sync_reject_match and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'只有学生本人可以拒绝对话同步。')
            aid,rid=sync_reject_match.groups()
            changed=c.execute("UPDATE agent_sync_requests SET status='REJECTED' WHERE id=? AND agent_id=? AND user_id=? AND status='PENDING'",(rid,aid,user['id']))
            if changed.rowcount!=1: raise Problem(404,'找不到待授权的 Codex 会话。')
            return {'id':rid,'rejected':True}
        sync_grant_revoke=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/sync-grants/([A-Za-z0-9_-]+)/revoke',path)
        if sync_grant_revoke and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'只有学生本人可以撤销教学对话同步。')
            aid,gid=sync_grant_revoke.groups()
            changed=c.execute('UPDATE agent_sync_grants SET revoked=? WHERE id=? AND agent_id=? AND user_id=? AND revoked IS NULL',(time.time(),gid,aid,user['id']))
            if changed.rowcount!=1: raise Problem(404,'找不到有效的对话同步授权。')
            return {'id':gid,'revoked':True}
        revoke_match=re.fullmatch(r'/api/agents/([A-Za-z0-9_-]+)/revoke',path)
        if revoke_match and is_post:
            if self.agent_access or user['role']!='student': raise Problem(403,'请由学生本人登录后撤销 Agent 授权。')
            agent=c.execute('SELECT id FROM agent_identities WHERE id=? AND user_id=?',(revoke_match[1],user['id'])).fetchone()
            if not agent: raise Problem(404,'找不到此 Agent。')
            c.execute('UPDATE agent_identities SET revoked=? WHERE id=?',(time.time(),agent['id']))
            c.execute('UPDATE agent_tokens SET revoked=? WHERE agent_id=? AND revoked IS NULL',(time.time(),agent['id']))
            c.execute('UPDATE agent_sync_grants SET revoked=? WHERE agent_id=? AND revoked IS NULL',(time.time(),agent['id']))
            c.execute('UPDATE agent_sync_credentials SET revoked=? WHERE agent_id=? AND revoked IS NULL',(time.time(),agent['id']))
            return {'id':agent['id'],'revoked':True}
        agent_scope=None
        if self.agent_access:
            if path == '/api/agent/research-sessions' and is_post:
                if 'research:read' not in json.loads(self.agent_access['scopes']):
                    raise Problem(403,'当前 Agent 没有研究读取授权。')
                pid, bid, iid = (clean(b.get(key)) for key in ('project_id','branch_id','stage_instance_id'))
                owned=c.execute("SELECT 1 FROM projects p JOIN v2_activity_students x ON x.activity=p.activity AND x.student=p.student WHERE p.id=? AND p.student=?",(pid,user['id'])).fetchone()
                branch=c.execute("SELECT * FROM v2_branches WHERE id=? AND project=?",(bid,pid)).fetchone()
                instance=c.execute("SELECT * FROM v2_stage_instances WHERE id=? AND branch=?",(iid,bid)).fetchone()
                if not owned or not branch or not instance: raise Problem(404,'找不到此学生项目、分支或阶段。')
                if branch['status']!='ACTIVE' or branch['current_stage']!=instance['stage'] or instance['status']!='IN_PROGRESS':
                    raise Problem(409,'研究会话必须绑定活动分支的当前进行中阶段。')
                sid='RS'+secrets.token_urlsafe(24)
                c.execute("INSERT INTO research_sessions(id,agent_id,user_id,project_id,branch_id,stage_instance_id,created,last_used) VALUES(?,?,?,?,?,?,?,?)",(sid,self.agent_access['agent_id'],user['id'],pid,bid,iid,time.time(),time.time()))
                return {'id':sid,'agent_id':self.agent_access['agent_id'],'student_id':user['id'],'project_id':pid,'branch_id':bid,'stage_instance_id':iid}
            match=re.fullmatch(r'/api/agent/research-sessions/([A-Za-z0-9_-]+)',path)
            if match and not is_post:
                row=c.execute("SELECT rs.*,b.status AS branch_status,b.current_stage,si.stage AS bound_stage,si.status AS stage_status FROM research_sessions rs JOIN v2_branches b ON b.id=rs.branch_id AND b.project=rs.project_id JOIN v2_stage_instances si ON si.id=rs.stage_instance_id AND si.branch=rs.branch_id WHERE rs.id=? AND rs.agent_id=? AND rs.user_id=? AND rs.ended IS NULL",(match[1],self.agent_access['agent_id'],user['id'])).fetchone()
                if not row: raise Problem(404,'研究会话不存在或已结束。')
                v2_platform.project_scope(c,user,row['project_id'])
                active=row['branch_status']=='ACTIVE' and row['current_stage']==row['bound_stage'] and row['stage_status']=='IN_PROGRESS'
                return {'id':row['id'],'agent_id':row['agent_id'],'student_id':row['user_id'],'project_id':row['project_id'],'branch_id':row['branch_id'],'stage_instance_id':row['stage_instance_id'],'active':active}
            context_discovery=bool(not is_post and not self.headers.get('X-Research-Session') and re.fullmatch(r'/api/v2/projects/[A-Za-z0-9_-]+/context',path))
            if context_discovery and 'research:read' not in json.loads(self.agent_access['scopes']):
                raise Problem(403,'当前 Agent 没有研究读取授权。')
            if path not in ('/api/home','/api/me') and not context_discovery:
                agent_scope=self.agent_session(c,write=is_post)
                project_match=re.match(r'^/api/v2/projects/([A-Za-z0-9_-]+)(?:/|$)',path) or re.match(r'^/api/projects/([A-Za-z0-9_-]+)(?:/|$)',path)
                if project_match and project_match[1]!=agent_scope['project_id']:
                    raise Problem(403,'研究会话不能跨项目访问。')
                branch_match=re.match(r'^/api/v2/branches/([A-Za-z0-9_-]+)(?:/|$)',path)
                if not branch_match:
                    branch_match=re.match(r'^/api/v2/projects/[A-Za-z0-9_-]+/branches/([A-Za-z0-9_-]+)(?:/|$)',path)
                if branch_match and branch_match[1]!=agent_scope['branch_id']:
                    raise Problem(403,'研究会话不能跨分支访问。')
                # An OAuth grant never gives the client the student's full Web session.
                if path.startswith('/api/v2/'):
                    permitted = (r'/api/v2/branches/[\w-]+/worksheets' if is_post else
                        r'/api/v2/(?:feedback|projects/[\w-]+/(?:context|branches/[\w-]+/skills(?:/[\w-]+)?)|branches/[\w-]+/(?:templates|worksheets(?:/[\w-]+(?:/history)?)?))')
                else:
                    permitted = (r'/api/projects/[\w-]+/(?:continuity|quality|sources|files|research-(?:objects|search|check|handoff|focus|deliverable))' if is_post else
                        r'/api/projects/[\w-]+(?:/discussions)?')
                if not re.fullmatch(permitted,path):
                    raise Problem(403,'此操作不在科研助理授权范围内。')
                if path.endswith('/files') and is_post:
                    b['material_origin']='ai_generated'
                for key in ('branch_id','stage_instance_id'):
                    bound={'branch_id':agent_scope['branch_id'],'stage_instance_id':agent_scope['stage_instance_id']}[key]
                    if b.get(key) and b[key]!=bound:
                        raise Problem(403,'提交内容与研究会话绑定的分支或阶段不符。')
                    if key=='branch_id': b[key]=bound
        if path.startswith('/api/v2/'):
            try:
                result = v2_platform.handle(c, user, 'POST' if is_post else 'GET', path, b,
                    agent=bool(coach_scope or self.agent_access),
                    agent_id=self.agent_access['agent_id'] if self.agent_access else None,
                    research_session_id=agent_scope['id'] if agent_scope else None)
                if result is not None:
                    review_match=re.fullmatch(r'/api/v2/review-requests/([A-Za-z0-9_-]+)',path)
                    if is_post and review_match and isinstance(result,dict) and result.get('status')=='APPROVED':
                        request_row=c.execute('SELECT kind,branch,source_instance FROM v2_review_requests WHERE id=? AND status=\'APPROVED\'',(review_match[1],)).fetchone()
                        if request_row and request_row['kind'] in ('STAGE_ADVANCE','STAGE_ROLLBACK'):
                            close_sync_grants(c,branch_id=request_row['branch'],stage_instance_id=request_row['source_instance'] if request_row['kind']=='STAGE_ADVANCE' else None)
                    if agent_scope and path.endswith('/context') and isinstance(result,dict) and isinstance(result.get('branches'),list):
                        result['branches']=[item for item in result['branches'] if item.get('id')==agent_scope['branch_id']]
                        result['active_branch']=next((item for item in result['branches'] if item.get('status')=='ACTIVE'),None)
                    return result
            except PermissionError as error:
                raise Problem(403, str(error)) from error
            except RuntimeError as error:
                raise Problem(409, str(error)) from error
            except ValueError as error:
                raise Problem(422, str(error)) from error
        if path == '/api/plugin-connection' and not is_post and self.server.plugin_origin:
            return dict(connected=plugin_site.browser_connected(self,c,user), user=user)
        if not is_post and self.server.plugin_origin:
            launch_status = re.fullmatch(r'/api/plugin-entry-status/([a-f0-9]{32})', path)
            if launch_status:
                return plugin_site.entry_status(self, c, launch_status[1], user)
        if path == '/api/runtime-settings':
            config_path = getattr(self.server, 'runtime_config_path', None)
            if is_post:
                if user['role'] != 'teacher' or self.headers.get('Authorization'):
                    raise Problem(403, '请老师本人登录网站修改系统设置。')
                try:
                    return runtime_config.save_defaults(b, config_path)
                except ValueError as error:
                    raise Problem(409 if '更新' in str(error) else 422, str(error)) from error
            return dict(runtime_config.public_config(config_path), editable=user['role'] == 'teacher')
        if path=="/api/logout" and is_post:
            c.execute("DELETE FROM sessions WHERE token=?",(self.token_hash,))
            self.extra_headers={"Set-Cookie":"coach_session=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"}
            return dict(user=None)
        if path=="/api/home" and not is_post:
            activities=[dict(r) for r in c.execute("SELECT DISTINCT a.* FROM activities a LEFT JOIN projects p ON p.activity=a.id WHERE a.teacher=? OR (p.student=? AND EXISTS(SELECT 1 FROM v2_activity_students x WHERE x.activity=p.activity AND x.student=p.student)) ORDER BY a.rowid DESC",(user["id"],user["id"]))]
            students=[dict(r) for r in c.execute("SELECT id,name FROM users WHERE role='student' ORDER BY id")] if user["role"]=="teacher" else []
            cards=[]
            for r in c.execute("SELECT p.card FROM projects p JOIN activities a ON a.id=p.activity WHERE (p.student=? AND EXISTS(SELECT 1 FROM v2_activity_students x WHERE x.activity=p.activity AND x.student=p.student)) OR a.teacher=? ORDER BY p.rowid DESC",(user["id"],user["id"])):
                item=json.loads(r[0])
                summary={k:item[k] for k in ("id","activity_id","student_id","student_name","title","current_step","status","version","next_action")}
                summary["review"]={k:v for k,v in (item.get("review") or {}).items() if k in ("decision","deliverable","owner","due","step")}
                summary['tutor_mode']=item.get('tutor_mode','observation')
                summary['workflow_version']=item.get('workflow_version')
                summary['needs_review_count']=sum(1 for obj in (json.loads(r[0]) for r in c.execute('SELECT data FROM research_objects WHERE project_id=?',(item['id'],))) if obj.get('status')=='confirmed' and obj.get('needs_review'))
                summary['last_choice']=next((r.get('decision_reason','') for r in reversed(item.get('quality',{}).get('records',[])) if r.get('kind')=='proposal' and r.get('decisions')), '')
                cards.append(summary)
            return dict(user=user,activities=activities,students=students,projects=cards,agent_origin=getattr(self.server,"agent_origin",""))
        if path=="/api/activities" and is_post:
            assert_role(user,"teacher")
            required(b,["title","requirements","deadline"])
            valid_date(b["deadline"])
            ids=b.get("student_ids")
            if not isinstance(ids,list) or not ids or any(not isinstance(i,str) for i in ids):
                raise Problem(422,"请至少选择一名学生。")
            roster={r["id"]:r for r in c.execute("SELECT id,name FROM users WHERE role='student'")}
            if set(ids)-roster.keys():
                raise Problem(422,"名单中的学生不存在。")
            aid=uid("A")
            c.execute("INSERT INTO activities VALUES(?,?,?,?,?,?)",(aid,user["id"],b["title"],b["requirements"],b["deadline"],1))
            activity_budget(c,aid,b.get("budget",dict(workflow.BUDGET)))
            for sid in dict.fromkeys(ids):
                insert_card(c,aid,roster[sid])
            v2_platform.migrate(c)
            return dict(id=aid,title=b["title"],version=1)
        match=re.fullmatch(r"/api/activities/([A-Za-z0-9_-]+)",path)
        if match and is_post:
            assert_role(user,"teacher")
            aid=match[1]
            row=c.execute("SELECT * FROM activities WHERE id=? AND teacher=?",(aid,user["id"])).fetchone()
            if not row:
                raise Problem(404,"活动不存在。")
            if row["version"]!=b.get("version"):
                raise Problem(409,"要求已有新版本，请先刷新。")
            required(b,["title","requirements","deadline"])
            valid_date(b["deadline"])
            old_budget=activity_budget(c,aid)
            budget_changed=b.get('budget',old_budget)!=old_budget
            requirements_changed=b['requirements']!=row['requirements']
            deadline_changed=b['deadline']!=row['deadline']
            title_changed=b['title']!=row['title']
            if not (budget_changed or requirements_changed or deadline_changed or title_changed): return dict(row)
            c.execute("INSERT INTO activity_versions VALUES(?,?,?)",(aid,row["version"],dump(dict(row,budget=old_budget))))
            previous_cards=[project_for(c,user,r['id']) for r in c.execute('SELECT id FROM projects WHERE activity=?',(aid,)).fetchall()]
            activity_budget(c,aid,b.get("budget"))
            affected_steps={1,2,3,4,5,6} if requirements_changed else ({4,5,6} if budget_changed or deadline_changed else {5,6})
            c.execute("UPDATE activities SET title=?,requirements=?,deadline=?,version=version+1 WHERE id=?",(b["title"],b["requirements"],b["deadline"],aid))
            for project in previous_cards:
                c.execute('INSERT INTO revisions VALUES(?,?,?)',(project['id'],project['version'],dump(project)))
                for st in project['steps']:
                    if st['number'] in affected_steps:
                        st['cycle']=st.get('cycle',1)+1
                        if st['status'] in ('complete','review'): st['status']='pending'
                    elif st.get('requirement_version')==row['version']:
                        st['requirement_version']=row['version']+1
                project['status']='active'
                for st in project['steps']:
                    if st['status']=='active': st['status']='pending'
                workflow.set_navigation_stage(project,next((st['number'] for st in project['steps'] if st['status']!='complete'),6))
                project['steps'][project['current_step']-1]['status']='active'
                project['next_action']='活动要求已更新，请核对受影响阶段；原成果已保留。'
                project.pop('milestone',None)
                project['version']+=1
                project['history'].append(dict(version=project['version'],title=project['title'],reason='老师更新活动要求，重开相关核对',created=now(),author=user['name']))
                c.execute('UPDATE projects SET card=? WHERE id=?',(dump({k:v for k,v in project.items() if k not in ('activity','research')}),project['id']))
            return dict(c.execute("SELECT * FROM activities WHERE id=?",(aid,)).fetchone())
        match=re.fullmatch(r"/api/projects/([A-Za-z0-9_-]+)(?:/(context|continuity|progress|files|comments|revise|quality|quality-decision|review|review-draft|review-coach|discussions|reflections|sources|search-project-files|read-project-file|workspace|open-folder|pick-folder|reset|plugin-entry|plugin-context-file|research-export|research-objects|research-focus|research-search|research-check|research-deliverable|research-recheck|research-review|research-handoff|versions/\d+))?",path)
        if match:
            pid,action=match.groups()
            pilot = self.server.plugin_origin is not None
            coach_binding=c.execute('SELECT branch_id FROM coach_sessions WHERE token=?',(self.token_hash,)).fetchone()
            selected_branch=(agent_scope['branch_id'] if agent_scope else (b.get('branch_id') if isinstance(b.get('branch_id'),str) and b.get('branch_id') else (coach_binding['branch_id'] if coach_binding and coach_binding['branch_id'] else None)))
            card=self.server.project_archive.enrich(project_for(c,user,pid,selected_branch))
            research_service.enrich(c,card)
            if selected_branch and is_post and (card.get('_v2_context') or {}).get('branch_status')=='ARCHIVED':
                raise Problem(409,'已存档分支为只读历史。')
            if pilot and action in ('coach', 'review-coach', 'workspace', 'pick-folder', 'open-folder', 'search-project-files', 'read-project-file'):
                raise Problem(409, '请在学生电脑上的 Codex 插件中操作。')
            if action == 'plugin-entry' and pilot and is_post:
                if plugin_site.downloads(self.server) and not plugin_site.browser_connected(self,c,user):
                    raise Problem(409, '请先连接这台电脑。')
                return plugin_site.entry(self, c, card, user, b)
            if action == 'plugin-context-file' and pilot and is_post:
                relative = b.get('path')
                if not isinstance(relative, str) or not relative.startswith(context_archive.PREFIX + '/'):
                    raise Problem(422, '请选择接续索引中的资料。')
                return project_files.read(self.server.project_archive.context_root(card), relative, b.get('offset', 0), b.get('limit', 12000))
            if action in ('plugin-entry', 'plugin-context-file'):
                raise Problem(404, '插件接入未启用。')
            coach_session = c.execute('SELECT * FROM coach_sessions WHERE token=?', (self.token_hash,)).fetchone()
            if coach_session and coach_session['project'] != pid:
                raise Problem(403, '导师会话只能访问绑定项目。')
            if coach_session and is_post and not coach_session['branch_id'] and action not in ('search-project-files','read-project-file'):
                raise Problem(409,'旧会话缺少可靠的分支绑定，请从当前工作台开启新会话；原对话保留为历史。')
            if coach_session and coach_session['branch_id'] and is_post and action not in ('search-project-files','read-project-file'):
                binding=c.execute('SELECT status,current_stage FROM v2_branches WHERE id=? AND project=?',(coach_session['branch_id'],pid)).fetchone()
                stage=c.execute('SELECT stage,status FROM v2_stage_instances WHERE id=? AND branch=?',(coach_session['stage_instance_id'],coach_session['branch_id'])).fetchone() if coach_session['stage_instance_id'] else None
                if not binding or binding['status']!='ACTIVE' or not stage or binding['current_stage']!=stage['stage'] or stage['status']!='IN_PROGRESS':
                    raise Problem(409,'本会话绑定的研究阶段已变化或结束，不能再提交内容。请回工作台开启新会话。')
            if is_post and (action in ('quality-decision','research-recheck','research-review') or (action == 'progress' and (b.get('complete') or b.get('confirmed')))) and (coach_session or self.headers.get('Authorization')):
                raise Problem(403, '请学生在网站决定，导师工具不能代为接受或拒绝。')
            if is_post and coach_session and action not in ('search-project-files', 'read-project-file'):
                if pilot and action in ('sources', 'reflections', 'files'):
                    if b.get('version', b.get('project_version')) != card['version']:
                        raise Problem(409, '项目已有更新，请先读取最新状态再保存。')
                n = coach_session['step']
                if card['status'] != 'active' or card['current_step'] != n or card['steps'][n-1].get('cycle', 1) != coach_session['cycle']:
                    prior=c.execute('SELECT digest FROM requests WHERE project=? AND actor=? AND key=?',(pid,user['id'],clean(b.get('request_id')))).fetchone()
                    if prior and prior['digest']==hashlib.sha256((action+dump(b)).encode()).hexdigest():
                        result=write_card(c,user,card,action,b,coach=True)
                        result['return_url']=self.project_url(pid)
                        complete=bool(b.get('complete') and result.get('milestone',{}).get('version')==result['version'])
                        result['receipt']=dict(saved=True,step=b.get('step'),stage_complete=complete,complete=complete,status=result['status'],current_step=result['current_step'],next_action=result['next_action'],return_url=result['return_url'])
                        return result
                    raise Problem(409, '本会话阶段已结束，请回网站接续。')
                try:
                    quality_records.guard_agent_changes(card, action, b)
                except ValueError as error:
                    raise Problem(409, str(error))
                if action in ('reset', 'coach', 'workspace', 'pick-folder', 'open-folder'):
                    raise Problem(403, '请学生在网站执行此操作。')
            student_messages = None
            if (action in ('quality','quality-decision','progress') or (action or '').startswith('research-')) and is_post:
                archive = self.server.project_archive.read(card, force=True)
                student_messages = {m['id']: m['text'] for conversation in archive['conversations'] for m in conversation['messages'] if m['role'] == 'user'}
            if not self.server.demo and action in ('search-project-files','read-project-file'):
                raise Problem(403,'教学服务器不提供本地文件访问。')
            if action in ('search-project-files','read-project-file'):
                if not is_post: raise Problem(405,'请提供检索或读取参数。')
                root=self.server.workspaces.visible(card['student_id'],pid)
                if root is None: raise Problem(409,'请先设置当前项目文件夹。')
                try:
                    if action=='search-project-files':
                        return project_files.search(root,b.get('query',''),b.get('offset',0),b.get('limit',30))
                    return project_files.read(root,b.get('path',''),b.get('offset',0),b.get('limit',12000))
                except (OSError,ValueError,TypeError):
                    raise Problem(422,'无法读取该项目资料，请使用搜索结果中的有效路径及分页参数。')
            if action in ('workspace','open-folder','pick-folder','review-coach') and not self.server.demo:
                raise Problem(403,'教学服务器不提供本地桌面操作。')
            if action in ('workspace','open-folder','pick-folder'):
                assert_role(user,'student')
                if self.client_address[0] not in ('127.0.0.1','::1') or self.server.server_address[0] not in ('127.0.0.1','::1'):
                    raise Problem(409,'请在安装了 Codex 的本机工作台设置项目文件夹。')
                try:
                    if action=='pick-folder':
                        if not is_post: raise Problem(405,'请点击选择文件夹。')
                        c.commit()
                        return {'path':self.server.workspaces.pick(user['id'])}
                    if action=='open-folder':
                        if not is_post: raise Problem(405,'请点击打开项目文件夹。')
                        c.commit()
                        self.server.workspaces.open(card)
                        return {'opened':True}
                    if is_post:
                        self.server.workspaces.select(card,b.get('parent'))
                        self.server.project_archive.mirror_files(c,card)
                        self.server.project_archive.export(card)
                    return self.server.workspaces.describe(card)
                except ValueError as error:
                    raise Problem(422,str(error))
                except OSError:
                    raise Problem(422,'无法写入这个文件夹，请选择有写入权限且可用的本机位置。')
            self.server.project_archive.mirror_files(c,card)
            if action == 'research-export' and not is_post:
                self.mime='application/zip'
                self.extra_headers={'Content-Disposition':'attachment; filename="research-records.zip"'}
                self.server.project_archive.export(card)
                return research_export.bundle(card,self.server.workspaces.visible(card['student_id'],pid) if self.server.workspaces else None,
                    c.execute('SELECT name,content FROM files WHERE project=?',(pid,)).fetchall())
            if action == "reset" and is_post:
                assert_role(user,"student")
                if b.get("confirmed") is not True:
                    raise Problem(422,"请确认清除本项目档案并重新开始。")
                if b.get("version") != card["version"]:
                    raise Problem(409,"项目有新记录，请刷新后再确认清除。")
                # Keep a recovery snapshot outside active projects. A new ID isolates
                # old Codex bindings, archive workers, browser drafts and late writes.
                snapshot={"card":card,"revisions":[dict(r) for r in c.execute("SELECT * FROM revisions WHERE project=?",(pid,))],
                    "files":[dict(id=r["id"],name=r["name"],content_base64=base64.b64encode(r["content"]).decode()) for r in c.execute("SELECT * FROM files WHERE project=?",(pid,))]}
                c.execute("INSERT INTO project_resets VALUES(?,?,?,?)",(pid,user["id"],now(),dump(snapshot)))
                v2_platform.reset_project(c,pid)
                for table in ("files","revisions","requests"):
                    c.execute(f"DELETE FROM {table} WHERE project=?",(pid,))
                for table in ('research_objects','object_revisions','research_links','research_events','research_reference_snapshots','deliverable_versions'):
                    c.execute(f"DELETE FROM {table} WHERE project_id=? OR project_id LIKE ?",(pid,pid+'::branch::%'))
                c.execute("DELETE FROM projects WHERE id=?",(pid,))
                fresh=make_card(uid("P"),card["activity_id"],user["id"],user["name"])
                c.execute("INSERT INTO projects VALUES(?,?,?,?)",(fresh["id"],fresh["activity_id"],user["id"],dump(fresh)))
                v2_platform.migrate(c)
                return project_for(c,user,fresh["id"])
            if action in ('sources','reflections') and is_post:
                assert_role(user,'student')
                if self.server.workspaces and not self.server.workspaces.get(card['student_id'],pid):
                    raise Problem(409,'请先在网站选择项目存储位置，再保存讨论材料。')
            if action == "sources" and is_post:
                assert_role(user,"student")
                try:
                    result=self.server.project_archive.source(card,b)
                    self.server.project_archive.export(card)
                    return result
                except ValueError as error:
                    raise Problem(422,str(error))
            if action == 'context' and not is_post:
                known_hash = parse_qs(urlsplit(self.path).query).get('known_hash', [''])[0]
                return self.server.project_archive.context(card, known_hash=known_hash)
            if action == 'continuity' and is_post:
                assert_role(user, 'student')
                try:
                    return self.server.project_archive.save_continuity(card, b)
                except ValueError as error:
                    raise Problem(422, str(error))
            if action == "discussions" and not is_post:
                archive=self.server.project_archive.read(card)
                if agent_scope:
                    archive['conversations']=[row for row in archive.get('conversations',[]) if row.get('branch_id')==agent_scope['branch_id'] and row.get('stage_instance_id')==agent_scope['stage_instance_id']]
                synced=c.execute("SELECT g.id,g.thread_id,m.branch_id,m.stage_instance_id,m.research_session_id,g.granted,m.message_id,m.role,m.text,m.source_time,m.ordinal,m.source FROM agent_sync_grants g JOIN agent_sync_messages m ON m.grant_id=g.id WHERE m.project_id=? ORDER BY g.thread_id,m.ordinal,m.source_time,m.message_id",(pid,)).fetchall()
                grouped={}
                for row in synced:
                    if agent_scope and (row['branch_id']!=agent_scope['branch_id'] or row['stage_instance_id']!=agent_scope['stage_instance_id']): continue
                    key=(row['thread_id'],row['branch_id'],row['stage_instance_id'],row['research_session_id'])
                    item=grouped.setdefault(key,{'thread_id':row['thread_id'],'branch_id':row['branch_id'],'stage_instance_id':row['stage_instance_id'],'research_session_id':row['research_session_id'],'title':'Codex 教学对话','messages':[]})
                    item['messages'].append({'id':row['message_id'],'role':row['role'],'text':row['text'],'time':row['source_time'],'source':row['source'],'ordinal':row['ordinal']})
                conversations=archive.setdefault('conversations',[])
                for synced_thread in grouped.values():
                    existing=next((row for row in conversations if row.get('thread_id')==synced_thread['thread_id'] and
                        row.get('branch_id')==synced_thread['branch_id'] and row.get('stage_instance_id')==synced_thread['stage_instance_id']),None)
                    if existing is None:
                        conversations.append(synced_thread)
                        continue
                    seen={message.get('id') for message in existing.get('messages',[])}
                    existing.setdefault('messages',[]).extend(message for message in synced_thread['messages'] if message['id'] not in seen)
                return archive
            if action == "reflections" and is_post:
                assert_role(user,"student")
                try:
                    result=self.server.project_archive.reflect(card,b)
                    self.server.project_archive.export(card)
                    return result
                except ValueError as error:
                    raise Problem(422,str(error))
            if action == "review-draft":
                result=review_draft(c,user,card,b if is_post else None)
                if is_post:
                    result.update(saved=True,return_url=self.project_url(pid))
                return result
            if action == "review-coach":
                assert_role(user,"teacher")
                if self.client_address[0] not in ("127.0.0.1","::1") or self.server.server_address[0] not in ("127.0.0.1","::1"):
                    raise Problem(409,"请在安装了 Codex 的本机工作台开始辅助审阅。")
                if not is_post:
                    return self.server.review_launcher.read(user["id"],pid,card)
                if card["status"]!="review":
                    raise Problem(409,"请等待学生提交当前版本的开题卡。")
                token=secrets.token_urlsafe(32)
                token_hash=hashlib.sha256(token.encode()).hexdigest()
                c.execute("INSERT INTO sessions VALUES(?,?,?)",(token_hash,user["id"],time.time()+7*86400))
                c.execute("INSERT INTO scoped_sessions VALUES(?,?)",(token_hash,pid))
                c.commit()
                try:
                    return self.server.review_launcher.start(user,self.server.project_archive.enrich(card),f"http://127.0.0.1:{self.server.server_port}",token,background=b.get("background") is True,only_if_active=b.get("only_if_active") is True)
                except (ValueError,OSError) as error:
                    c.execute("DELETE FROM sessions WHERE token=?",(token_hash,))
                    c.commit()
                    raise Problem(503,str(error))
            if not is_post and action is None:
                card = self.server.project_archive.enrich(card)
                if pilot:
                    downloads = plugin_site.downloads(self.server)
                    card['plugin_pilot'] = {'download': next(iter(downloads.values()), None), 'downloads': downloads,
                                            'connected': plugin_site.browser_connected(self,c,user)}
                return card
            if not is_post and action and action.startswith("versions/"):
                version=int(action.split("/")[-1])
                if version==card["version"]:
                    return card
                snapshot=c.execute("SELECT card FROM revisions WHERE project=? AND version=?",(pid,version)).fetchone()
                if snapshot:
                    return json.loads(snapshot[0])
                raise Problem(404,"找不到这个项目版本。")
            if is_post and action:
                result=write_card(c,user,card,action,b,student_messages,bool(coach_session or self.agent_access))
                result["return_url"]=self.project_url(pid)
                result["receipt"]={"saved":True,"step":b.get("step"),"stage_complete":bool(b.get("complete") and result.get("milestone",{}).get("version")==result["version"]),
                    "complete":bool(b.get("complete") and result.get("milestone",{}).get("version")==result["version"]),
                    "status":result["status"],"current_step":result["current_step"],"next_action":result["next_action"],"return_url":result["return_url"]}
                current=project_for(c,user,pid)
                self.server.project_archive.mirror_files(c,current)
                self.server.project_archive.export(current)
                return result
        match=re.fullmatch(r"/api/files/([A-Za-z0-9_-]+)",path)
        if match and not is_post:
            row=c.execute("SELECT project,name FROM files WHERE id=?",(match[1],)).fetchone()
            if not row:
                raise Problem(404,"材料不存在。")
            project_for(c,user,row["project"])
            self.extra_headers={"Content-Disposition":"attachment; filename*=UTF-8''"+quote(row["name"],safe="")}
            self.mime="application/octet-stream"
            return c.execute("SELECT content FROM files WHERE id=?",(match[1],)).fetchone()[0]
        raise Problem(404,"找不到请求的内容。")

    def dispatch(self,is_post):
        try:
            path=urlsplit(self.path).path
            self.mime="application/json; charset=utf-8"
            self.extra_headers={}
            if not is_post and path=='/healthz':
                return self.respond(200,{'status':'live'})
            if not is_post and path=='/readyz':
                sidecar=getattr(self.server,'agent_asgi_server',None)
                ready=bool(sidecar and sidecar.started and self.server.agent_asgi_thread.is_alive())
                try:
                    with closing(sqlite3.connect(Path(self.server.db_path).resolve().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                        ready=ready and db.execute("SELECT value FROM v2_meta WHERE key='schema_version'").fetchone()==('2',)
                except sqlite3.Error:
                    ready=False
                return self.respond(200 if ready else 503,{'status':'ready' if ready else 'unavailable'})
            if not is_post and path == '/first-use.html':
                self.send_response(302); self.send_header('Location','/agent-connections.html'); self.send_header('Cache-Control','no-store'); self.end_headers(); return
            if not is_post and path in ('/connect.html','/plugin-connect.html'):
                self.send_response(302); self.send_header('Location','/agent.md'); self.send_header('Cache-Control','no-store'); self.end_headers(); return
            if getattr(self.server,'agent_upstream',None) and (path=='/mcp' or path.startswith('/.well-known/') or path in ('/authorize','/token','/register','/revoke') or path.startswith('/oauth/')):
                self.proxy_agent()
                return
            if path in ('/agent.md','/skills/research-tutor/SKILL.md') and not is_post:
                public=(ROOT.parent/'docs'/'agent.md') if path=='/agent.md' else (ROOT.parent/'skills'/'research-tutor'/'SKILL.md')
                if not public.is_file(): raise Problem(404,'官方 Agent 接入说明不存在。')
                content=public.read_text('utf-8')
                if path=='/agent.md':
                    script=(ROOT/'static'/'codex-bootstrap.mjs').read_bytes()
                    content=content.replace('{{ORIGIN}}',self.server.agent_origin).replace('{{BOOTSTRAP_SHA256}}',hashlib.sha256(script).hexdigest())
                if path.endswith('/SKILL.md') and getattr(self.server,'agent_origin',None):
                    content=content.replace('source: /skills/research-tutor/SKILL.md',f'source: {self.server.agent_origin}/skills/research-tutor/SKILL.md')
                self.respond(200,content.encode('utf-8'),'text/markdown; charset=utf-8',{'Cache-Control':'public, max-age=300'})
                return
            if path in ('/downloads/codex-sync-hook.py','/downloads/pilot-history.py') and not is_post:
                source=(ROOT/'codex_sync_hook.py') if path.endswith('codex-sync-hook.py') else (ROOT/'pilot_history.py')
                self.respond(200,source.read_bytes(),'text/x-python; charset=utf-8',{'Cache-Control':'public, max-age=300','Content-Disposition':'attachment; filename="'+source.name+'"'})
                return
            if is_post and self.headers.get("Origin"):
                if urlsplit(self.headers["Origin"]).netloc!=self.headers.get("Host"):
                    raise Problem(403,"请从本教学网站操作。")
            if path in (plugin_site.DOWNLOAD, plugin_site.MAC_DOWNLOAD) and not is_post:
                macos = path == plugin_site.MAC_DOWNLOAD
                package = self.server.plugin_macos_package if macos else self.server.plugin_package
                if not package:
                    raise Problem(404, '这个系统的安装包尚未发布。')
                filename = 'research-coach-macos.zip' if macos else 'research-coach-windows.zip'
                self.respond(200, package.read_bytes(), 'application/zip', {
                    'Content-Disposition': f'attachment; filename="{filename}"'})
            elif path in (skill_distribution.DOWNLOAD, '/downloads/research-proposal-review.zip') and not is_post:
                raise Problem(410,'Teaching Skills are read from the live server Registry; the legacy ZIP installer is retired.')
            elif path.startswith("/api/"):
                body=self.body() if is_post else {key:values[-1] for key,values in parse_qs(urlsplit(self.path).query).items()}
                with closing(connect(self.server.db_path)) as c, c:
                    c.execute("BEGIN IMMEDIATE" if is_post else "BEGIN")
                    result=self.api(c,path,body,is_post)
                self.respond(200,result,self.mime,self.extra_headers)
            elif not is_post:
                root=(ROOT/"static").resolve()
                target=(root/(path.lstrip("/") or "index.html")).resolve()
                if root not in target.parents or not target.is_file():
                    raise Problem(404,"页面不存在。")
                mime=mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                self.respond(200,target.read_bytes(),mime+("; charset=utf-8" if mime.startswith("text/") or mime=="application/javascript" else ""))
            else:
                raise Problem(404,"操作不存在。")
        except (Problem, plugin_site.PilotError) as exc:
            payload={"error":str(exc)}
            if getattr(exc, 'code', None):
                payload["code"]=exc.code
            if getattr(exc, 'missing', None):
                payload["missing"]=exc.missing
            self.respond(exc.status,payload)
        except PermissionError as exc:
            self.respond(403,{'error':str(exc)})
        except research_service.Conflict as exc:
            self.respond(409,{'error':str(exc)})
        except RuntimeError as exc:
            self.respond(409,{'error':str(exc)})
        except ValueError as exc:
            self.respond(422,{'error':str(exc)})
        except sqlite3.OperationalError as exc:
            self.log_error("Database unavailable: %s",exc)
            self.respond(503,{"error":"教学服务暂时繁忙，请用同一次提交重试。"})
        except (ConnectionResetError,BrokenPipeError):
            pass

    def do_GET(self):
        self.dispatch(False)
    def do_POST(self):
        self.dispatch(True)
    def do_DELETE(self):
        self.dispatch(False)
    def do_OPTIONS(self):
        self.dispatch(False)

    def proxy_agent(self):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.agent_upstream,timeout=120)
        allowed=('accept','authorization','content-type','content-length','cookie','mcp-protocol-version','mcp-session-id','last-event-id','origin','user-agent')
        headers={k:v for k,v in self.headers.items() if k.lower() in allowed}
        headers['Host']=f'127.0.0.1:{self.server.agent_upstream}'
        body=self.rfile.read(int(self.headers.get('Content-Length','0'))) if self.command in ('POST','PUT','PATCH') else None
        try:
            conn.request(self.command,self.path,body=body,headers=headers)
            upstream=conn.getresponse()
            self.send_response(upstream.status,upstream.reason)
            response_headers=upstream.getheaders()
            content_type=next((v for k,v in response_headers if k.lower()=='content-type'),'application/octet-stream')
            passthrough={'content-type','location','www-authenticate','set-cookie','mcp-session-id','mcp-protocol-version','cache-control','pragma','content-security-policy','x-content-type-options','x-frame-options','referrer-policy','strict-transport-security','access-control-allow-origin','access-control-allow-headers','access-control-allow-methods'}
            forwarded=set()
            for key,value in response_headers:
                if key.lower() in passthrough:
                    self.send_header(key,value);forwarded.add(key.lower())
            if 'text/event-stream' in content_type:
                self.send_header('Connection','close')
                self.end_headers()
                while True:
                    chunk=upstream.read(8192)
                    if not chunk: break
                    self.wfile.write(chunk);self.wfile.flush()
                self.close_connection=True
            else:
                data=upstream.read()
                self.send_header('Content-Length',str(len(data)))
                if 'cache-control' not in forwarded: self.send_header('Cache-Control','no-store')
                if getattr(self.server,'agent_origin','').startswith('https://') and 'strict-transport-security' not in forwarded:
                    self.send_header('Strict-Transport-Security','max-age=31536000')
                self.end_headers()
                if data:self.wfile.write(data)
        except (OSError,http.client.HTTPException,ConnectionResetError,BrokenPipeError):
            self.close_connection=True
        finally:
            conn.close()


class ResearchHTTPServer(ThreadingHTTPServer):
    def server_close(self):
        asgi=getattr(self,'agent_asgi_server',None)
        if asgi:
            asgi.should_exit=True
            worker=getattr(self,'agent_asgi_thread',None)
            if worker:
                worker.join(timeout=5)
        sidecar=getattr(self,'agent_socket',None)
        if sidecar:
            try: sidecar.close()
            except OSError: pass
        super().server_close()

def serve(path,port,host="127.0.0.1",demo=True,*,plugin_origin=None,plugin_package=None,plugin_macos_package=None,agent_origin=None):
    remote = host not in ("127.0.0.1","localhost")
    if plugin_origin or plugin_package or plugin_macos_package:
        raise ValueError('本地插件连接已退役。请使用官方 Remote MCP OAuth 接入。')
    plugin_origin = None
    if remote and demo:
        raise ValueError("校内共享请使用 --no-demo 和独立教学数据库。")
    if remote and not agent_origin:
        raise ValueError('共享服务必须指定 HTTPS --agent-origin。')
    if demo and agent_origin and agent_origin.startswith('https:'):
        raise ValueError('HTTPS 服务请使用 --no-demo 与独立数据库。')
    init_db(path,demo)
    if not demo:
        with closing(connect(path)) as conn:
            if conn.execute("SELECT 1 FROM settings WHERE key='demo' AND value='1'").fetchone() or conn.execute("SELECT 1 FROM users WHERE username IN ('student','student2','teacher') AND id IN ('U1','U2','U3')").fetchone():
                raise ValueError("请使用没有演示账号的独立教学数据库。")
    server=ResearchHTTPServer((host,port),Handler)
    server.db_path=path
    server.demo=demo
    server.plugin_origin = plugin_origin
    server.plugin_package = Path(plugin_package).resolve() if plugin_package else None
    server.plugin_macos_package = Path(plugin_macos_package).resolve() if plugin_macos_package else None
    if agent_origin is None and not remote:
        agent_origin=f'http://127.0.0.1:{server.server_port}'
    if agent_origin:
        parsed=urlsplit(agent_origin)
        if (parsed.scheme not in ('https','http') or not parsed.hostname or parsed.path not in ('','/')
                or not re.fullmatch(r'https?://(?:[a-zA-Z0-9.-]+|\[[0-9a-fA-F:]+\])(?::[0-9]+)?/?',agent_origin)
                or parsed.port == 0):
            server.server_close()
            raise ValueError('--agent-origin 必须是规范 HTTPS origin；本地开发可使用 loopback HTTP。')
        if remote and parsed.scheme!='https':
            server.server_close()
            raise ValueError('远程 Agent OAuth 必须配置 HTTPS 的 --agent-origin。')
        if not remote and parsed.scheme!='https' and parsed.hostname not in ('127.0.0.1','localhost','::1'):
            server.server_close()
            raise ValueError('HTTP Agent origin 仅允许 loopback。')
        try:
            if __package__:
                from .agent_connection import create_mcp_app
            else:
                from agent_connection import create_mcp_app
            import uvicorn
        except ImportError as error:
            server.server_close()
            raise RuntimeError('Remote MCP 需要安装 proposal_app/requirements-agent.txt 中的官方 MCP SDK。') from error
        server.agent_origin=agent_origin.rstrip('/')
        sidecar=socket.socket();sidecar.bind(('127.0.0.1',0));sidecar.listen(128)
        server.agent_upstream=sidecar.getsockname()[1]
        app=create_mcp_app(path,agent_origin.rstrip('/'))
        config=uvicorn.Config(app,host='127.0.0.1',port=server.agent_upstream,log_level='warning',access_log=False)
        asgi_server=uvicorn.Server(config)
        server.agent_asgi_server=asgi_server
        server.agent_socket=sidecar
        server.agent_asgi_thread=Thread(target=lambda:asgi_server.run(sockets=[sidecar]),name='remote-mcp',daemon=True)
        server.agent_asgi_thread.start()
    if plugin_origin:
        with closing(connect(path)) as connection, connection:
            plugin_site.init_schema(connection)

        def uploaded(project):
            with closing(connect(path)) as connection:
                return plugin_site.discussions(connection, project)

        server.workspaces = server.coach_launcher = server.review_launcher = None
        server.project_archive = ProjectArchive(Path(path).resolve().with_suffix('.plugin-data'), uploaded=uploaded, site_origin=plugin_origin)
        return server
    server.workspaces=WorkspaceStore(Path(path).resolve().with_suffix('.workspaces.json'))
    server.coach_launcher=CoachLauncher(Path(path).resolve().with_suffix(".coaching"),workspaces=server.workspaces)
    server.review_launcher=ReviewLauncher(Path(path).resolve().with_suffix(".reviews"))
    server.project_archive=ProjectArchive(server.coach_launcher.folder,workspaces=server.workspaces)
    # Enrol previously issued project bindings without changing student files.
    with closing(connect(path)) as conn, conn:
        for record in conn.execute('SELECT student,card FROM projects').fetchall():
            card=json.loads(record['card'])
            roots=[server.workspaces.internal(record['student'],card['id']), server.coach_launcher.folder/record['student']/card['id']]
            for root in roots:
                for binding in [root/'binding'/'connection.json', *root.glob('stages/*/binding/connection.json')]:
                    if not binding.is_file(): continue
                    try:
                        connection=json.loads(binding.read_text('utf-8'))
                        digest=hashlib.sha256(connection['token'].encode()).hexdigest()
                        session=conn.execute('SELECT user FROM sessions WHERE token=?', (digest,)).fetchone()
                        if not session or session['user'] != record['student']: continue
                        stage,cycle=0,0  # Unknown old bindings stay read-only until website reconnects.
                        if binding.parent.parent.parent.name == 'stages':
                            stage,cycle=map(int,binding.parent.parent.name.split('-'))
                        elif (root/'active-stage.txt').is_file():
                            active=(root/'active-stage.txt').read_text('utf-8').strip()
                            if re.fullmatch(r'[1-9][0-9]*-[1-9][0-9]*',active):
                                stage,cycle=map(int,active.split('-'))
                        if stage >= 0:
                            conn.execute('INSERT OR IGNORE INTO coach_sessions(token,project,step,cycle,branch_id,stage_instance_id) VALUES(?,?,?,?,NULL,NULL)',(digest,card['id'],stage,cycle))
                    except (OSError,ValueError,KeyError,TypeError):
                        continue
    server.archive_worker=None
    server.archive_due=0
    def archive_tick():
        if time.monotonic()<server.archive_due or (server.archive_worker and server.archive_worker.is_alive()):
            return
        server.archive_due=time.monotonic()+20
        def sync_registered():
            try:
                with closing(connect(path)) as conn:
                    rows=conn.execute("SELECT student,card FROM projects").fetchall()
                    for row in rows:
                        raw=json.loads(row["card"])
                        if not server.project_archive.folder(raw).exists():
                            continue
                        card=project_for(conn,{"id":row["student"]},raw["id"])
                        server.project_archive.mirror_files(conn,card)
                        server.project_archive.read(card)
                        server.project_archive.export(card)
            except (OSError,ValueError,sqlite3.Error):
                # Per-project read exposes sync failure; next tick retries without blocking HTTP.
                pass
        server.archive_worker=Thread(target=sync_registered,daemon=True)
        server.archive_worker.start()
    server.service_actions=archive_tick
    return server

if __name__=="__main__":
    parser=argparse.ArgumentParser(description="科研开题工作台 · 本地教学演示")
    parser.add_argument("--db",default=os.getenv("COACH_DB",str(ROOT/"local_data"/"tanyue.sqlite3")))
    parser.add_argument("--port",type=int,default=8767)
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--no-demo",action="store_true",help="不创建演示账号，供独立教学数据库使用")
    parser.add_argument('--agent-origin', default=os.getenv('AGENT_PUBLIC_ORIGIN'), help='OAuth 与 Remote MCP 使用的规范 HTTPS origin；不得依赖 Host 转发头推断')
    args=parser.parse_args()
    with serve(args.db,args.port,args.host,not args.no_demo,agent_origin=args.agent_origin) as server:
        print(f"科研开题工作台  http://{args.host}:{server.server_port}",flush=True)
        server.serve_forever()
