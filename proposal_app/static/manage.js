const root=document.querySelector('#app'),note=document.querySelector('#notice'),who=document.querySelector('#who');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api=async(path,body)=>{const r=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json'},credentials:'same-origin',body:body===undefined?undefined:JSON.stringify(body)}),d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||`请求失败 ${r.status}`);return d};
const field=(name,label,value='',type='text',required=true)=>`<label>${label}<input name="${name}" type="${type}" value="${esc(value)}" ${required?'required':''}></label>`;
const area=(name,label,value='',required=true)=>`<label>${label}<textarea name="${name}" ${required?'required':''}>${esc(value)}</textarea></label>`;
const form=(title,fields,submit,label='保存',extra='')=>`<section><h2>${title}</h2><form data-submit="${submit}" ${extra}>${fields}<button class="btn-primary">${label}</button></form></section>`;
const STATUS_MAP={
  ACTIVE:['active','活跃'],ARCHIVED:['archived','已存档'],
  PENDING:['pending','待审阅'],APPROVED:['approved','已批准'],REJECTED:['rejected','已驳回'],
  COMPLETE:['approved','已完成'],FAILED:['rejected','失败'],
  IN_PROGRESS:['active','进行中'],NOT_STARTED:['','未开始'],LOCKED:['','未解锁'],
  STAGE_ADVANCE:['review','申请阶段审批'],STAGE_ROLLBACK:['warning','申请回退'],
  student:['info','学生'],teacher:['review','教师'],administrator:['warning','管理员'],
};
function badge(raw,overrideLabel=''){
  const key=String(raw??'').trim();
  const [cls,label]=STATUS_MAP[key]||['',key];
  return `<span class="status ${cls}">${esc(overrideLabel||label)}</span>`;
}
let user,home,project,ctx,branch;
async function start(){try{const me=await api('me');if(me.demo)document.querySelector('h1').textContent+=' · 合成演示';user=me.user;if(!user)return login();who.textContent=`${user.name} · ${STATUS_MAP[user.role]?.[1]||user.role}`;home=await api('home');await render()}catch(e){note.textContent=e.message;login()}}
function login(){root.innerHTML=form('登录',field('username','账号')+field('password','密码','','password'),'login','登录')}
async function render(){if(user.role==='administrator')return admin();if(user.role==='teacher')return teacher();return student()}
function agentBanner(role,connected=false){
  if(role==='teacher')return '<section class="sub-card tone-purple"><strong>教师工作台</strong><p>核对活动阶段和工作簿，选择学生后查看申请与成果。驳回时请写明理由和修改建议。</p><a href="/">发布活动或查看学生项目</a></section>';
  if(role==='administrator')return '<section><strong>配置教学关系</strong><p>先创建教师和学生账号，教师发布活动后再分配成员。</p></section>';
  if(connected)return '<a class="site-back" href="/agent-connections.html">管理科研助理</a>';
  return '<section class="sub-card tone-purple"><div class="card-head"><strong>从当前任务开始</strong><a class="btn-secondary" href="/agent-connections.html">连接或检查 Codex</a></div><p>先看阶段要求，记录自己的观察和选择。需要讨论时连接科研助理。确认准备好后，由你提交申请。</p></section>';
}
async function showSubmission(details){
  if(!details.open || details.dataset.loaded)return;
  const out=details.querySelector('pre');
  out.textContent='正在读取提交版本…';
  try{
    const rows=await api('v2/branches/'+encodeURIComponent(details.dataset.branchId)+'/worksheets/'+encodeURIComponent(details.dataset.sheetId)+'/history');
    const saved=rows.find(x=>String(x.revision)===details.dataset.version);
    if(!saved)throw Error();
    out.textContent=(saved.actor_type==='agent'?'助理修订':'用户修订')+' · '+saved.created+'\n'+JSON.stringify(saved.data,null,2);
    details.dataset.loaded='1';
  }catch{out.textContent='无法核实该次提交的成果，请收起后重试。'}
}
function submission(r){
  const snap=JSON.parse(r.snapshot);
  const title=snap.name||'申请记录';
  return `<h3>${esc(title)}</h3><p>${esc(snap.requirements)}</p>
    <p>${esc(r.reflection||r.reason)}</p>
    ${(snap.worksheets||[]).map(w=>`<details data-sheet-id="${esc(w.id)}" data-version="${esc(w.revision)}" data-branch-id="${esc(r.branch)}"><summary>提交时的工作簿 · 修订 ${esc(w.revision)}</summary><pre></pre></details>`).join('')}
    ${r.decision_reason?`<p>${r.decided_by==='system'?'系统退回':'决定理由'} · ${esc(r.decision_reason)}</p><p>改进建议 · ${esc(r.improvement)}</p>`:''}`;
}
async function admin(){
  const [users,rows]=await Promise.all([api('v2/admin/users'),api('v2/admin/assignments')]);
  root.innerHTML=agentBanner('administrator')+`<h2>账户管理</h2><div class="row">${users.map(u=>`
    <article>
      <div class="card-head"><strong>${esc(u.name)} <span class="quiet">(${esc(u.username)})</span></strong><div class="action-row" style="margin:0">${badge(u.role)}<span class="status ${u.enabled?'enabled':'disabled'}">${u.enabled?'启用':'停用'}</span></div></div>
      <form data-submit="user-state" data-id="${esc(u.id)}">
        <label>角色<select name="role">${['student','teacher','administrator'].map(role=>`<option value="${role}" ${u.role===role?'selected':''}>${STATUS_MAP[role]?.[1]||role}</option>`).join('')}</select></label>
        <label>启用<select name="enabled"><option value="${u.enabled?'true':'false'}">当前：${u.enabled?'启用':'停用'}</option><option value="${u.enabled?'false':'true'}">切换状态</option></select></label>
        ${field('password','重置密码','','password',false)}
        <button class="btn-secondary">更新</button>
      </form>
    </article>`).join('')}</div>`
    +form('创建账户',field('username','账号')+field('name','姓名')+`<label>角色<select name="role"><option value="student">学生</option><option value="teacher">教师</option><option value="administrator">管理员</option></select></label>`+field('password','初始密码','','password'),'user')
    +`<h2>师生与活动关联</h2>${rows.map(a=>`<article><div class="card-head"><strong>${esc(a.title)}</strong>${badge('teacher',a.teacher_name)}</div><p>参与学生：${a.students.map(s=>esc(s.name)).join('、')||'尚无学生'}</p></article>`).join('')}`
    +(rows.length?form('配置活动人员',`<label>活动<select name="activity_id">${rows.map(a=>`<option value="${esc(a.activity)}">${esc(a.title)}</option>`).join('')}</select></label><label>教师<select name="teacher_id">${users.filter(u=>u.role==='teacher'&&u.enabled).map(u=>`<option value="${esc(u.id)}">${esc(u.name)}</option>`).join('')}</select></label>${field('student_ids','学生 ID，逗号分隔')}`,'assignment'):'<p>当前没有活动可配置。</p>');
}
async function teacher(){
  const acts=home.activities||[],projects=home.projects||[];
  const banner=agentBanner('teacher');
  if(!acts.length||!projects.length){root.innerHTML=banner+'<section><p>当前教师没有负责的活动或项目。</p></section>';return}
  root.innerHTML=banner+`<section><div class="row"><label>教学活动<select id="activity">${acts.map(a=>`<option value="${esc(a.id)}">${esc(a.title)}</option>`).join('')}</select></label><label>学生项目<select id="project">${projects.map(p=>`<option value="${esc(p.id)}">${esc(p.student_name)} · ${esc(p.title)}</option>`).join('')}</select></label></div></section><nav>${[['stage','阶段'],['review','审批'],['worksheet','Worksheet'],['skill','Skill'],['rubric','量规'],['feedback','反馈'],['analysis','学习分析'],['history','对话历史']].map(([k,v])=>`<button data-tab="${k}">${v}</button>`).join('')}</nav><div id="panel"></div>`;
  const pick=document.querySelector('#project'),activity=document.querySelector('#activity');
  pick.onchange=()=>{
    activity.value=projects.find(x=>x.id===pick.value).activity_id;
    teacherTab(document.querySelector('[data-tab].active')?.dataset.tab||'stage');
  };
  pick.value=projects.find(x=>x.activity_id===activity.value)?.id||pick.value;
  document.querySelector('#activity').onchange=()=>{document.querySelector('#project').value=(home.projects||[]).find(x=>x.activity_id===document.querySelector('#activity').value)?.id||document.querySelector('#project').value;teacherTab(document.querySelector('[data-tab].active')?.dataset.tab||'stage')};
  document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-tab]').forEach(x=>x.classList.toggle('active',x===b));teacherTab(b.dataset.tab)});
  await teacherTab('stage');
}
async function teacherTab(tab){
  const acts=home.activities||[],projects=home.projects||[],aid=document.querySelector('#activity').value,pid=document.querySelector('#project').value,p=document.querySelector('#panel');
  try{
    if(tab==='stage'){
      const rows=await api(`v2/activities/${encodeURIComponent(aid)}/stages`);
      p.innerHTML=rows.map(s=>`<article><div class="card-head"><strong>${s.position+1}. ${esc(s.name)} <span class="quiet">v${s.version}</span></strong><span class="status ${s.enabled?'enabled':'disabled'}">${s.enabled?'启用':'停用'}</span></div><p>${esc(s.description)}</p><div class="action-row"><button class="btn-secondary" data-edit-stage="${esc(s.id)}">编辑</button></div></article>`).join('')
        +form('新增阶段',field('name','阶段名称')+field('position','排序（从 0 开始）',String(rows.length),'number')+area('description','教学说明')+area('requirements','教学要求')+`<label>状态<select name="enabled"><option value="true">启用</option><option value="false">停用</option></select></label>`,'stage');
      p.querySelectorAll('[data-edit-stage]').forEach(b=>b.onclick=()=>editStage(b.dataset.editStage,rows));
    }
    else if(tab==='history'){
      const rows=await api(`projects/${encodeURIComponent(pid)}/discussions`);
      p.innerHTML=rows.conversations.map(c=>`<article><div class="card-head"><strong>${esc(c.title||c.thread_id)}</strong><span class="status info">${c.messages.length} 条消息</span></div><p class="quiet">${esc(c.branch_id||'旧版未归属')} · ${esc(c.stage_instance_id||'阶段未归属')}</p><details class="fold-raw"><summary>查看已授权同步消息</summary><div>${c.messages.map(m=>`<div class="sub-card"><div class="card-head"><strong>${esc(m.role)}</strong><span class="quiet">${esc(m.time)}</span></div><p style="margin:0;white-space:pre-wrap">${esc(m.text)}</p></div>`).join('')}</div></details></article>`).join('')||'<section><p class="quiet">暂无已登记的教学对话。</p></section>';
    }
    else if(tab==='review'){
      const rows=(await api('v2/review-requests')).filter(r=>r.project===pid);
      p.innerHTML=rows.length?rows.map(r=>`<article><div class="card-head"><div class="action-row" style="margin:0">${badge(r.kind)}${badge(r.status)}</div><span class="quiet">${esc(projects.find(x=>x.id===pid)?.student_name)} · ${esc(r.created)}</span></div>${submission(r)}<details class="fold-raw"><summary>查看申请快照</summary><pre>${esc(JSON.stringify(JSON.parse(r.snapshot),null,2))}</pre></details>${r.status==='PENDING'?`<form data-submit="decision" data-id="${esc(r.id)}"><label>决定<select name="decision"><option value="APPROVED">批准</option><option value="REJECTED">驳回</option></select></label>${field('reason','决定理由','','text',false)}${area('improvement','反馈或改进建议')}<button class="btn-primary">提交决定</button></form>`:''}</article>`).join(''):'<section><p class="quiet">目前没有待处理或历史审批申请。</p></section>';
      for(const el of p.querySelectorAll('[data-sheet-id]'))el.ontoggle=()=>showSubmission(el);
      for(const f of p.querySelectorAll('[data-submit=decision]')){const toggle=()=>{const rejected=f.elements.decision.value==='REJECTED';f.elements.reason.required=rejected;f.elements.improvement.required=rejected};f.elements.decision.onchange=toggle;toggle();f.onsubmit=async e=>{e.preventDefault();try{await api(`v2/review-requests/${encodeURIComponent(f.dataset.id)}`,Object.fromEntries(new FormData(f)));note.textContent='审查决定已保存。';await render()}catch(err){note.textContent=err.message}};}
    }
    else if(tab==='worksheet'){
      const [stages,templates]=await Promise.all([api(`v2/activities/${encodeURIComponent(aid)}/stages`),api(`v2/worksheet-templates?activity_id=${encodeURIComponent(aid)}`)]);
      p.innerHTML=`<h2>已有模板</h2>${templates.map(t=>`<article><div class="card-head"><strong>${esc(t.name)} <span class="quiet">v${t.version}</span></strong><span class="status info">${t.stage_ids?.length||0} 个阶段</span></div><p>${esc(t.description)}</p><div class="action-row"><button class="btn-secondary" data-edit-template="${esc(t.id)}">编辑</button></div></article>`).join('')}`
        +form('创建 Worksheet 模板',field('name','模板名称')+field('description','用途说明')+`<label>字段 Schema（受限 JSON）<textarea name="schema" required>${esc(JSON.stringify({fields:[{id:'observation',label:'观察记录',type:'long_text',required:true}]},null,2))}</textarea></label><label>关联阶段<select name="stage_ids" multiple>${stages.map(s=>`<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('')}</select></label>`,'template');
      p.querySelectorAll('[data-edit-template]').forEach(b=>b.onclick=()=>editTemplate(b.dataset.editTemplate,templates));
    }
    else if(tab==='skill'){
      const skills=await api('v2/skills');
      p.innerHTML=`<h2>教学 Skills</h2>${skills.map(s=>`<article><div class="card-head"><strong>${esc(s.name)} <span class="quiet">v${s.version}</span></strong></div><p>${esc(s.description)}</p><div class="action-row"><button class="btn-secondary" data-edit-skill="${esc(s.id)}">编辑</button><button class="btn-secondary" data-skill-history="${esc(s.id)}">版本历史</button></div><pre id="hist-${esc(s.id)}" hidden></pre></article>`).join('')}`
        +form('新增教学 Skill',field('name','Skill 名称')+field('description','简介')+area('content','SKILL.md 内容')+`<label>参考资料 JSON<textarea name="references">[]</textarea></label><label>关联阶段 ID（逗号分隔，空白表示全局）<input name="stage_ids"></label>`,'skill');
      p.querySelectorAll('[data-edit-skill]').forEach(b=>b.onclick=()=>editSkill(b.dataset.editSkill));
      p.querySelectorAll('[data-skill-history]').forEach(b=>b.onclick=async()=>{const el=document.querySelector('#hist-'+CSS.escape(b.dataset.skillHistory));const rows=await api(`v2/skills/${encodeURIComponent(b.dataset.skillHistory)}/versions`);el.hidden=false;el.textContent=JSON.stringify(rows,null,2)});
    }
    else if(tab==='rubric'){
      const rows=await api(`v2/activities/${encodeURIComponent(aid)}/rubrics`);
      p.innerHTML=`${rows.map(r=>`<article><div class="card-head"><strong>${esc(r.name)} <span class="quiet">v${r.version}</span></strong><span class="status info">${r.dimensions?.length||0} 个维度</span></div><details class="fold-raw"><summary>查看维度定义</summary><pre>${esc(JSON.stringify(r.dimensions,null,2))}</pre></details><div class="action-row"><button class="btn-secondary" data-edit-rubric="${esc(r.id)}">编辑</button></div></article>`).join('')}`
        +form('创建量规',field('name','量规名称')+area('dimensions','维度 JSON',JSON.stringify([{name:'学生自主性',levels:['待形成','有初步表现','能独立说明']},{name:'认知复杂性',levels:['待形成','有初步表现','能独立说明']},{name:'文献调研与使用',levels:['待形成','有初步表现','能独立说明']},{name:'理论和方法迁移',levels:['待形成','有初步表现','能独立说明']}],null,2)),'rubric');
      p.querySelectorAll('[data-edit-rubric]').forEach(b=>b.onclick=()=>{const r=rows.find(x=>x.id===b.dataset.editRubric),f=p.querySelector('[data-submit=rubric]');f.elements.name.value=r.name;f.elements.dimensions.value=JSON.stringify(r.dimensions,null,2);f.dataset.id=r.id;f.dataset.version=r.version;f.querySelector('button').textContent='保存新版本'});
    }
    else if(tab==='feedback'){
      const c=await api(`v2/projects/${encodeURIComponent(pid)}/context`),b=c.branches.find(x=>x.status==='ACTIVE')||c.branches[0];
      if(!b){p.innerHTML='<section><p class="quiet">暂无研究分支。</p></section>';return}
      const rows=await api(`v2/feedback?branch_id=${encodeURIComponent(b.id)}`);
      p.innerHTML=`<h2>${esc(b.name)} · 教师反馈</h2>${rows.map(f=>`<article><p style="margin:0 0 8px;color:var(--ink)">${esc(f.content)}</p><small class="quiet">${esc(f.created)}</small></article>`).join('')||'<section><p class="quiet">暂无反馈记录。</p></section>'}`
        +form('新增反馈',field('branch_id','分支',b.id)+field('target_ref','关联目标','branch')+area('content','反馈内容'),'feedback');
    }
    else if(tab==='analysis'){
      const c=await api(`v2/projects/${encodeURIComponent(pid)}/context`),act=acts.find(a=>a.id===projects.find(x=>x.id===pid)?.activity_id)||acts[0],rubrics=await api(`v2/activities/${encodeURIComponent(act.id)}/rubrics`),reports=await api(`v2/learning-analyses?project_id=${encodeURIComponent(pid)}`);
      p.innerHTML=`${reports.map(r=>`<article><div class="card-head"><strong>分析报告 <span class="quiet">${esc(r.created)}</span></strong>${badge(r.status)}</div><p>量规 v${r.rubric_version} · ${r.evidence_refs.length} 条证据</p><details class="fold-raw"><summary>查看分析详情</summary><pre>${esc(JSON.stringify(r.result,null,2))}</pre></details></article>`).join('')}`
        +form('按需生成学习过程分析',`<label>分支<select name="branch_id">${c.branches.map(b=>`<option value="${esc(b.id)}">${esc(b.name)} · ${STATUS_MAP[b.status]?.[1]||esc(b.status)}</option>`).join('')}</select></label><label>量规<select name="rubric_id">${rubrics.map(r=>`<option value="${esc(r.id)}">${esc(r.name)} · v${r.version}</option>`).join('')}</select></label>${field('from_date','开始日期（可选）','','date',false)}${field('to_date','结束日期（可选）','','date',false)}<label>阶段范围<select name="stage_ids" multiple>${c.branches.flatMap(b=>b.stages).filter((s,i,a)=>a.findIndex(x=>x.stage===s.stage)===i).map(s=>`<option value="${esc(s.stage)}">${esc(s.definition.name)}</option>`).join('')}</select></label>`,'analysis','生成分析');
    }
  }catch(e){p.innerHTML=`<section><p class="error">${esc(e.message)}</p></section>`}
}
async function editStage(id,rows){const s=rows.find(x=>x.id===id),f=document.querySelector('[data-submit=stage]');f.elements.name.value=s.name;f.elements.position.value=s.position;f.elements.description.value=s.description;f.elements.requirements.value=s.requirements;f.elements.enabled.value=String(!!s.enabled);f.dataset.id=s.id;f.dataset.version=s.version;f.querySelector('button').textContent='保存新版本';f.scrollIntoView({behavior:'smooth',block:'nearest'})}
async function editTemplate(id,rows){const t=rows.find(x=>x.id===id),f=document.querySelector('[data-submit=template]');f.elements.name.value=t.name;f.elements.description.value=t.description;f.elements.schema.value=JSON.stringify(t.schema,null,2);Array.from(f.elements.stage_ids.options).forEach(o=>o.selected=(t.stage_ids||[]).includes(o.value));f.dataset.id=t.id;f.dataset.version=t.version;f.querySelector('button').textContent='保存新版本';f.scrollIntoView({behavior:'smooth',block:'nearest'})}
async function editSkill(id){const s=await api(`v2/skills/${encodeURIComponent(id)}`),f=document.querySelector('[data-submit=skill]');f.elements.name.value=s.name;f.elements.description.value=s.description;f.elements.content.value=s.content;f.elements.references.value=JSON.stringify(s.references||[],null,2);f.elements.stage_ids.value=s.stage_ids?.join(',')||'';f.dataset.id=s.id;f.dataset.version=s.version;f.querySelector('button').textContent='保存新版本';f.scrollIntoView({behavior:'smooth',block:'nearest'})}
async function student(){
  const projects=home.projects||[];
  const agents=await api('agents').catch(()=>[]);
  const banner=agentBanner('student',agents.some(a=>!a.revoked&&a.verified_at&&a.scopes.includes('research:read')));
  if(!projects.length){root.innerHTML=banner+'<section><p>当前账号没有已关联的研究项目。</p></section>';return}
  root.innerHTML=banner+`<section><label>研究项目<select id="project">${projects.map(p=>`<option value="${esc(p.id)}">${esc(p.title||p.id)}</option>`).join('')}</select></label></section><div id="student-work"></div>`;
  document.querySelector('#project').onchange=loadStudent;await loadStudent();
}
async function loadStudent(){
  project=document.querySelector('#project').value;ctx=await api(`v2/projects/${encodeURIComponent(project)}/context`);
  const box=document.querySelector('#student-work');
  box.innerHTML=ctx.branches.map(b=>`
    <section>
      <div class="card-head"><h2>${esc(b.name)}</h2>${badge(b.status)}</div>
      <div class="action-row" style="margin-top:0;margin-bottom:12px">
        ${b.status==='ACTIVE'?`<button class="btn-primary" data-coach="${esc(b.id)}">在 Codex 中继续</button>`:''}
        <button class="btn-secondary" data-branch="${esc(b.id)}">查看此分支</button>
        ${b.status==='ARCHIVED'?`<button class="btn-secondary" data-history="${esc(b.id)}">查看分支研究历史</button>`:''}
      </div>
      <div class="stage-pills">${b.stages.filter(s=>s.id||s.definition.enabled!==false).map(s=>{
        const isCurrent=s.stage===b.current_stage;
        const isDone=s.status==='APPROVED'||s.status==='COMPLETE';
        const pillCls=isDone?'is-done':isCurrent?'is-active':'';
        return `<div class="stage-pill ${pillCls}">
          <div class="stage-pill-title">${esc(s.position+1)}. ${esc(s.definition.name)}</div>
          ${isCurrent&&s.definition.requirements!==s.definition.description?`<p>要求 · ${esc(s.definition.requirements)}</p>`:''}
          <div>${badge(s.status)}${s.legacy_state?' <span class="quiet">· 旧版未验证</span>':''}</div>
          ${s.definition.description?`<p class="stage-pill-desc">${esc(s.definition.description)}</p>`:''}
        </div>`;
      }).join('')}</div>
      <details class="fold-raw" ${b.requests[0]?.status==='REJECTED'?'open':''}><summary>申请与审查历史 (${b.requests.length})</summary><div>${b.requests.map(r=>`<div class="sub-card"><div class="card-head"><div class="action-row" style="margin:0">${badge(r.kind)}${badge(r.status)}</div><span class="quiet">${esc(r.created)}</span></div><p style="margin:6px 0 0">${esc(r.reflection||r.reason)}</p>${r.decision_reason?`<p class="quiet" style="margin:6px 0 0">${esc(r.decision_reason)} · ${esc(r.improvement||'')}</p>`:''}</div>`).join('')||'<p class="quiet">暂无记录。</p>'}</div></details>
    </section>`).join('')
    +`<section>
      <h2>阶段或分支申请</h2>
      <label>活动分支<select id="branch">${ctx.branches.filter(b=>b.status==='ACTIVE').map(b=>`<option value="${esc(b.id)}">${esc(b.name)}</option>`).join('')}</select></label>
      <div class="row" style="margin-top:14px">
        <div class="sub-card">
          <h3 style="margin:0 0 10px">阶段审批 / 回退</h3>
          <form data-submit="request">
            <label>申请类型<select name="kind"><option value="STAGE_ADVANCE">申请阶段审批</option><option value="STAGE_ROLLBACK">申请回退</option></select></label>
            <label>回退目标阶段<select name="target_stage">${(ctx.active_branch?.stages||[]).map(s=>`<option value="${esc(s.stage)}">${esc(s.definition.name)}</option>`).join('')}</select></label>
            ${area('reflection','阶段反思','',false)}
            ${field('reason','回退理由','','text',false)}
            <button class="btn-primary">提交给负责教师</button>
          </form>
        </div>
        <div class="sub-card">
          <h3 style="margin:0 0 10px">新研究分支</h3>
          <form data-submit="fork">
            <label>新分支起始阶段<select name="stage_id">${(ctx.active_branch?.stages||[]).map(s=>`<option value="${esc(s.stage)}">${esc(s.definition.name)}</option>`).join('')}</select></label>
            ${area('reason','新增分支理由')}
            <button class="btn-secondary">申请新分支</button>
          </form>
        </div>
      </div>
    </section><div id="sheet-area"></div>`;
  branch=ctx.active_branch?.id;
  const requestForm=box.querySelector('[data-submit=request]'),requestKind=requestForm.elements.kind;
  const updateRequestFields=()=>{requestForm.elements.reflection.required=requestKind.value==='STAGE_ADVANCE';requestForm.elements.reason.required=requestKind.value==='STAGE_ROLLBACK'};
  requestKind.onchange=updateRequestFields;updateRequestFields();
  const updateBranch=()=>{const selected=ctx.branches.find(b=>b.id===branch),position=selected?.stages.find(x=>x.stage===selected.current_stage)?.position??0;requestForm.elements.target_stage.innerHTML=(selected?.stages||[]).filter(s=>s.position<position).map(s=>`<option value="${esc(s.stage)}">${esc(s.definition.name)}</option>`).join('')};
  updateBranch();
  document.querySelector('#branch').onchange=e=>{branch=e.target.value;updateBranch();loadWorksheets()};
  box.querySelector('[data-submit=request]').onsubmit=async e=>{e.preventDefault();try{const data=Object.fromEntries(new FormData(e.target));data.branch_id=document.querySelector('#branch').value;if(data.kind==='STAGE_ADVANCE')data.target_stage='';await api(`v2/projects/${encodeURIComponent(project)}/requests`,data);note.textContent='申请已提交，等待教师审查。';await loadStudent()}catch(err){note.textContent=err.message}};
  box.querySelector('[data-submit=fork]').onsubmit=async e=>{e.preventDefault();try{await api(`v2/projects/${encodeURIComponent(project)}/branches`,{...Object.fromEntries(new FormData(e.target)),source_branch:document.querySelector('#branch').value});note.textContent='新分支申请已提交。';await loadStudent()}catch(err){note.textContent=err.message}};
  box.querySelectorAll('[data-branch]').forEach(b=>b.onclick=()=>{document.querySelector('#branch').value=b.dataset.branch;branch=b.dataset.branch;loadWorksheets()});
  box.querySelectorAll('[data-history]').forEach(b=>b.onclick=async()=>{try{const card=await api(`projects/${encodeURIComponent(project)}?branch_id=${encodeURIComponent(b.dataset.history)}`);const panel=document.querySelector('#sheet-area');panel.innerHTML=`<section><h2>已存档分支 · 只读研究历史</h2><pre>${esc(JSON.stringify({objects:card.research?.objects||[],links:card.research?.links||[],deliverables:card.research?.deliverables||[],events:card.research?.events||[]},null,2))}</pre></section>`}catch(err){note.textContent=err.message}});
  box.querySelectorAll('[data-coach]').forEach(b=>b.onclick=async()=>{const instruction=`${location.origin}/agent.md\n\n请连接我的研究项目：${project}，分支：${b.dataset.coach}。先读取当前上下文并确认当前阶段；不要代替我提交正式申请或审批。`;try{await navigator.clipboard.writeText(instruction);note.textContent='已复制当前分支指令，请发给 Codex。已核验的助理可继续讨论。'}catch{note.textContent='请使用 Agent Connections 页面中的官方接入指令；当前项目编号：'+project+'，分支：'+b.dataset.coach}});
  if(branch)await loadWorksheets();
}
async function loadWorksheets(){
  const area=document.querySelector('#sheet-area');if(!area||!branch)return;
  const [templates,listed,feedback]=await Promise.all([api(`v2/branches/${encodeURIComponent(branch)}/templates`),api(`v2/branches/${encodeURIComponent(branch)}/worksheets`),api(`v2/feedback?branch_id=${encodeURIComponent(branch)}`)]);
  const sheets=await Promise.all(listed.map(async w=>({...w,revisions:await api(`v2/branches/${encodeURIComponent(branch)}/worksheets/${encodeURIComponent(w.id)}/history`)})));
  const b=ctx.branches.find(x=>x.id===branch),stage=b?.stages.find(s=>s.stage===b.current_stage);
  area.innerHTML=`<section><h2>研究工作簿 · ${esc(b?.name)}</h2>${feedback.length?`<h3>教师反馈</h3>${feedback.map(f=>`<div class="sub-card tone-yellow"><p style="margin:0">${esc(f.content)}</p></div>`).join('')}`:''}${sheets.map(w=>`<article><div class="card-head"><strong>${esc(w.template_name)} <span class="quiet">v${w.template_version}</span></strong><span class="status info">修订 ${w.revision}</span></div><pre>${esc(JSON.stringify(w.data,null,2))}</pre>${w.stage_instance===stage?.id&&b.status==='ACTIVE'?`<div class="action-row"><button class="btn-secondary" data-edit-sheet="${esc(w.id)}">编辑当前 Worksheet</button></div>`:''}<details class="fold-raw"><summary>修订历史 (${w.revisions.length})</summary><pre>${esc(JSON.stringify(w.revisions,null,2))}</pre></details></article>`).join('')}${templates.map(t=>sheetForm(t,stage?.id)).join('')}</section>`;
  area.querySelectorAll('[data-edit-sheet]').forEach(btn=>editSheet(btn.dataset.editSheet,sheets,templates,stage?.id));bindSheets(area,templates,stage?.id);
}
function sheetForm(t,stageId,w=null){const data=w?.data||{},schema=t.schema||{fields:[]};return `<form class="sub-card" data-sheet="${esc(t.id)}" data-schema="${esc(JSON.stringify(schema))}" ${w?`data-wid="${esc(w.id)}" data-revision="${w.revision}"`:''}><h3>${w?'编辑':'新建'} ${esc(t.name)}</h3>${schema.fields.map(f=>{const v=data[f.id],required=f.required?'required':'';if(f.type==='long_text')return `<label>${esc(f.label)}<textarea name="${esc(f.id)}" ${required}>${esc(v||'')}</textarea></label>`;if(f.type==='boolean')return `<label><input name="${esc(f.id)}" type="checkbox" ${v?'checked':''}> ${esc(f.label)}</label>`;if(f.type==='single_choice')return `<label>${esc(f.label)}<select name="${esc(f.id)}" ${required}><option value="">选择…</option>${(f.options||[]).map(o=>`<option ${o===v?'selected':''}>${esc(o)}</option>`).join('')}</select></label>`;if(f.type==='multi_choice'||f.type==='table')return `<label>${esc(f.label)} · JSON<textarea name="${esc(f.id)}">${esc(JSON.stringify(v||[]))}</textarea></label>`;return `<label>${esc(f.label)}<input name="${esc(f.id)}" ${required} ${f.type==='number'?'type="number"':f.type==='date'?'type="date"':f.type==='url'?'type="url"':''} value="${esc(v??'')}"></label>`}).join('')}<button class="btn-primary">保存 Worksheet</button></form>`}
async function editSheet(id,sheets,templates,stageId){const w=sheets.find(x=>x.id===id),t={id:w.template,name:w.template_name,schema:w.schema};const box=document.querySelector('#sheet-area');box.insertAdjacentHTML('beforeend',sheetForm(t,stageId,w));bindSheets(box,templates,stageId)}
function bindSheets(box,templates,stageId){box.querySelectorAll('[data-sheet]').forEach(f=>f.onsubmit=async e=>{e.preventDefault();try{const schema=JSON.parse(f.dataset.schema),raw=Object.fromEntries(new FormData(f)),data={};for(const x of schema.fields){const v=raw[x.id];if(x.type==='boolean')data[x.id]=f.elements[x.id].checked;else if(x.type==='number'&&v!=='')data[x.id]=Number(v);else if(v!==undefined&&v!==''){data[x.id]=['multi_choice','table'].includes(x.type)?JSON.parse(v):v}}const payload={stage_instance_id:stageId,template_id:f.dataset.sheet,data,request_id:crypto.randomUUID()};if(f.dataset.wid){payload.worksheet_id=f.dataset.wid;payload.expected_revision=Number(f.dataset.revision)}await api(`v2/branches/${encodeURIComponent(branch)}/worksheets`,payload);note.textContent='Worksheet 已保存。';await loadWorksheets()}catch(err){note.textContent=err.message}})}
document.addEventListener('submit',async e=>{const f=e.target,kind=f.dataset.submit;if(!kind)return;if(['request','fork','decision'].includes(kind))return;e.preventDefault();try{const d=Object.fromEntries(new FormData(f));if(kind==='login'){const r=await api('login',d);user=r.user;who.textContent=`${user.name} · ${STATUS_MAP[user.role]?.[1]||user.role}`;home=await api('home');return render()}if(kind==='user')await api('v2/admin/users',d);if(kind==='user-state'){const v=d.enabled==='true';await api(`v2/admin/users/${encodeURIComponent(f.dataset.id)}`,{enabled:v,role:d.role,...(d.password?{password:d.password}:{})})}if(kind==='assignment'){d.student_ids=d.student_ids.split(',').map(x=>x.trim()).filter(Boolean);await api('v2/admin/assignments',d)}if(kind==='stage'){d.activity_id=document.querySelector('#activity').value;d.position=Number(d.position);d.enabled=['true','1'].includes(d.enabled);if(f.dataset.id){d.id=f.dataset.id;d.version=Number(f.dataset.version)}await api(`v2/activities/${encodeURIComponent(d.activity_id)}/stages${d.id?'/'+encodeURIComponent(d.id):''}`,d)}if(kind==='template'){d.activity_id=document.querySelector('#activity').value;d.schema=JSON.parse(d.schema);d.stage_ids=Array.from(f.elements.stage_ids.selectedOptions,x=>x.value);d.ui_schema={};if(f.dataset.id){d.id=f.dataset.id;d.version=Number(f.dataset.version)}await api('v2/worksheet-templates',d)}if(kind==='skill'){d.activity_id=document.querySelector('#activity').value;d.references=JSON.parse(d.references||'[]');d.stage_ids=d.stage_ids.split(',').map(x=>x.trim()).filter(Boolean);if(f.dataset.id){d.id=f.dataset.id;d.version=Number(f.dataset.version)}await api('v2/skills',d)}if(kind==='rubric'){d.dimensions=JSON.parse(d.dimensions);if(f.dataset.id){d.id=f.dataset.id;d.version=Number(f.dataset.version)}await api(`v2/activities/${encodeURIComponent(document.querySelector('#activity').value)}/rubrics`,d)}if(kind==='feedback')await api('v2/feedback',d);if(kind==='analysis'){d.project_id=document.querySelector('#project').value;d.stage_ids=Array.from(f.elements.stage_ids.selectedOptions,x=>x.value);const out=await api('v2/learning-analyses',d);note.textContent=out.status==='COMPLETE'?'分析报告已生成。':out.error}if(kind==='decision'){await api(`v2/review-requests/${encodeURIComponent(f.dataset.id)}`,d)}note.textContent=note.textContent||'已保存。';await render()}catch(err){note.textContent=err.message}});
start();
