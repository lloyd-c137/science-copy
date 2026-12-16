"""Versioned teaching configuration and branch/review services for v2."""
import base64
import io
import json
import posixpath
import re
import zipfile
from pathlib import Path
import hashlib
import secrets
import subprocess
import tempfile
import time
import uuid
try:
    from . import workflow, research_store
except ImportError:
    import workflow, research_store

DEFAULT_STAGES = [
    ("A", "兴趣探索与问题积累", "从本人兴趣和观察出发，形成值得追查的问题。"),
    ("B", "形成暂定核心难题", "识别触发问题的材料、前提和竞争解释。"),
    ("C", "查读并形成研究问题", "比较独立来源，形成有证据边界的研究问题。"),
    ("D", "研究框架与关键验证", "说明价值、方法、资源和关键验证。"),
    ("E", "试讲与修订提案", "形成当前版本的提案并说明本人理解。"),
    ("F", "教师讨论与开题决定", "提交本阶段成果，由教师审查并决定后续安排。"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS v2_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_stages(id TEXT PRIMARY KEY,activity TEXT NOT NULL REFERENCES activities(id),name TEXT NOT NULL,description TEXT NOT NULL,requirements TEXT NOT NULL,position INTEGER NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,version INTEGER NOT NULL DEFAULT 1,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_stage_versions(stage TEXT NOT NULL REFERENCES v2_stages(id),version INTEGER NOT NULL,definition TEXT NOT NULL,actor TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(stage,version));
CREATE TABLE IF NOT EXISTS v2_branches(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),name TEXT NOT NULL,parent TEXT,origin_stage TEXT,status TEXT NOT NULL CHECK(status IN ('ACTIVE','ARCHIVED','COMPLETED')),current_stage TEXT,revision INTEGER NOT NULL DEFAULT 1,created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS v2_branch_project ON v2_branches(project,status);
CREATE TABLE IF NOT EXISTS v2_stage_instances(id TEXT PRIMARY KEY,branch TEXT NOT NULL REFERENCES v2_branches(id),stage TEXT NOT NULL REFERENCES v2_stages(id),definition_version INTEGER NOT NULL,definition TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('IN_PROGRESS','PENDING_REVIEW','APPROVED')),revision INTEGER NOT NULL DEFAULT 1,legacy_state TEXT,approved_by TEXT,approved_at TEXT,UNIQUE(branch,stage));
CREATE TABLE IF NOT EXISTS v2_review_requests(id TEXT PRIMARY KEY,kind TEXT NOT NULL CHECK(kind IN ('STAGE_ADVANCE','STAGE_ROLLBACK','BRANCH_CREATE')),project TEXT NOT NULL REFERENCES projects(id),branch TEXT NOT NULL REFERENCES v2_branches(id),source_instance TEXT,target_stage TEXT,reason TEXT NOT NULL,reflection TEXT NOT NULL,snapshot TEXT NOT NULL,expected_revision INTEGER NOT NULL,status TEXT NOT NULL CHECK(status IN ('PENDING','APPROVED','REJECTED')),created_by TEXT NOT NULL,created TEXT NOT NULL,decided_by TEXT,decision TEXT,decision_reason TEXT,improvement TEXT,decided TEXT);
CREATE INDEX IF NOT EXISTS v2_review_status ON v2_review_requests(status,created);
CREATE TABLE IF NOT EXISTS v2_worksheets(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),branch TEXT NOT NULL REFERENCES v2_branches(id),stage_instance TEXT NOT NULL REFERENCES v2_stage_instances(id),template TEXT NOT NULL,template_version INTEGER NOT NULL,data TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,created_by TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_worksheet_revisions(worksheet TEXT NOT NULL REFERENCES v2_worksheets(id),revision INTEGER NOT NULL,data TEXT NOT NULL,actor TEXT NOT NULL,source_refs TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(worksheet,revision));
CREATE TABLE IF NOT EXISTS v2_templates(id TEXT PRIMARY KEY,activity TEXT NOT NULL REFERENCES activities(id),name TEXT NOT NULL,description TEXT NOT NULL,schema TEXT NOT NULL,ui_schema TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,enabled INTEGER NOT NULL DEFAULT 1,owner TEXT NOT NULL,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_template_versions(template TEXT NOT NULL REFERENCES v2_templates(id),version INTEGER NOT NULL,definition TEXT NOT NULL,actor TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(template,version));
CREATE TABLE IF NOT EXISTS v2_template_stages(template TEXT NOT NULL REFERENCES v2_templates(id),stage TEXT NOT NULL REFERENCES v2_stages(id),PRIMARY KEY(template,stage));
CREATE TABLE IF NOT EXISTS v2_skills(id TEXT PRIMARY KEY,activity TEXT,name TEXT NOT NULL,description TEXT NOT NULL,content TEXT NOT NULL,references_json TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,enabled INTEGER NOT NULL DEFAULT 1,owner TEXT NOT NULL,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_skill_versions(skill TEXT NOT NULL REFERENCES v2_skills(id),version INTEGER NOT NULL,definition TEXT NOT NULL,actor TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(skill,version));
CREATE TABLE IF NOT EXISTS v2_skill_stages(skill TEXT NOT NULL REFERENCES v2_skills(id),stage TEXT NOT NULL REFERENCES v2_stages(id),PRIMARY KEY(skill,stage));
CREATE TABLE IF NOT EXISTS v2_feedback(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),branch TEXT NOT NULL REFERENCES v2_branches(id),teacher TEXT NOT NULL REFERENCES users(id),target TEXT NOT NULL,content TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_rubrics(id TEXT PRIMARY KEY,activity TEXT NOT NULL REFERENCES activities(id),name TEXT NOT NULL,dimensions TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,owner TEXT NOT NULL,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_rubric_versions(rubric TEXT NOT NULL REFERENCES v2_rubrics(id),version INTEGER NOT NULL,definition TEXT NOT NULL,actor TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(rubric,version));
CREATE TABLE IF NOT EXISTS v2_analyses(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),branch TEXT NOT NULL REFERENCES v2_branches(id),teacher TEXT NOT NULL REFERENCES users(id),rubric TEXT NOT NULL REFERENCES v2_rubrics(id),rubric_version INTEGER NOT NULL,scope TEXT NOT NULL,evidence_refs TEXT NOT NULL,result TEXT NOT NULL,status TEXT NOT NULL,model TEXT,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_idempotency(project TEXT NOT NULL REFERENCES projects(id),actor TEXT NOT NULL REFERENCES users(id),request_id TEXT NOT NULL,digest TEXT NOT NULL,result TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(project,actor,request_id));
CREATE TABLE IF NOT EXISTS v2_user_status(user TEXT PRIMARY KEY REFERENCES users(id),enabled INTEGER NOT NULL DEFAULT 1,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS v2_activity_students(activity TEXT NOT NULL REFERENCES activities(id),student TEXT NOT NULL REFERENCES users(id),created TEXT NOT NULL,PRIMARY KEY(activity,student));
CREATE TABLE IF NOT EXISTS v2_admin_audit(id TEXT PRIMARY KEY,actor TEXT NOT NULL REFERENCES users(id),action TEXT NOT NULL,target TEXT NOT NULL,details TEXT NOT NULL,created TEXT NOT NULL);
"""

def _now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

def _id(prefix):
    return prefix + uuid.uuid4().hex[:18]

def _research_scope(branch):
    return branch['project'] if not branch['parent'] else f"{branch['project']}::branch::{branch['id']}"

def _dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def migrate(conn):
    """Idempotently seed a Main Branch and preserve old student progress as unverified."""
    # executescript implicitly commits the caller's pending roster changes.
    for statement in SCHEMA.split(';'):
        if statement.strip():
            conn.execute(statement)
    worksheet_columns={r['name'] for r in conn.execute('PRAGMA table_info(v2_worksheets)')}
    for name,declaration in {'created_by_type':"TEXT NOT NULL DEFAULT 'human'",'created_by_agent':'TEXT','created_research_session':'TEXT'}.items():
        if name not in worksheet_columns: conn.execute(f'ALTER TABLE v2_worksheets ADD COLUMN {name} {declaration}')
    revision_columns={r['name'] for r in conn.execute('PRAGMA table_info(v2_worksheet_revisions)')}
    for name,declaration in {'actor_type':"TEXT NOT NULL DEFAULT 'human'",'agent_id':'TEXT','research_session':'TEXT'}.items():
        if name not in revision_columns: conn.execute(f'ALTER TABLE v2_worksheet_revisions ADD COLUMN {name} {declaration}')
    now = _now()
    version=conn.execute("SELECT value FROM v2_meta WHERE key='schema_version'").fetchone()
    if version and int(version['value'])>2: raise RuntimeError('数据库版本高于当前程序，拒绝降级启动。')
    conn.execute('INSERT OR IGNORE INTO v2_user_status(user,enabled,updated) SELECT id,1,? FROM users',(now,))
    conn.execute('INSERT OR IGNORE INTO v2_activity_students(activity,student,created) SELECT activity,student,? FROM projects p WHERE NOT EXISTS(SELECT 1 FROM v2_branches b WHERE b.project=p.id)',(now,))
    activities = conn.execute('SELECT id FROM activities').fetchall()
    stage_ids = {}
    for activity in activities:
        aid = activity['id']
        for index, (code, name, description) in enumerate(DEFAULT_STAGES):
            sid = f'{aid}-{code}'
            definition = dict(id=sid, code=code, name=name, description=description,
                              requirements=description, position=index, enabled=True, version=1)
            conn.execute('INSERT OR IGNORE INTO v2_stages VALUES(?,?,?,?,?,?,?,?,?)',
                         (sid, aid, name, description, description, index, 1, 1, now))
            conn.execute('INSERT OR IGNORE INTO v2_stage_versions VALUES(?,?,?,?,?)',
                         (sid, 1, _dump(definition), 'system', now))
            stage_ids[(aid, index + 1)] = sid
    for row in conn.execute('SELECT id,activity,card FROM projects').fetchall():
        pid, aid, card = row['id'], row['activity'], json.loads(row['card'])
        branch = conn.execute('SELECT id FROM v2_branches WHERE project=? ORDER BY created LIMIT 1', (pid,)).fetchone()
        if not branch:
            bid = _id('B')
            if version and version['value']=='2' and card.get('current_step')==1:
                first=conn.execute('SELECT * FROM v2_stages WHERE activity=? AND enabled=1 ORDER BY position,id LIMIT 1',(aid,)).fetchone()
                if not first: raise ValueError('活动至少需要一个启用阶段。')
                sid=first['id']
                conn.execute('INSERT INTO v2_branches VALUES(?,?,?,?,?,?,?,?,?)',(bid,pid,'Main',None,sid,'ACTIVE',sid,1,now))
                definition=conn.execute('SELECT definition FROM v2_stage_versions WHERE stage=? AND version=?',(sid,first['version'])).fetchone()[0]
                conn.execute('INSERT INTO v2_stage_instances VALUES(?,?,?,?,?,?,1,NULL,NULL,NULL)',(_id('SI'),bid,sid,first['version'],definition,'IN_PROGRESS'))
                continue
            step = max(1, min(6, int(card.get('current_step') or 1)))
            conn.execute('INSERT INTO v2_branches VALUES(?,?,?,?,?,?,?,?,?)',
                         (bid, pid, 'Main', None, stage_ids.get((aid, step)), 'ACTIVE', stage_ids.get((aid, step)), 1, now))
            for index, (_, name, description) in enumerate(DEFAULT_STAGES, 1):
                if index > step: continue  # Unentered stages are derived from activity configuration.
                sid = stage_ids[(aid, index)]
                state = (card.get('steps') or [{}] * 6)[index - 1].get('status', 'pending')
                # Legacy student confirmation is retained as provenance, never promoted to teacher approval.
                legacy = 'student_complete' if state in ('complete', 'review') else ('current' if index == step else None)
                status = 'IN_PROGRESS'
                instance = _id('SI')
                definition = dict(id=sid, name=name, description=description, requirements=description,
                                  version=1, position=index - 1)
                conn.execute('INSERT INTO v2_stage_instances VALUES(?,?,?,?,?,?,?,?,?,?)',
                             (instance, bid, sid, 1, _dump(definition), status, 1, legacy, None, None))
    conn.execute("INSERT OR REPLACE INTO v2_meta VALUES('schema_version','2')")
    skill_root=Path(__file__).resolve().parent.parent/'skills'/'teaching-seeds'
    for activity in conn.execute('SELECT id,teacher FROM activities').fetchall():
        for folder in ('research-proposal-coach', 'research-proposal-review'):
            source=skill_root/folder/'SKILL.md'
            if source.is_file():
                content=source.read_text('utf-8')
                refs=[{'name':p.name,'content':p.read_text('utf-8')} for p in sorted((skill_root/folder/'references').glob('*.md'))]
                sid=f"seed-{activity['id']}-{folder}"
                conn.execute('INSERT OR IGNORE INTO v2_skills VALUES(?,?,?,?,?,?,?,?,?,?)',
                             (sid,activity['id'],folder,folder,content,_dump(refs),1,1,activity['teacher'],now))
                conn.execute('INSERT OR IGNORE INTO v2_skill_versions VALUES(?,?,?,?,?)',
                             (sid,1,_dump(dict(name=folder,description=folder,content=content,references=refs)),'system',now))
                if conn.execute('SELECT version FROM v2_skills WHERE id=?',(sid,)).fetchone()[0]>1: continue
                first=1 if folder=='research-proposal-coach' else 6
                last=5 if first==1 else 6
                for n in range(first,last+1):
                    conn.execute('INSERT OR IGNORE INTO v2_skill_stages VALUES(?,?)',(sid,stage_ids[(activity['id'],n)]))
                # Refresh only untouched v1 seeds. Teacher-edited Skills have version > 1
                # and must survive application upgrades.
                seeded=conn.execute('SELECT version FROM v2_skills WHERE id=?',(sid,)).fetchone()
                if seeded and seeded['version']==1:
                    definition=dict(name=folder,description=folder,content=content,references=refs)
                    conn.execute('UPDATE v2_skills SET content=?,references_json=?,updated=? WHERE id=? AND version=1',
                                 (content,_dump(refs),now,sid))
                    conn.execute('INSERT OR IGNORE INTO v2_skill_versions VALUES(?,?,?,?,?)',
                                 (sid,1,_dump(definition),'system',now))
                    conn.execute('UPDATE v2_skill_versions SET definition=? WHERE skill=? AND version=1',
                                 (_dump(definition),sid))
        default_dimensions=[
            {'name':'学生自主性','levels':['待形成','有初步表现','能独立说明']},
            {'name':'认知复杂性','levels':['待形成','有初步表现','能独立说明']},
            {'name':'文献调研与使用','levels':['待形成','有初步表现','能独立说明']},
            {'name':'理论和方法迁移','levels':['待形成','有初步表现','能独立说明']},
        ]
        rubric_id=f"seed-rubric-{activity['id']}"
        conn.execute('INSERT OR IGNORE INTO v2_rubrics VALUES(?,?,?,?,?,?,?)',(rubric_id,activity['id'],'科研学习过程观察',_dump(default_dimensions),1,activity['teacher'],now))
        conn.execute('INSERT OR IGNORE INTO v2_rubric_versions VALUES(?,?,?,?,?)',(rubric_id,1,_dump({'name':'科研学习过程观察','dimensions':default_dimensions}), 'system', now))

def project_scope(conn, user, project):
    row = conn.execute('SELECT p.student,a.teacher,EXISTS(SELECT 1 FROM v2_activity_students x WHERE x.activity=p.activity AND x.student=p.student) assigned FROM projects p JOIN activities a ON a.id=p.activity WHERE p.id=?', (project,)).fetchone()
    if not row: raise ValueError('项目不存在。')
    if user['role'] == 'student' and row['student'] == user['id'] and row['assigned']: return row
    if user['role'] == 'teacher' and row['teacher'] == user['id']: return row
    raise PermissionError('当前账号无权访问该项目。')

def _branch(conn, user, branch_id):
    row = conn.execute('SELECT * FROM v2_branches WHERE id=?', (branch_id,)).fetchone()
    if not row: raise ValueError('研究分支不存在。')
    project_scope(conn, user, row['project'])
    return row

def _current(conn, branch):
    if not branch['current_stage']: return None
    return conn.execute('SELECT * FROM v2_stage_instances WHERE branch=? AND stage=?', (branch['id'], branch['current_stage'])).fetchone()

def _next_stage(conn, activity, branch_id, stage):
    # Reordering must never reactivate an approved instance on this branch.
    return conn.execute("""SELECT s.id,s.version FROM v2_stages s
        WHERE s.activity=? AND s.enabled=1 AND s.position>(SELECT position FROM v2_stages WHERE id=?)
        AND NOT EXISTS (SELECT 1 FROM v2_stage_instances i
                        WHERE i.branch=? AND i.stage=s.id AND i.status='APPROVED')
        ORDER BY s.position,s.id LIMIT 1""",(activity,stage,branch_id)).fetchone()


def context(conn, user, project):
    project_scope(conn, user, project)
    branches = []
    for b in conn.execute('SELECT * FROM v2_branches WHERE project=? ORDER BY created', (project,)):
        instances={r['stage']:r for r in conn.execute('SELECT si.*,s.position FROM v2_stage_instances si JOIN v2_stages s ON s.id=si.stage WHERE si.branch=?',(b['id'],))}
        activity=conn.execute('SELECT activity FROM projects WHERE id=?',(project,)).fetchone()['activity']
        stages=[]
        for definition in conn.execute('SELECT * FROM v2_stages WHERE activity=? ORDER BY position',(activity,)):
            instance=instances.get(definition['id'])
            stage_definition=json.loads(conn.execute('SELECT definition FROM v2_stage_versions WHERE stage=? AND version=?',(definition['id'],definition['version'])).fetchone()['definition'])
            if not instance or (b['status']=='ACTIVE' and instance['status']!='APPROVED'):
                stage_definition.update(enabled=bool(definition['enabled']),position=definition['position'],version=definition['version'])
            else:
                stage_definition=json.loads(instance['definition'])
            stages.append((dict(instance) if instance else {}) | {'stage':definition['id'],'position':definition['position'],'status':instance['status'] if instance else 'NOT_STARTED','definition':stage_definition,'id':instance['id'] if instance else None,'legacy_state':instance['legacy_state'] if instance else None,'revision':instance['revision'] if instance else 0})
        requests=[dict(r) for r in conn.execute('SELECT id,kind,source_instance,decided_by,reason,reflection,status,decision_reason,improvement,created,decided FROM v2_review_requests WHERE branch=? ORDER BY created DESC,rowid DESC',(b['id'],))]
        branches.append(dict(b, stages=stages, requests=requests))
    return {'branches': branches, 'active_branch': next((b for b in branches if b['status']=='ACTIVE'), None)}

def reset_project(conn, project):
    worksheets=[r['id'] for r in conn.execute('SELECT id FROM v2_worksheets WHERE project=?',(project,))]
    for wid in worksheets: conn.execute('DELETE FROM v2_worksheet_revisions WHERE worksheet=?',(wid,))
    conn.execute('DELETE FROM v2_worksheets WHERE project=?',(project,))
    conn.execute('DELETE FROM v2_analyses WHERE project=?',(project,))
    conn.execute('DELETE FROM v2_feedback WHERE project=?',(project,))
    conn.execute('DELETE FROM v2_review_requests WHERE project=?',(project,))
    conn.execute('DELETE FROM v2_idempotency WHERE project=?',(project,))
    branches=[r['id'] for r in conn.execute('SELECT id FROM v2_branches WHERE project=?',(project,))]
    for bid in branches: conn.execute('DELETE FROM v2_stage_instances WHERE branch=?',(bid,))
    conn.execute('DELETE FROM v2_branches WHERE project=?',(project,))

def _invalidate_pending(conn, branch, reason):
    for row in conn.execute("SELECT id,source_instance FROM v2_review_requests WHERE branch=? AND status='PENDING'",(branch,)).fetchall():
        conn.execute("UPDATE v2_review_requests SET status='REJECTED',decided_by='system',decision='REJECTED',decision_reason=?,improvement='请核对当前内容后重新申请。',decided=? WHERE id=?",(reason,_now(),row['id']))
        conn.execute("UPDATE v2_stage_instances SET status='IN_PROGRESS',revision=revision+1 WHERE id=? AND status='PENDING_REVIEW'",(row['source_instance'],))
    conn.execute('UPDATE v2_branches SET revision=revision+1 WHERE id=?',(branch,))

def _invalidate_activity_reviews(conn, activity, reason):
    rows=conn.execute("SELECT r.id,r.branch,r.source_instance FROM v2_review_requests r JOIN projects p ON p.id=r.project WHERE p.activity=? AND r.status='PENDING'",(activity,)).fetchall()
    for row in rows:
        conn.execute("UPDATE v2_review_requests SET status='REJECTED',decided_by='system',decision='REJECTED',decision_reason=?,improvement='请核对最新阶段配置并重新提交。',decided=? WHERE id=? AND status='PENDING'",(reason,_now(),row['id']))
        conn.execute("UPDATE v2_stage_instances SET status='IN_PROGRESS',revision=revision+1 WHERE id=? AND status='PENDING_REVIEW'",(row['source_instance'],))
        conn.execute('UPDATE v2_branches SET revision=revision+1 WHERE id=?',(row['branch'],))

def _teacher_activity(conn, user, activity):
    row = conn.execute('SELECT id FROM activities WHERE id=? AND teacher=?', (activity, user['id'])).fetchone()
    if not row: raise PermissionError('当前教师无权管理此活动。')

def _stage(conn, stage):
    row = conn.execute('SELECT * FROM v2_stages WHERE id=?', (stage,)).fetchone()
    if not row: raise ValueError('阶段不存在。')
    return row

def _template(conn, tid):
    row=conn.execute('SELECT * FROM v2_templates WHERE id=?', (tid,)).fetchone()
    if not row or not row['enabled']: raise ValueError('Worksheet 模板不存在或已停用。')
    return row

def validate_schema(schema, data, partial=True):
    if not isinstance(schema, dict) or not isinstance(schema.get('fields'), list) or len(schema['fields'])>100:
        raise ValueError('模板 Schema 无效。')
    if not isinstance(data, dict): raise ValueError('Worksheet 数据必须为对象。')
    valid={}
    for field in schema['fields']:
        if not isinstance(field, dict) or not all(isinstance(field.get(k),str) and field[k] for k in ('id','label','type')):
            raise ValueError('模板字段必须有稳定 ID、名称和类型。')
        if field['type'] not in ('text','long_text','number','boolean','single_choice','multi_choice','date','url','attachment','table','record_ref'):
            raise ValueError('模板字段类型不受支持。')
        if field['id'] in valid: raise ValueError('模板字段 ID 重复。')
        valid[field['id']]=field
    if set(data)-valid.keys(): raise ValueError('Worksheet 含模板中不存在的字段。')
    for key,value in data.items():
        f=valid[key]; kind=f['type']
        if kind in ('text','long_text','date','url','attachment','record_ref') and not isinstance(value,str): raise ValueError(f"字段「{f['label']}」必须是文本。")
        if kind=='number' and (isinstance(value,bool) or not isinstance(value,(int,float))): raise ValueError(f"字段「{f['label']}」必须是数字。")
        if kind=='boolean' and not isinstance(value,bool): raise ValueError(f"字段「{f['label']}」必须是布尔值。")
        if kind=='single_choice' and value not in f.get('options',[]): raise ValueError(f"字段「{f['label']}」选项无效。")
        if kind=='multi_choice' and (not isinstance(value,list) or any(v not in f.get('options',[]) for v in value)): raise ValueError(f"字段「{f['label']}」选项无效。")
        if kind=='table' and (not isinstance(value,list) or any(not isinstance(v,dict) for v in value)): raise ValueError(f"字段「{f['label']}」必须为结构化表格。")
    if not partial:
        missing=[f['label'] for f in schema['fields'] if f.get('required') and f['id'] not in data]
        if missing: raise ValueError('尚未填写：'+'、'.join(missing))
    return {'valid':True,'missing':[f['id'] for f in schema['fields'] if f.get('required') and f['id'] not in data]}

def _analysis(conn, user, project, body):
    if user['role']!='teacher': raise PermissionError('学习过程分析仅限负责教师按需发起。')
    project_scope(conn,user,project)
    branch=_branch(conn,user,body.get('branch_id',''))
    rubric=conn.execute('SELECT * FROM v2_rubrics WHERE id=? AND activity=(SELECT activity FROM projects WHERE id=?)',(body.get('rubric_id',''),project)).fetchone()
    if not rubric: raise ValueError('量规不属于当前项目活动。')
    stages=body.get('stage_ids')
    if stages is not None and (not isinstance(stages,list) or any(not isinstance(s,str) for s in stages)):
        raise ValueError('阶段范围无效。')
    start=body.get('from_date'); end=body.get('to_date')
    for value in (start,end):
        if value is not None:
            try: time.strptime(value,'%Y-%m-%d')
            except (TypeError,ValueError): raise ValueError('分析时间范围须使用 YYYY-MM-DD。')
    if start and end and start>end: raise ValueError('分析开始日期不能晚于结束日期。')
    instances=conn.execute('SELECT * FROM v2_stage_instances WHERE branch=? ORDER BY rowid',(branch['id'],)).fetchall()
    if stages is not None and any(s not in {r['stage'] for r in instances} for s in stages): raise ValueError('阶段范围含此分支不可见的阶段。')
    selected=[r for r in instances if stages is None or r['stage'] in stages]
    sheets=[]; refs=[]
    for sheet in conn.execute('SELECT * FROM v2_worksheets WHERE branch=? ORDER BY created,id',(branch['id'],)):
        if sheet['stage_instance'] not in {r['id'] for r in selected}: continue
        if start and sheet['created'][:10]<start: continue
        if end and sheet['created'][:10]>end: continue
        refs.append(f"worksheet:{sheet['id']}@{sheet['revision']}")
        sheets.append({'id':sheet['id'],'stage_instance':sheet['stage_instance'],'template_version':sheet['template_version'],'revision':sheet['revision'],'data':json.loads(sheet['data'])})
    feedback=[dict(r) for r in conn.execute('SELECT id,target,content,created FROM v2_feedback WHERE branch=? ORDER BY created',(branch['id'],)) if (not start or r['created'][:10]>=start) and (not end or r['created'][:10]<=end)]
    for row in feedback: refs.append('feedback:'+row['id'])
    reviews=[]
    for r in conn.execute("SELECT id,kind,source_instance,target_stage,reflection,decision,decision_reason,improvement,created,decided FROM v2_review_requests WHERE branch=? AND status IN ('APPROVED','REJECTED') ORDER BY created",(branch['id'],)):
        if start and r['created'][:10]<start or end and r['created'][:10]>end: continue
        if r['source_instance'] and r['source_instance'] not in {i['id'] for i in selected}: continue
        reviews.append(dict(r)); refs.append('review:'+r['id'])
    corpus={'project':project,'branch':branch['id'],'stages':[dict(id=r['stage'],status=r['status'],definition=json.loads(r['definition']),legacy_state=r['legacy_state']) for r in selected], 'worksheets':sheets,'reviews':reviews,'teacher_feedback':feedback}
    return branch,rubric,corpus,sorted(set(refs)),{'branch_id':branch['id'],'stage_ids':stages,'from_date':start,'to_date':end}

def _run_analysis(corpus, rubric, refs, model, effort, timeout):
    schema={'type':'object','additionalProperties':False,'required':['observations','possible_interpretations','missing_evidence','teaching_suggestions'],'properties':{
        'observations':{'type':'array','items':{'type':'object','additionalProperties':False,'required':['text','evidence_refs'],'properties':{'text':{'type':'string'},'evidence_refs':{'type':'array','items':{'type':'string'}}}}},
        'possible_interpretations':{'type':'array','items':{'type':'string'}},'missing_evidence':{'type':'array','items':{'type':'string'}},'teaching_suggestions':{'type':'array','items':{'type':'string'}}}}
    prompt=('只依据给定的授权学习证据，按给定量规生成过程性观察报告。不要评分、排名、推断人格或做阶段决定。'
            '每条观察必须引用 evidence_refs 中实际存在的证据编号；缺证据的判断放入 missing_evidence。解释须标注为可能解释。'
            '不输出量规分数。报告使用中文。\n量规：'+_dump(rubric)+'\n证据编号：'+_dump(refs)+'\n证据数据：'+_dump(corpus))
    import shutil
    binary=shutil.which('codex')
    if not binary: raise RuntimeError('本机未安装 Codex CLI，无法运行真实学习分析。')
    with tempfile.TemporaryDirectory(prefix='proposal-analysis-') as folder:
        output=Path(folder)/'analysis.json'; schema_path=Path(folder)/'schema.json'
        schema_path.write_text(_dump(schema),'utf-8')
        args=[binary,'exec','--ephemeral','--skip-git-repo-check','--json','--sandbox','read-only','--model',model,'-c',f'model_reasoning_effort="{effort}"','-C',folder,'--output-schema',str(schema_path),'-o',str(output),'-']
        result=subprocess.run(args,input=prompt,text=True,capture_output=True,timeout=timeout,check=False)
        if result.returncode or not output.is_file(): raise RuntimeError('学习分析模型调用失败：'+(result.stderr.strip()[-800:] or f'exit {result.returncode}'))
        report=json.loads(output.read_text('utf-8'))
    allowed=set(refs)
    for observation in report['observations']:
        if not observation['text'] or not observation['evidence_refs'] or any(ref not in allowed for ref in observation['evidence_refs']):
            raise ValueError('模型报告包含无效或缺少证据引用，已拒绝保存。')
    return report

def _parse_skill_frontmatter(text):
    lines=text.splitlines()
    meta={}
    if len(lines)>=3 and lines[0].strip()=='---':
        end=next((i for i in range(1,len(lines)) if lines[i].strip()=='---'),None)
        if end is not None:
            for line in lines[1:end]:
                m=re.match(r'^([A-Za-z0-9_-]+)\s*:\s*(.*)$',line)
                if m:
                    val=m.group(2).strip()
                    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                        val=val[1:-1]
                    meta[m.group(1).lower()]=val
            body='\n'.join(lines[end+1:]).lstrip('\n')
            return meta, body
    return meta, text

def _parse_skill_zip(conn, user, body):
    raw_b64=body.get('data_base64','')
    filename=str(body.get('filename') or 'skill.zip').strip()
    if not isinstance(raw_b64,str) or not raw_b64.strip():
        raise ValueError('请先选择要导入的 Skill ZIP 压缩包。')
    if ',' in raw_b64 and raw_b64.startswith('data:'):
        raw_b64=raw_b64.split(',',1)[1]
    if len(raw_b64)>3_000_000:
        raise ValueError('压缩包过大，请控制在 2MB 以内。')
    try:
        raw=base64.b64decode(raw_b64,validate=True)
    except Exception as exc:
        raise ValueError('压缩包数据编码无效。') from exc
    try:
        zf=zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ValueError('上传文件不是有效的 ZIP 压缩包。') from exc
    with zf:
        infos=zf.infolist()
        if len(infos)>120 or sum(i.file_size for i in infos)>2_500_000:
            raise ValueError('压缩包内文件过多或解压后体积超过 2.5MB。')
        entries={}
        for info in infos:
            if info.is_dir(): continue
            norm=posixpath.normpath(info.filename.replace('\\','/'))
            if norm.startswith('/') or norm=='..' or norm.startswith('../'):
                raise ValueError('压缩包包含不安全的路径。')
            parts=norm.split('/')
            if parts[0]=='__MACOSX' or any(p.startswith('.') for p in parts):
                continue
            entries[norm]=zf.read(info)
    skill_paths=[p for p in entries if posixpath.basename(p).lower()=='skill.md']
    if not skill_paths:
        raise ValueError('压缩包内未找到 SKILL.md。')
    if len(skill_paths)>1:
        raise ValueError('压缩包内只能包含一个 SKILL.md。')
    skill_path=skill_paths[0]
    root=posixpath.dirname(skill_path)
    try:
        raw_skill=entries[skill_path].decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('SKILL.md 必须是 UTF-8 编码文本。') from exc
    if not raw_skill.strip() or len(raw_skill)>200_000:
        raise ValueError('SKILL.md 内容为空或超出 200,000 字符限制。')
    meta, body_text=_parse_skill_frontmatter(raw_skill)
    stem=re.sub(r'\.zip$','',posixpath.basename(filename),flags=re.I)
    folder_name=posixpath.basename(root) if root else ''
    name=(meta.get('name') or folder_name or stem).strip()[:120]
    if not name:
        raise ValueError('无法识别 Skill 名称，请在 SKILL.md frontmatter 中填写 name。')
    desc=meta.get('description','').strip()
    if not desc:
        for line in body_text.splitlines():
            s=line.strip()
            if s and not s.startswith('#'):
                desc=s[:200]
                break
    desc=desc or name
    ref_prefix=(root+'/' if root else '')+'references/'
    refs=[]
    for p in sorted(entries):
        if p.startswith(ref_prefix) and p.lower().endswith(('.md','.txt')):
            try:
                ref_text=entries[p].decode('utf-8')
            except UnicodeDecodeError as exc:
                raise ValueError(f'参考资料 {p} 必须是 UTF-8 编码文本。') from exc
            refs.append({'name':p[len(ref_prefix):],'content':ref_text})
    existing=conn.execute('SELECT id,version FROM v2_skills WHERE owner=? AND name=? ORDER BY version DESC LIMIT 1',(user['id'],name)).fetchone()
    return {
        'name':name,
        'description':desc,
        'content':raw_skill,
        'references':refs,
        'files':sorted(entries.keys()),
        'existing':dict(id=existing['id'],version=existing['version']) if existing else None,
    }

def handle(conn, user, method, path, body, *, agent=False, agent_id=None, research_session_id=None):
    """Shared Web/MCP HTTP service for dynamic stages, workflow, sheets and teaching content."""
    parts=path.strip('/').split('/')
    if len(parts)<3 or parts[1]!='v2': return None
    op=parts[2:]
    now=_now()
    if op[0]=='projects' and len(op)>=3 and op[2]=='context' and method=='GET':
        return context(conn,user,op[1])
    if op[0]=='projects' and len(op)>=5 and op[2]=='branches' and op[4]=='skills' and method=='GET':
        project=op[1]; branch=_branch(conn,user,op[3])
        if branch['project']!=project: raise PermissionError('分支不属于当前项目。')
        aid=conn.execute('SELECT activity FROM projects WHERE id=?',(project,)).fetchone()['activity']
        stage=branch['current_stage']
        applicable="(NOT EXISTS(SELECT 1 FROM v2_skill_stages x WHERE x.skill=k.id) OR EXISTS(SELECT 1 FROM v2_skill_stages x WHERE x.skill=k.id AND x.stage=?))"
        if len(op)==5:
            return [dict(id=r['id'],name=r['name'],description=r['description'],version=r['version'],activity=r['activity'],stage_ids=[x['stage'] for x in conn.execute('SELECT stage FROM v2_skill_stages WHERE skill=?',(r['id'],))]) for r in conn.execute(f'SELECT k.* FROM v2_skills k WHERE k.enabled=1 AND (k.activity=? OR k.activity IS NULL) AND {applicable} ORDER BY k.name',(aid,stage))]
        row=conn.execute(f'SELECT k.* FROM v2_skills k WHERE k.id=? AND k.enabled=1 AND (k.activity=? OR k.activity IS NULL) AND {applicable}',(op[5],aid,stage)).fetchone()
        if not row: raise ValueError('当前阶段没有可用的此 Skill。')
        return dict(row,references=json.loads(row['references_json']),content_hash=hashlib.sha256(row['content'].encode()).hexdigest(),stage_ids=[r['stage'] for r in conn.execute('SELECT stage FROM v2_skill_stages WHERE skill=?',(row['id'],))])
    if op[0]=='projects' and len(op)>=3 and op[2]=='skills' and method=='GET':
        project=op[1]; project_scope(conn,user,project)
        aid=conn.execute('SELECT activity FROM projects WHERE id=?',(project,)).fetchone()['activity']
        if len(op)==3:
            return [dict(id=r['id'],name=r['name'],description=r['description'],version=r['version'],activity=r['activity'],stage_ids=[x['stage'] for x in conn.execute('SELECT stage FROM v2_skill_stages WHERE skill=?',(r['id'],))]) for r in conn.execute('SELECT * FROM v2_skills WHERE enabled=1 AND (activity=? OR activity IS NULL) ORDER BY name',(aid,))]
        row=conn.execute('SELECT * FROM v2_skills WHERE id=? AND enabled=1 AND (activity=? OR activity IS NULL)',(op[3],aid)).fetchone()
        if not row: raise ValueError('当前项目没有可用的此 Skill。')
        return dict(row,references=json.loads(row['references_json']))
    if op[0]=='projects' and len(op)>=3 and op[2]=='branches':
        project=op[1]; project_scope(conn,user,project)
        if method=='GET': return context(conn,user,project)['branches']
        if agent: raise PermissionError('Agent 不能代替学生提交新增研究分支申请。')
        if user['role']!='student': raise PermissionError('只能由学生本人申请新增研究分支。')
        source=_branch(conn,user,body.get('source_branch',''))
        if source['project']!=project: raise PermissionError('来源分支不属于当前项目。')
        if source['status']=='ARCHIVED': raise ValueError('存档分支不能开启新分支。')
        target=body.get('stage_id') or source['current_stage']
        stage=_stage(conn,target)
        if stage['activity']!=conn.execute('SELECT activity FROM projects WHERE id=?',(project,)).fetchone()['activity']: raise ValueError('阶段不属于当前活动。')
        reason=body.get('reason','').strip()
        if not reason: raise ValueError('新增分支申请须填写理由。')
        current=_current(conn,source)
        if conn.execute("SELECT 1 FROM v2_review_requests WHERE branch=? AND status='PENDING'",(source['id'],)).fetchone(): raise ValueError('该分支已有待审申请。')
        rid=_id('RR'); bid=_id('B')
        snap={'branch':source['id'],'revision':source['revision'],'current_stage':source['current_stage'],'target_stage':target,'target_definition_version':stage['version']}
        conn.execute('INSERT INTO v2_review_requests(id,kind,project,branch,source_instance,target_stage,reason,reflection,snapshot,expected_revision,status,created_by,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                     (rid,'BRANCH_CREATE',project,source['id'],current['id'] if current else '',target,reason,reason,_dump(snap),source['revision'],'PENDING',user['id'],now))
        return {'id':rid,'status':'PENDING'}
    if op[0]=='projects' and len(op)==3 and op[2]=='requests' and method=='POST':
        project=op[1]; project_scope(conn,user,project)
        if agent: raise PermissionError('AI 只能整理建议，正式提交由学生本人操作。')
        if user['role']!='student': raise PermissionError('只能由学生本人申请阶段流转。')
        bid=body.get('branch_id',''); branch=_branch(conn,user,bid)
        if branch['project']!=project or branch['status']!='ACTIVE': raise ValueError('当前分支不可申请流转。')
        current=_current(conn,branch)
        if not current or current['status']!='IN_PROGRESS': raise ValueError('当前阶段状态不允许提交申请。')
        kind=body.get('kind'); reflection=body.get('reflection','').strip(); reason=body.get('reason','').strip()
        if kind not in ('STAGE_ADVANCE','STAGE_ROLLBACK'): raise ValueError('申请类型无效。')
        if kind=='STAGE_ADVANCE' and not reflection: raise ValueError('阶段反思必填。')
        if kind=='STAGE_ROLLBACK' and not reason: raise ValueError('回退理由必填。')
        target=body.get('target_stage','')
        if kind=='STAGE_ROLLBACK':
            target_stage=_stage(conn,target)
            if target_stage['activity']!=conn.execute('SELECT activity FROM projects WHERE id=?',(project,)).fetchone()['activity']: raise ValueError('目标阶段不属于此项目。')
            current_def=_stage(conn,current['stage'])
            if target_stage['position']>=current_def['position'] or not target_stage['enabled']: raise ValueError('回退目标须是当前阶段之前的启用阶段。')
        else:
            activity=conn.execute('SELECT activity FROM projects WHERE id=?',(project,)).fetchone()['activity']
            target_stage=_next_stage(conn,activity,bid,current['stage'])
            target=target_stage['id'] if target_stage else ''
        target_version=target_stage['version'] if target_stage else None
        if conn.execute("SELECT 1 FROM v2_review_requests WHERE branch=? AND status='PENDING'",(bid,)).fetchone(): raise ValueError('该分支已有待审申请。')
        current_definition=_stage(conn,current['stage'])
        latest_definition=conn.execute('SELECT definition FROM v2_stage_versions WHERE stage=? AND version=?',(current_definition['id'],current_definition['version'])).fetchone()['definition']
        conn.execute("UPDATE v2_stage_instances SET status='PENDING_REVIEW',revision=revision+1,definition_version=?,definition=? WHERE id=?",(current_definition['version'],latest_definition,current['id']))
        rid=_id('RR'); snapshot=dict(branch=bid,branch_revision=branch['revision'],stage=current['id'],stage_revision=current['revision'],stage_definition_version=current_definition['version'],target_stage=target,target_definition_version=target_version)
        snapshot.update(name=current_definition['name'],requirements=current_definition['requirements'],
                        worksheets=[dict(w) for w in conn.execute('SELECT id,revision FROM v2_worksheets WHERE stage_instance=? AND branch=?',(current['id'],bid))])
        conn.execute('INSERT INTO v2_review_requests(id,kind,project,branch,source_instance,target_stage,reason,reflection,snapshot,expected_revision,status,created_by,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                     (rid,kind,project,bid,current['id'],target,reason,reflection,_dump(snapshot),branch['revision'], 'PENDING',user['id'],now))
        return {'id':rid,'status':'PENDING'}
    if op[0]=='activities' and len(op)>=3 and op[2]=='stages':
        aid=op[1]; _teacher_activity(conn,user,aid)
        if len(op)==5 and op[4]=='versions' and method=='GET':
            stage=_stage(conn,op[3])
            if stage['activity']!=aid: raise PermissionError('阶段不属于此活动。')
            return [dict(r,definition=json.loads(r['definition'])) for r in conn.execute('SELECT * FROM v2_stage_versions WHERE stage=? ORDER BY version DESC',(op[3],))]
        if method=='GET': return [dict(r) for r in conn.execute('SELECT * FROM v2_stages WHERE activity=? ORDER BY position,id',(aid,))]
        sid=op[3] if len(op)>3 else ''
        if sid:
            old=_stage(conn,sid)
            if old['activity']!=aid: raise ValueError('阶段不属于此活动。')
        else: sid=_id('ST')
        name=body.get('name','').strip(); description=body.get('description','').strip(); requirements=body.get('requirements','').strip()
        if not name or not description: raise ValueError('阶段名称和说明必填。')
        position=body.get('position',0); enabled=body.get('enabled',True)
        if type(position) is not int or position<0: raise ValueError('阶段排序无效。')
        if enabled in (0,1,'0','1'): enabled=bool(int(enabled))
        if type(enabled) is not bool: raise ValueError('阶段启用状态无效。')
        if len(op)>3:
            if not enabled and conn.execute("SELECT 1 FROM v2_branches WHERE status='ACTIVE' AND current_stage=?",(sid,)).fetchone():
                raise ValueError('有学生正在本阶段学习，暂不能停用。')
            if not enabled and not conn.execute('SELECT 1 FROM v2_stages WHERE activity=? AND enabled=1 AND id<>?',(aid,sid)).fetchone():
                raise ValueError('至少保留一个启用阶段。')
            if body.get('version')!=old['version']: raise RuntimeError('阶段已被其他人修改，请刷新。')
            if position<old['position']: conn.execute('UPDATE v2_stages SET position=position+1 WHERE activity=? AND position>=? AND position<? AND id<>?',(aid,position,old['position'],sid))
            elif position>old['position']: conn.execute('UPDATE v2_stages SET position=position-1 WHERE activity=? AND position>? AND position<=? AND id<>?',(aid,old['position'],position,sid))
            version=old['version']+1
            conn.execute('UPDATE v2_stages SET name=?,description=?,requirements=?,position=?,enabled=?,version=?,updated=? WHERE id=?',
                         (name,description,requirements,position,int(enabled),version,now,sid))
        else:
            conn.execute('UPDATE v2_stages SET position=position+1 WHERE activity=? AND position>=?',(aid,position))
            version=1; conn.execute('INSERT INTO v2_stages VALUES(?,?,?,?,?,?,?,?,?)',(sid,aid,name,description,requirements,position,int(enabled),version,now))
        definition=dict(id=sid,name=name,description=description,requirements=requirements,position=position,enabled=enabled,version=version)
        conn.execute('INSERT INTO v2_stage_versions VALUES(?,?,?,?,?)',(sid,version,_dump(definition),user['id'],now))
        conn.execute("""UPDATE v2_stage_instances SET definition=?,definition_version=?
            WHERE stage=? AND status!='APPROVED' AND branch IN (SELECT id FROM v2_branches WHERE status='ACTIVE')""",(_dump(definition),version,sid))
        _invalidate_activity_reviews(conn,aid,'阶段配置或排序已变化，原申请已失效。')
        return definition
    if op[0]=='activities' and len(op)==3 and op[2]=='rubrics':
        aid=op[1]
        if method=='GET':
            _teacher_activity(conn,user,aid)
            return [dict(r,dimensions=json.loads(r['dimensions'])) for r in conn.execute('SELECT * FROM v2_rubrics WHERE activity=? ORDER BY name',(aid,))]
        if user['role']!='teacher': raise PermissionError('只有负责教师可管理量规。')
        _teacher_activity(conn,user,aid)
        name=body.get('name','').strip(); dims=body.get('dimensions')
        if not name or not isinstance(dims,list) or not dims or any(not isinstance(d,dict) or not isinstance(d.get('name'),str) or not d['name'].strip() or not isinstance(d.get('levels'),list) or not d['levels'] for d in dims): raise ValueError('量规维度须包含名称和层级。')
        if len({d['name'] for d in dims})!=len(dims): raise ValueError('量规维度名称不能重复。')
        rid=body.get('id') or _id('RU'); old=conn.execute('SELECT * FROM v2_rubrics WHERE id=?',(rid,)).fetchone()
        if old and (old['owner']!=user['id'] or old['activity']!=aid): raise PermissionError('无权修改此量规。')
        if old and body.get('version')!=old['version']: raise RuntimeError('量规已有新版本，请刷新。')
        ver=old['version']+1 if old else 1
        if old: conn.execute('UPDATE v2_rubrics SET name=?,dimensions=?,version=?,updated=? WHERE id=?',(name,_dump(dims),ver,now,rid))
        else: conn.execute('INSERT INTO v2_rubrics VALUES(?,?,?,?,?,?,?)',(rid,aid,name,_dump(dims),ver,user['id'],now))
        conn.execute('INSERT INTO v2_rubric_versions VALUES(?,?,?,?,?)',(rid,ver,_dump({'name':name,'dimensions':dims}),user['id'],now))
        return dict(id=rid,name=name,dimensions=dims,version=ver)
    if op[0]=='activities' and len(op)==5 and op[2]=='rubrics' and op[4]=='versions' and method=='GET':
        rubric=conn.execute('SELECT * FROM v2_rubrics WHERE id=? AND activity=?',(op[3],op[1])).fetchone()
        if not rubric: raise ValueError('量规不存在。')
        _teacher_activity(conn,user,op[1])
        return [dict(r,definition=json.loads(r['definition'])) for r in conn.execute('SELECT * FROM v2_rubric_versions WHERE rubric=? ORDER BY version DESC',(op[3],))]
    if op[0]=='review-requests':
        if len(op)==1 and method=='GET':
            if user['role'] not in ('teacher','administrator'): raise PermissionError('只有教师可以查看待审申请。')
            return [dict(r) for r in conn.execute("SELECT r.* FROM v2_review_requests r JOIN activities a ON a.id=(SELECT activity FROM projects WHERE id=r.project) WHERE a.teacher=? ORDER BY r.created DESC",(user['id'],))]
        if len(op)==2 and method=='POST':
            if user['role']!='teacher': raise PermissionError('正式审批仅限负责教师。')
            req=conn.execute('SELECT r.*,a.teacher FROM v2_review_requests r JOIN projects p ON p.id=r.project JOIN activities a ON a.id=p.activity WHERE r.id=?',(op[1],)).fetchone()
            if not req or req['teacher']!=user['id']: raise PermissionError('无权审批此申请。')
            if req['status']!='PENDING': raise ValueError('申请已处理。')
            approved=body.get('decision')=='APPROVED'; reason=body.get('reason','').strip(); improvement=body.get('improvement','').strip()
            if body.get('decision') not in ('APPROVED','REJECTED'): raise ValueError('审批决定无效。')
            if not approved and (not reason or not improvement): raise ValueError('驳回必须同时填写理由和改进建议。')
            branch=_branch(conn,user,req['branch'])
            current=_current(conn,branch)
            snapshot=json.loads(req['snapshot'])
            if branch['revision']!=req['expected_revision'] or (current and current['id']!=req['source_instance']): raise RuntimeError('申请依据已变化，请由学生重新确认后提交。')
            source=None
            if req['kind'] in ('STAGE_ADVANCE','STAGE_ROLLBACK'):
                source=conn.execute('SELECT * FROM v2_stage_instances WHERE id=?',(req['source_instance'],)).fetchone()
                if not source or source['status']!='PENDING_REVIEW' or source['revision']!=snapshot['stage_revision']+1:
                    raise RuntimeError('阶段成果已变化，请由学生重新确认后提交。')
                if _stage(conn,source['stage'])['version']!=snapshot['stage_definition_version']:
                    raise RuntimeError('阶段要求在申请后发生变化，请由学生重新确认后提交。')
            if req['kind']=='STAGE_ADVANCE':
                activity=conn.execute('SELECT activity FROM projects WHERE id=?',(req['project'],)).fetchone()['activity']
                latest=_next_stage(conn,activity,branch['id'],source['stage'])
                if (latest['id'] if latest else '') != req['target_stage']:
                    raise RuntimeError('阶段顺序已变化，请由学生确认最新的下一阶段后重新申请。')
            if req['kind'] in ('STAGE_ROLLBACK','BRANCH_CREATE') and not conn.execute('SELECT 1 FROM v2_stages WHERE id=? AND enabled=1',(req['target_stage'],)).fetchone():
                raise RuntimeError('目标阶段已停用，请由学生重新确认。')
            target_config=conn.execute('SELECT version FROM v2_stages WHERE id=?',(req['target_stage'],)).fetchone() if req['target_stage'] else None
            if target_config and snapshot.get('target_definition_version')!=target_config['version']:
                raise RuntimeError('目标阶段配置在申请后发生变化，请由学生重新确认。')
            conn.execute('UPDATE v2_review_requests SET status=?,decided_by=?,decision=?,decision_reason=?,improvement=?,decided=? WHERE id=? AND status=\'PENDING\'',
                         (body['decision'],user['id'],body['decision'],reason,improvement,now,req['id']))
            if not approved:
                conn.execute("UPDATE v2_stage_instances SET status='IN_PROGRESS',revision=revision+1 WHERE id=? AND status='PENDING_REVIEW'",(req['source_instance'],))
                return {'id':req['id'],'status':'REJECTED'}
            if req['kind']=='STAGE_ADVANCE':
                inst=conn.execute('SELECT * FROM v2_stage_instances WHERE id=?',(req['source_instance'],)).fetchone()
                if not inst or inst['status']!='PENDING_REVIEW': raise RuntimeError('阶段状态已变化。')
                conn.execute('UPDATE v2_stage_instances SET status=\'APPROVED\',revision=revision+1,approved_by=?,approved_at=? WHERE id=?',(user['id'],now,inst['id']))
                next_stage=conn.execute('SELECT s.*,v.definition FROM v2_stages s LEFT JOIN v2_stage_versions v ON v.stage=s.id AND v.version=s.version WHERE s.id=? AND s.enabled=1',(req['target_stage'],)).fetchone()
                if not next_stage: conn.execute("UPDATE v2_branches SET status='COMPLETED',current_stage=NULL,revision=revision+1 WHERE id=?",(branch['id'],))
                else:
                    definition=json.loads(next_stage['definition'])
                    iid=_id('SI'); conn.execute('INSERT OR IGNORE INTO v2_stage_instances VALUES(?,?,?,?,?,?,1,NULL,NULL,NULL)',(iid,branch['id'],next_stage['id'],next_stage['version'],_dump(definition),'IN_PROGRESS'))
                    conn.execute('UPDATE v2_branches SET current_stage=?,revision=revision+1 WHERE id=?',(next_stage['id'],branch['id']))
            elif req['kind']=='STAGE_ROLLBACK':
                conn.execute("UPDATE v2_branches SET status='ARCHIVED',revision=revision+1 WHERE id=?",(branch['id'],))
                new_id=_id('B'); conn.execute('INSERT INTO v2_branches VALUES(?,?,?,?,?,?,?,?,?)',(new_id,branch['project'],'回退分支',branch['id'],req['target_stage'],'ACTIVE',req['target_stage'],1,now))
                research_store.clone_scope(conn,_research_scope(branch),f"{branch['project']}::branch::{new_id}")
                stages=conn.execute('SELECT * FROM v2_stages WHERE activity=? AND enabled=1 ORDER BY position',(conn.execute('SELECT activity FROM projects WHERE id=?',(req['project'],)).fetchone()['activity'],)).fetchall()
                targetpos=next(s['position'] for s in stages if s['id']==req['target_stage'])
                for st in stages:
                    if st['position']==targetpos:
                        definition=dict(id=st['id'],name=st['name'],description=st['description'],requirements=st['requirements'],version=st['version'],position=st['position'])
                        conn.execute('INSERT INTO v2_stage_instances VALUES(?,?,?,?,?,?,1,NULL,NULL,NULL)',(_id('SI'),new_id,st['id'],st['version'],_dump(definition),'IN_PROGRESS'))
                    else:
                        old=conn.execute('SELECT * FROM v2_stage_instances WHERE branch=? AND stage=?',(branch['id'],st['id'])).fetchone()
                        if old and old['status']=='APPROVED': conn.execute('INSERT INTO v2_stage_instances VALUES(?,?,?,?,?,?,?,?,?,?)',(_id('SI'),new_id,st['id'],old['definition_version'],old['definition'],'APPROVED',1,'inherited_approval',old['approved_by'],old['approved_at']))
            elif req['kind']=='BRANCH_CREATE':
                new_id=_id('B'); conn.execute('INSERT INTO v2_branches VALUES(?,?,?,?,?,?,?,?,?)',(new_id,branch['project'],'研究分支',branch['id'],req['target_stage'],'ACTIVE',req['target_stage'],1,now))
                research_store.clone_scope(conn,_research_scope(branch),f"{branch['project']}::branch::{new_id}")
                stages=conn.execute('SELECT * FROM v2_stages WHERE activity=? AND enabled=1 ORDER BY position',(conn.execute('SELECT activity FROM projects WHERE id=?',(req['project'],)).fetchone()['activity'],)).fetchall()
                targetpos=next(s['position'] for s in stages if s['id']==req['target_stage'])
                for st in stages:
                    if st['position']==targetpos:
                        ver=conn.execute('SELECT definition FROM v2_stage_versions WHERE stage=? AND version=?',(st['id'],st['version'])).fetchone()
                        conn.execute('INSERT INTO v2_stage_instances VALUES(?,?,?,?,?,?,1,NULL,NULL,NULL)',(_id('SI'),new_id,st['id'],st['version'],ver['definition'],'IN_PROGRESS'))
                    else:
                        old=conn.execute('SELECT * FROM v2_stage_instances WHERE branch=? AND stage=?',(branch['id'],st['id'])).fetchone()
                        if old and old['status']=='APPROVED': conn.execute('INSERT INTO v2_stage_instances VALUES(?,?,?,?,?,?,?,?,?,?)',(_id('SI'),new_id,st['id'],old['definition_version'],old['definition'],'APPROVED',1,'inherited_approval',old['approved_by'],old['approved_at']))
            return {'id':req['id'],'status':'APPROVED'}
    if op[0]=='branches' and len(op)>=3 and op[2]=='stages' and method=='GET':
        branch=_branch(conn,user,op[1])
        return [dict(r,definition=json.loads(r['definition'])) for r in conn.execute('SELECT si.*,s.position FROM v2_stage_instances si JOIN v2_stages s ON s.id=si.stage WHERE branch=? ORDER BY s.position',(branch['id'],))]
    if op[0]=='worksheet-templates':
        if method=='GET':
            if len(op)==3 and op[2]=='versions':
                template=conn.execute('SELECT * FROM v2_templates WHERE id=?',(op[1],)).fetchone()
                if not template: raise ValueError('模板不存在。')
                _teacher_activity(conn,user,template['activity'])
                return [dict(r,definition=json.loads(r['definition'])) for r in conn.execute('SELECT * FROM v2_template_versions WHERE template=? ORDER BY version DESC',(op[1],))]
            aid=body.get('activity_id')
            if not aid: return []
            _teacher_activity(conn,user,aid)
            return [dict(r,schema=json.loads(r['schema']),ui_schema=json.loads(r['ui_schema'])) for r in conn.execute('SELECT * FROM v2_templates WHERE activity=? ORDER BY updated DESC',(aid,))]
        if user['role']!='teacher': raise PermissionError('Worksheet 模板仅限负责教师管理。')
        aid=body.get('activity_id',''); _teacher_activity(conn,user,aid)
        name=body.get('name','').strip(); schema=body.get('schema')
        validate_schema(schema,{})
        if not name: raise ValueError('模板名称必填。')
        tid=body.get('id') or _id('WT'); old=conn.execute('SELECT * FROM v2_templates WHERE id=?',(tid,)).fetchone()
        if old and old['activity']!=aid: raise PermissionError('模板不属于此活动。')
        if old and body.get('version')!=old['version']: raise RuntimeError('模板已被修改，请刷新。')
        ver=(old['version']+1) if old else 1
        enabled=body.get('enabled',True)
        if type(enabled) is not bool: raise ValueError('模板启用状态无效。')
        definition=dict(name=name,description=body.get('description',''),schema=schema,ui_schema=body.get('ui_schema',{}),version=ver,enabled=enabled)
        if old:
            conn.execute('UPDATE v2_templates SET name=?,description=?,schema=?,ui_schema=?,version=?,enabled=?,updated=? WHERE id=?',(name,definition['description'],_dump(schema),_dump(definition['ui_schema']),ver,int(enabled),now,tid))
        else: conn.execute('INSERT INTO v2_templates VALUES(?,?,?,?,?,?,?,?,?,?)',(tid,aid,name,definition['description'],_dump(schema),_dump(definition['ui_schema']),ver,int(enabled),user['id'],now))
        conn.execute('INSERT INTO v2_template_versions VALUES(?,?,?,?,?)',(tid,ver,_dump(definition),user['id'],now))
        conn.execute('DELETE FROM v2_template_stages WHERE template=?',(tid,))
        for sid in body.get('stage_ids',[]):
            stage=_stage(conn,sid)
            if stage['activity']!=aid: raise ValueError('阶段不属于此活动。')
            conn.execute('INSERT INTO v2_template_stages VALUES(?,?)',(tid,sid))
        return dict(id=tid,**definition)
    if op[0]=='branches' and len(op)>=3 and op[2]=='worksheets':
        branch=_branch(conn,user,op[1])
        if len(op)==5 and op[4]=='history' and method=='GET':
            row=conn.execute('SELECT * FROM v2_worksheets WHERE id=? AND branch=?',(op[3],branch['id'])).fetchone()
            if not row: raise PermissionError('Worksheet 不属于当前分支。')
            return [dict(r,data=json.loads(r['data']),source_refs=json.loads(r['source_refs'])) for r in conn.execute('SELECT * FROM v2_worksheet_revisions WHERE worksheet=? ORDER BY revision',(row['id'],))]
        if len(op)==4 and method=='GET':
            row=conn.execute('SELECT * FROM v2_worksheets WHERE id=? AND branch=?',(op[3],branch['id'])).fetchone()
            if not row: raise PermissionError('Worksheet 不属于当前分支。')
            version=conn.execute('SELECT definition FROM v2_template_versions WHERE template=? AND version=?',(row['template'],row['template_version'])).fetchone()
            definition=json.loads(version['definition']) if version else {}
            return dict(row,data=json.loads(row['data']),schema=definition.get('schema',{}),template_name=definition.get('name',row['template']))
        if method=='GET':
            result=[]
            for r in conn.execute('SELECT * FROM v2_worksheets WHERE branch=? ORDER BY updated DESC',(branch['id'],)):
                version=conn.execute('SELECT definition FROM v2_template_versions WHERE template=? AND version=?',(r['template'],r['template_version'])).fetchone()
                definition=json.loads(version['definition']) if version else {}
                result.append(dict(r,data=json.loads(r['data']),schema=definition.get('schema',{}),template_name=definition.get('name',r['template'])))
            return result
        if user['role']!='student': raise PermissionError('只有学生本人或其授权教学会话可编辑 Worksheet。')
        if branch['status']!='ACTIVE': raise PermissionError('存档或已完成分支为只读。')
        inst=conn.execute("SELECT * FROM v2_stage_instances WHERE id=? AND branch=? AND status IN ('IN_PROGRESS','PENDING_REVIEW')",(body.get('stage_instance_id'),branch['id'])).fetchone()
        if not inst or branch['current_stage']!=inst['stage']: raise ValueError('只能在当前活动阶段写入 Worksheet。')
        wid=body.get('worksheet_id'); old=None
        if wid:
            old=conn.execute('SELECT * FROM v2_worksheets WHERE id=? AND branch=?',(wid,branch['id'])).fetchone()
            if not old: raise PermissionError('Worksheet 不属于当前分支。')
            if old['stage_instance']!=inst['id'] or old['template']!=body.get('template_id'):
                raise ValueError('修订必须沿用原 Worksheet 的阶段和模板。')
        template=conn.execute('SELECT * FROM v2_templates WHERE id=?',(old['template'] if old else body.get('template_id',''),)).fetchone()
        if not template or (not old and not template['enabled']): raise ValueError('Worksheet 模板不存在或已停用。')
        if old and template['version']!=old['template_version']:
            version=conn.execute('SELECT definition FROM v2_template_versions WHERE template=? AND version=?',(old['template'],old['template_version'])).fetchone()
            if not version: raise RuntimeError('Worksheet 所属模板版本缺失，不能安全修改。')
            sheet_schema=json.loads(version['definition'])['schema']
        else: sheet_schema=json.loads(template['schema'])
        aid=conn.execute('SELECT activity FROM projects WHERE id=?',(branch['project'],)).fetchone()['activity']
        if template['activity']!=aid: raise ValueError('模板不属于当前活动。')
        if not old:
            link=conn.execute('SELECT 1 FROM v2_template_stages WHERE template=? AND stage=?',(template['id'],inst['stage'])).fetchone()
            if not link: raise ValueError('模板未关联当前阶段。')
        data=body.get('data',{}); validate_schema(sheet_schema,data)
        refs=body.get('source_message_refs',[])
        if not isinstance(refs,list) or any(not isinstance(v,str) for v in refs): raise ValueError('来源消息引用无效。')
        request_id=body.get('request_id')
        digest=hashlib.sha256(_dump({k:v for k,v in body.items() if k!='request_id'}).encode()).hexdigest()
        if request_id:
            prior=conn.execute('SELECT digest,result FROM v2_idempotency WHERE project=? AND actor=? AND request_id=?',(branch['project'],user['id'],request_id)).fetchone()
            if prior:
                if prior['digest']!=digest: raise RuntimeError('此请求编号已用于不同内容。')
                return json.loads(prior['result'])
        if not wid:
            wid=_id('WS'); conn.execute('INSERT INTO v2_worksheets(id,project,branch,stage_instance,template,template_version,data,revision,created_by,created,updated,created_by_type,created_by_agent,created_research_session) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(wid,branch['project'],branch['id'],inst['id'],template['id'],template['version'],_dump(data),1,user['id'],now,now,'agent' if agent_id else 'human',agent_id,research_session_id))
            conn.execute('INSERT INTO v2_worksheet_revisions(worksheet,revision,data,actor,source_refs,created,actor_type,agent_id,research_session) VALUES(?,?,?,?,?,?,?,?,?)',(wid,1,_dump(data),user['id'],_dump(refs),now,'agent' if agent_id else 'human',agent_id,research_session_id))
        else:
            old=conn.execute('SELECT * FROM v2_worksheets WHERE id=? AND branch=?',(wid,branch['id'])).fetchone()
            if not old: raise PermissionError('Worksheet 不属于当前分支。')
            if old['revision']!=body.get('expected_revision'): raise RuntimeError('Worksheet 已有新修订，请刷新后再编辑。')
            rev=old['revision']+1
            conn.execute('UPDATE v2_worksheets SET data=?,revision=?,updated=? WHERE id=?',(_dump(data),rev,now,wid))
            conn.execute('INSERT INTO v2_worksheet_revisions(worksheet,revision,data,actor,source_refs,created,actor_type,agent_id,research_session) VALUES(?,?,?,?,?,?,?,?,?)',(wid,rev,_dump(data),user['id'],_dump(refs),now,'agent' if agent_id else 'human',agent_id,research_session_id))
        _invalidate_pending(conn,branch['id'],'申请依据已在待审期间修改，旧申请已失效。')
        result=dict(id=wid,revision=1 if body.get('expected_revision') is None else body['expected_revision']+1,data=data,template_version=old['template_version'] if old else template['version'])
        if request_id: conn.execute('INSERT INTO v2_idempotency VALUES(?,?,?,?,?,?)',(branch['project'],user['id'],request_id,digest,_dump(result),now))
        return result
    if op[0]=='branches' and len(op)==3 and op[2]=='templates' and method=='GET':
        branch=_branch(conn,user,op[1]); current=_current(conn,branch)
        if not current: return []
        return [dict(t, schema=json.loads(t['schema']), ui_schema=json.loads(t['ui_schema'])) for t in conn.execute('SELECT t.* FROM v2_templates t JOIN v2_template_stages x ON x.template=t.id WHERE x.stage=? AND t.enabled=1 AND t.activity=(SELECT activity FROM projects WHERE id=?) ORDER BY t.name',(current['stage'],branch['project']))]
    if op[0]=='skills':
        if method=='GET':
            if len(op)==3 and op[2]=='versions':
                row=conn.execute('SELECT * FROM v2_skills WHERE id=?',(op[1],)).fetchone()
                if not row: raise ValueError('Skill 不存在。')
                if user['role']!='teacher' or row['owner']!=user['id']: raise PermissionError('无权读取此 Skill 的版本历史。')
                return [dict(r,definition=json.loads(r['definition'])) for r in conn.execute('SELECT * FROM v2_skill_versions WHERE skill=? ORDER BY version DESC',(op[1],))]
            if len(op)>1:
                row=conn.execute('SELECT * FROM v2_skills WHERE id=? AND enabled=1',(op[1],)).fetchone()
                if not row: raise ValueError('Skill 不存在。')
                if user['role']!='teacher' or row['owner']!=user['id']: raise PermissionError('无权读取其他教师的 Skill。')
                return dict(row,references=json.loads(row['references_json']),stage_ids=[r['stage'] for r in conn.execute('SELECT stage FROM v2_skill_stages WHERE skill=?',(row['id'],))])
            if user['role']!='teacher': raise PermissionError('读取教学 Skill 须从授权项目上下文进入。')
            return [dict(id=r['id'],name=r['name'],description=r['description'],version=r['version'],enabled=r['enabled'],activity=r['activity']) for r in conn.execute('SELECT * FROM v2_skills WHERE enabled=1 AND (owner=? OR activity IS NULL) ORDER BY name',(user['id'],))]
        if user['role']!='teacher': raise PermissionError('只有教师可管理教学 Skill。')
        if len(op)==2 and op[1]=='parse-zip':
            return _parse_skill_zip(conn, user, body)
        name=body.get('name','').strip(); content=body.get('content','')
        if not name or not isinstance(content,str) or not content.strip() or len(content)>200000: raise ValueError('Skill 名称或内容无效。')
        refs=body.get('references',[])
        if not isinstance(refs,list) or any(not isinstance(ref,dict) or not isinstance(ref.get('name'),str) or not isinstance(ref.get('content'),str) for ref in refs): raise ValueError('Skill 参考资料格式无效。')
        sid=body.get('id') or _id('SK'); old=conn.execute('SELECT * FROM v2_skills WHERE id=?',(sid,)).fetchone()
        if old and old['owner']!=user['id']: raise PermissionError('无权修改此 Skill。')
        if old and body.get('version')!=old['version']: raise RuntimeError('Skill 已有新版本，请刷新。')
        activity_id=body.get('activity_id',old['activity'] if old else None)
        if activity_id is not None: _teacher_activity(conn,user,activity_id)
        ver=old['version']+1 if old else 1; definition=dict(name=name,description=body.get('description',''),content=content,references=refs,version=ver)
        enabled=body.get('enabled',True)
        if type(enabled) is not bool: raise ValueError('Skill 启用状态无效。')
        definition['enabled']=enabled
        if old: conn.execute('UPDATE v2_skills SET name=?,description=?,content=?,references_json=?,version=?,enabled=?,updated=? WHERE id=?',(name,definition['description'],content,_dump(refs),ver,int(enabled),now,sid))
        else: conn.execute('INSERT INTO v2_skills VALUES(?,?,?,?,?,?,?,?,?,?)',(sid,activity_id,name,definition['description'],content,_dump(refs),ver,int(enabled),user['id'],now))
        conn.execute('INSERT INTO v2_skill_versions VALUES(?,?,?,?,?)',(sid,ver,_dump(definition),user['id'],now))
        conn.execute('DELETE FROM v2_skill_stages WHERE skill=?',(sid,))
        for stage_id in body.get('stage_ids',[]):
            stage=_stage(conn,stage_id)
            if stage['activity']!=activity_id or not conn.execute('SELECT 1 FROM activities WHERE id=? AND teacher=?',(stage['activity'],user['id'])).fetchone(): raise PermissionError('Skill 阶段关联必须属于负责教师的活动。')
            conn.execute('INSERT INTO v2_skill_stages VALUES(?,?)',(sid,stage_id))
        return dict(id=sid,**definition)
    if op[0]=='learning-analyses':
        if len(op)==1 and method=='POST':
            project=body.get('project_id',''); branch,rubric,corpus,refs,scope=_analysis(conn,user,project,body)
            try: from .runtime_config import load_launch_config
            except ImportError: from runtime_config import load_launch_config
            config=load_launch_config('teacher')
            aid=_id('LA'); created=now
            conn.execute('INSERT INTO v2_analyses VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(aid,project,branch['id'],user['id'],rubric['id'],rubric['version'],_dump(scope),_dump(refs),'{}','RUNNING',config['model'],created))
            try:
                rubric_data=dict(id=rubric['id'],name=rubric['name'],version=rubric['version'],dimensions=json.loads(rubric['dimensions']))
                report=_run_analysis(corpus,rubric_data,refs,config['model'],config['reasoning_effort'],config['prepare_timeout_seconds'])
                result={'observations':report['observations'],'possible_interpretations':report['possible_interpretations'],'missing_evidence':report['missing_evidence'],'teaching_suggestions':report['teaching_suggestions']}
                conn.execute("UPDATE v2_analyses SET result=?,status='COMPLETE' WHERE id=?",(_dump(result),aid))
            except Exception as error:
                conn.execute("UPDATE v2_analyses SET result=?,status='FAILED' WHERE id=?",(_dump({'error':str(error)[:1000]}),aid))
                return dict(id=aid,status='FAILED',error='学习分析失败，未生成报告；可修正配置后重新发起。')
            return dict(id=aid,status='COMPLETE',model=config['model'],rubric_version=rubric['version'],evidence_refs=refs,result=result)
        if len(op)==1 and method=='GET':
            project=body.get('project_id',''); project_scope(conn,user,project)
            if user['role']!='teacher': raise PermissionError('只有负责教师可读取学习分析。')
            return [dict(r,result=json.loads(r['result']),evidence_refs=json.loads(r['evidence_refs']),scope=json.loads(r['scope'])) for r in conn.execute('SELECT * FROM v2_analyses WHERE project=? AND teacher=? ORDER BY created DESC',(project,user['id']))]
        if len(op)==2 and method=='GET':
            row=conn.execute('SELECT * FROM v2_analyses WHERE id=?',(op[1],)).fetchone()
            if not row: raise ValueError('分析报告不存在。')
            project_scope(conn,user,row['project'])
            if user['role']!='teacher' or row['teacher']!=user['id']: raise PermissionError('无权读取此分析报告。')
            return dict(row,result=json.loads(row['result']),evidence_refs=json.loads(row['evidence_refs']),scope=json.loads(row['scope']))
    if op[0]=='feedback':
        if method=='GET':
            bid=body.get('branch_id',''); branch=_branch(conn,user,bid)
            return [dict(r) for r in conn.execute('SELECT * FROM v2_feedback WHERE project=? AND branch=? ORDER BY created',(branch['project'],bid))]
        if method=='POST':
            bid=body.get('branch_id',''); branch=_branch(conn,user,bid)
            if user['role']!='teacher': raise PermissionError('仅负责教师可发送教学反馈。')
            content=body.get('content','').strip()
            if not content: raise ValueError('反馈内容不能为空。')
            fid=_id('FB'); conn.execute('INSERT INTO v2_feedback VALUES(?,?,?,?,?,?,?)',(fid,branch['project'],bid,user['id'],body.get('target_ref','branch'),content,now))
            return {'id':fid,'created':now}
    if op[0]=='admin' and len(op)>1 and op[1]=='users':
        if user['role']!='administrator': raise PermissionError('仅管理员可管理账户。')
        if method=='GET' and len(op)==2: return [dict(id=r['id'],username=r['username'],name=r['name'],role=r['role'],enabled=bool(r['enabled'])) for r in conn.execute('SELECT u.*,s.enabled FROM users u JOIN v2_user_status s ON s.user=u.id ORDER BY u.username')]
        if method=='POST' and len(op)==3:
            target=conn.execute('SELECT * FROM users WHERE id=?',(op[2],)).fetchone()
            if not target: raise ValueError('账户不存在。')
            role=body.get('role')
            if role is not None:
                if role not in ('administrator','teacher','student'): raise ValueError('角色无效。')
                if role!=target['role'] and conn.execute('SELECT 1 FROM activities WHERE teacher=?',(target['id'],)).fetchone() and role!='teacher':
                    raise ValueError('请先将此教师负责的活动重新分配。')
                conn.execute('UPDATE users SET role=? WHERE id=?',(role,target['id']))
                conn.execute('DELETE FROM sessions WHERE user=?',(target['id'],))
            enabled=body.get('enabled')
            if enabled is not None:
                if type(enabled) is not bool: raise ValueError('enabled 必须为布尔值。')
                conn.execute('UPDATE v2_user_status SET enabled=?,updated=? WHERE user=?',(int(enabled),now,target['id']))
                if not enabled: conn.execute('DELETE FROM sessions WHERE user=?',(target['id'],))
            if enabled is False or (role and role!=target['role']):
                conn.execute('UPDATE agent_identities SET revoked=? WHERE user_id=? AND revoked IS NULL',(time.time(),target['id']))
                conn.execute('UPDATE agent_tokens SET revoked=? WHERE user_id=? AND revoked IS NULL',(time.time(),target['id']))
                conn.execute('UPDATE research_sessions SET ended=? WHERE user_id=? AND ended IS NULL',(time.time(),target['id']))
            password=body.get('password')
            if password is not None:
                if not isinstance(password,str) or len(password)<8: raise ValueError('新密码至少八位。')
                salt=secrets.token_bytes(16); digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,240000)
                conn.execute('UPDATE users SET salt=?,pw=? WHERE id=?',(salt,digest,target['id']))
                conn.execute('DELETE FROM sessions WHERE user=?',(target['id'],))
            conn.execute('INSERT INTO v2_admin_audit VALUES(?,?,?,?,?,?)',(_id('AUD'),user['id'],'user_update',target['id'],_dump({'role':role,'enabled':enabled,'password_reset':password is not None}),now))
            return {'id':target['id'],'role':role or target['role'],'enabled':bool(conn.execute('SELECT enabled FROM v2_user_status WHERE user=?',(target['id'],)).fetchone()['enabled'])}
        username=body.get('username','').strip(); name=body.get('name','').strip(); role=body.get('role'); password=body.get('password')
        if not username or not name or role not in ('administrator','teacher','student') or not isinstance(password,str) or len(password)<8: raise ValueError('账号、姓名、角色及至少八位初始密码必填。')
        salt=secrets.token_bytes(16); digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,240000)
        uid=_id('U'); conn.execute('INSERT INTO users(id,username,name,role,salt,pw) VALUES(?,?,?,?,?,?)',(uid,username,name,role,salt,digest))
        conn.execute('INSERT INTO v2_user_status VALUES(?,?,?)',(uid,1,now))
        conn.execute('INSERT INTO v2_admin_audit VALUES(?,?,?,?,?,?)',(_id('AUD'),user['id'],'user_create',uid,_dump({'username':username,'role':role}),now))
        return {'id':uid,'username':username,'name':name,'role':role}
    if op[0]=='admin' and len(op)==2 and op[1]=='audit' and method=='GET':
        if user['role']!='administrator': raise PermissionError('仅管理员可查看管理审计。')
        return [dict(r,details=json.loads(r['details'])) for r in conn.execute('SELECT * FROM v2_admin_audit ORDER BY created DESC LIMIT 200')]
    if op[0]=='admin' and len(op)>1 and op[1]=='assignments':
        if user['role']!='administrator': raise PermissionError('仅管理员可管理师生与活动关联。')
        if method=='GET':
            return [dict(activity=r['activity'],title=r['title'],teacher=r['teacher'],teacher_name=r['teacher_name'],students=[dict(id=x['id'],name=x['name']) for x in conn.execute('SELECT u.id,u.name FROM v2_activity_students a JOIN users u ON u.id=a.student WHERE a.activity=? ORDER BY u.name',(r['activity'],))]) for r in conn.execute('SELECT a.id activity,a.title,a.teacher,u.name teacher_name FROM activities a JOIN users u ON u.id=a.teacher ORDER BY a.title')]
        aid=body.get('activity_id',''); teacher=conn.execute("SELECT id FROM users WHERE id=? AND role='teacher'",(body.get('teacher_id'),)).fetchone()
        students=body.get('student_ids')
        if not conn.execute('SELECT 1 FROM activities WHERE id=?',(aid,)).fetchone() or not teacher: raise ValueError('活动或负责教师无效。')
        if not isinstance(students,list) or any(not isinstance(s,str) for s in students): raise ValueError('学生名单无效。')
        valid={r['id'] for r in conn.execute("SELECT id FROM users WHERE role='student' AND id IN (%s)" % (','.join('?' for _ in students) or "''"),students)}
        if valid!=set(students): raise ValueError('学生名单包含不存在或非学生账户。')
        conn.execute('UPDATE activities SET teacher=? WHERE id=?',(teacher['id'],aid))
        conn.execute("UPDATE v2_skills SET owner=? WHERE activity=? AND id LIKE 'seed-%'",(teacher['id'],aid))
        conn.execute("UPDATE v2_rubrics SET owner=? WHERE activity=? AND id LIKE 'seed-rubric-%'",(teacher['id'],aid))
        conn.execute('DELETE FROM v2_activity_students WHERE activity=?',(aid,))
        for sid in dict.fromkeys(students):
            conn.execute('INSERT INTO v2_activity_students VALUES(?,?,?)',(aid,sid,now))
            if not conn.execute('SELECT 1 FROM projects WHERE activity=? AND student=?',(aid,sid)).fetchone():
                pid=_id('P'); fields=[]
                for title,goal,output,items in workflow.TASKS: fields.append(dict(title=title,goal=goal,output=output,fields=[dict(key=k,label=l) for k,l in items],data={},status='pending'))
                fields[0]['status']='active'
                card=dict(id=pid,activity_id=aid,student_id=sid,student_name=conn.execute('SELECT name FROM users WHERE id=?',(sid,)).fetchone()['name'],title='正在探索的方向',workflow_version='tanyue-v1',current_step=1,status='active',version=1,next_action=workflow.NEXT[0],steps=fields,review=None,files=[],comments=[],history=[])
                conn.execute('INSERT INTO projects VALUES(?,?,?,?)',(pid,aid,sid,_dump(card)))
        migrate(conn)
        conn.execute('INSERT INTO v2_admin_audit VALUES(?,?,?,?,?,?)',(_id('AUD'),user['id'],'activity_assignment',aid,_dump({'teacher':teacher['id'],'students':list(dict.fromkeys(students))}),now))
        return {'activity_id':aid,'teacher_id':teacher['id'],'student_ids':list(dict.fromkeys(students))}
    return None
