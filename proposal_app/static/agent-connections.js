const $=s=>document.querySelector(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api=async(path,body)=>{const r=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',credentials:'same-origin',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)}),d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||`请求失败 ${r.status}`);return d};
let projects=[];
function setStatus(msg,state=''){const el=$('#status');el.textContent=msg||'';if(state)el.dataset.state=state;else delete el.dataset.state;}
let loading=false, signature='', message='';
const label=CodexStart.label;
const usable=a=>!a.revoked && a.scopes.includes('research:read');
function guide(title,help,button='',go='进入教学工作台'){
  $('#state').textContent=title;
  $('#help').textContent=help;
  $('#go').textContent=go;
  $('#go').hidden=false;
  $('#launch').hidden=!button;
  $('#launch').textContent=button;
  $('#copy').disabled=!button;
}
async function load(quiet=false){
  if(loading)return;
  loading=true;
  $('#retry').disabled=true;
  try{
    const {user,demo}=await api('me');
    $('h1').textContent='与 AI 导师讨论'+(demo?' · 合成演示':'');
    if(user?.role!=='student'){
      signature='';
      $('#connections').hidden=true;
      $('#agents').replaceChildren();
      $('#request').replaceChildren();
      if(!user)guide('请先登录','请使用学校分配的学生账号。','','去登录');
      else if(user.role==='teacher')guide('教师工作台','无需学生授权。可直接查看学生成果与审批记录。','','进入教学管理');
      else guide('管理员工作台','请先设置教师、学生和活动关联。','','管理账号');
      return;
    }
    const [rows,home,health]=await Promise.all([api('agents'),api('home'),fetch('/readyz',{cache:'no-store'}).catch(()=>null)]);
    if(home.user.id!==user.id)throw Error();
    projects=home.projects||[];
    const state=CodexStart.status(rows);
    const key=JSON.stringify([user.id,rows.map(a=>[a.id,label(a),a.sync_count]),health?.ok,home.agent_origin,projects.length]);
    if(quiet && signature===key)return;
    const connected=state.startsWith('已连接');
    const reconnect=['授权已撤销','授权已过期','权限不足'].includes(state);
    try{
      message=CodexStart.instruction(home.agent_origin);
      if(!health?.ok)guide('连接服务暂时不可用','请稍后重新检查。你仍可在教学工作台查看成果。');
      else if(connected){
        guide(state, state.includes('只读')?'可继续讨论。如需保存草稿，请在 Codex 中重新授权写入。':
          projects.length?'发送预填消息，从工作台已保存的研究进度继续。':'暂时没有任务，请联系教师分配项目。','在 Codex 中继续 ↗');
        if(signature!==key)$('#request').replaceChildren();
      }else if(reconnect)guide(state,'请重新连接，已保存的研究成果会保留。','重新连接 Codex ↗');
      else guide(state,state==='尚未连接'?'发送预填消息，按提示确认授权，即可开始科研讨论。':'请回到 Codex 完成连接，然后在此重新检查。','在 Codex 中开始 ↗');
    }catch{
      guide('无法确认学校网址','请从学校提供的开题手记网址重新进入。');
    }
    $('#connections').hidden=!rows.length;
    signature=key;
    $('#agents').innerHTML=rows.length?rows.map(a=>`
      <article class="sub-card agent-card" data-agent="${esc(a.id)}">
        <div class="card-head">
          <strong>${esc(a.name)}</strong>
          <span class="status ${a.revoked?'revoked':usable(a)&&a.verified_at?'approved':'pending'}">${label(a)}</span>
        </div>
        <dl class="kv-list">
          <div><dt>连接时间</dt><dd>${new Date(a.created*1000).toLocaleString()}</dd></div>
          <div><dt>最近活动</dt><dd>${a.last_used?new Date(a.last_used*1000).toLocaleString():'尚未活动'}</dd></div>
          <div><dt>授权范围</dt><dd>${esc(a.scopes.join('、')||'当前无有效权限')}</dd></div>
        </dl>
        <div class="sync sync-box" aria-live="polite">${a.revoked?'已停用同步':'正在读取同步状态…'}</div>
        ${a.revoked?'':`<div class="action-row"><button type="button" class="btn-secondary" data-enable-sync="${esc(a.id)}">${a.sync_count?'重新设置 Codex 同步授权':'单独启用 Codex 对话同步'}</button><button type="button" class="btn-danger" data-revoke="${esc(a.id)}">撤销授权</button></div>`}
      </article>`).join(''):'<p class="hint">暂无授权。</p>';
    wire(rows);
    if($('#connections').open)refreshSync();
  }catch{
    signature='';
    $('#request').replaceChildren();
    $('#connections').hidden=true;
    $('#agents').replaceChildren();
    guide('暂时无法核验','请检查网络及登录状态，稍后点击“重新检查”。授权记录保留在服务器。');
  }finally{
    loading=false;
    $('#retry').disabled=false;
  }
}
function refreshSync(){
  for(const card of document.querySelectorAll('[data-agent]')){
    if(card.querySelector('[data-revoke]') && !card.querySelector('[data-hook-copy]'))renderSync({id:card.dataset.agent});
  }
}
$('#connections').ontoggle=()=>{if($('#connections').open)refreshSync()};
function hookInstructions(origin,token){
  const homeShell='${CODEX_HOME:-$HOME/.codex}',command=`python3 "${homeShell}/hooks/science-copy-sync/codex_sync_hook.py"`,hooks={hooks:{SessionStart:[{hooks:[{type:'command',command,timeout:60}]}],Stop:[{hooks:[{type:'command',command,timeout:60}]}],SessionEnd:[{hooks:[{type:'command',command,timeout:60}]}]}};
  return `一、将以下 JSON 保存到 $CODEX_HOME/science-copy-sync.json（默认 ~/.codex/science-copy-sync.json），文件权限设为仅本人可读写：\n${JSON.stringify({origin,sync_token:token},null,2)}\n\n二、下载最小 Codex Hook（不需要 ZIP）：\nmkdir -p "${homeShell}/hooks/science-copy-sync"\ncurl -fsS "${origin}/downloads/codex-sync-hook.py" -o "${homeShell}/hooks/science-copy-sync/codex_sync_hook.py"\ncurl -fsS "${origin}/downloads/pilot-history.py" -o "${homeShell}/hooks/science-copy-sync/pilot_history.py"\n\n三、把这三个事件合并到现有 $CODEX_HOME/hooks.json 的 hooks 对象中（保留已有配置）：\n${JSON.stringify(hooks,null,2)}\n\n只有在希望同步的教学对话中发送单独一行“开题手记同步授权”才会登记该会话；学生在本页为该会话选择项目、活动分支与当前阶段并批准后，Hook 才同步可见消息。Stop Hook 按服务端回执游标增量补传；会话结束后，已结束阶段之外的历史范围必须由学生在网页明确确认。按 Codex 原始消息 ID 去重。不要把同步令牌发给 Agent。`;
}
async function renderSync(agent){
  const box=document.querySelector(`[data-agent="${CSS.escape(agent.id)}"] .sync`);
  try{
    const s=await api(`agents/${encodeURIComponent(agent.id)}/sync-status`);
    box.innerHTML=`
      <h3>Codex 对话同步 <span class="status ${s.enabled?'approved':'archived'}">${s.enabled?'已启用':'未启用'}</span></h3>
      ${s.pending.map(r=>`
        <section class="sub-card tone-yellow" data-locked-project="${esc(r.project_id||'')}" data-locked-branch="${esc(r.branch_id||'')}" data-locked-stage="${esc(r.stage_instance_id||'')}">
          <div class="card-head"><strong>待授权会话</strong><span class="status warning">待确认</span></div>
          <p>Codex Session ID：<code>${esc(r.thread_id)}</code> · 登记时间：${new Date(r.created*1000).toLocaleString()}</p>
          <p class="hint">授权后会持续同步此教学 Thread 的新可见消息；阶段或分支结束后必须新开 Thread。</p>
          <div class="sync-fields">
            <label>研究项目<select data-project><option value="">选择项目</option>${projects.map(p=>`<option value="${esc(p.id)}" ${r.project_id===p.id?'selected':''}>${esc(p.title||p.id)}</option>`).join('')}</select></label>
            <label>研究分支<select data-branch disabled><option value="">先选项目</option></select></label>
            <label>研究阶段<select data-stage disabled><option value="">先选分支</option></select></label>
          </div>
          <div class="action-row">
            <button type="button" class="btn-primary" data-approve-sync="${esc(agent.id)}" data-request="${esc(r.id)}">授权此教学会话同步</button>
            <button type="button" class="btn-danger" data-reject-sync="${esc(agent.id)}" data-request="${esc(r.id)}">拒绝</button>
          </div>
        </section>`).join('')||'<p class="hint">没有待授权会话。</p>'}
      ${s.grants.map(g=>{
        const needsBoundary=g.candidate_ordinal!==null&&g.candidate_ordinal!==undefined;
        const tone=g.revoked?'':needsBoundary?'tone-blue':g.closed_at?'':'tone-green';
        const badge=g.revoked?'revoked':g.closed_at?'archived':'approved';
        const label=g.revoked?'已撤销':g.closed_at?'已结束':'持续同步中';
        return `<section class="sub-card ${tone}">
          <div class="card-head"><strong>Session <code>${esc(g.thread_id)}</code></strong><span class="status ${badge}">${label}</span></div>
          <dl class="kv-list">
            <div><dt>归属上下文</dt><dd>项目 ${esc(g.project_id)} · 分支 ${esc(g.branch_id)} · 阶段 ${esc(g.stage_instance_id)}</dd></div>
            <div><dt>同步进度</dt><dd>游标 ${esc(g.last_ordinal)} · 已去重接收 ${g.synced_count} 条</dd></div>
            ${g.closed_at?`<div><dt>确认边界</dt><dd>${esc(g.boundary_ordinal)} (${esc(g.boundary_message_id||'无消息')})</dd></div>`:''}
            ${needsBoundary?`<div><dt>待确认补传</dt><dd>${esc((g.boundary_ordinal??-1)+1)}–${esc(g.candidate_ordinal)}（确认后归入上方原研究阶段）</dd></div>`:''}
          </dl>
          ${g.revoked?'':`<div class="action-row">
            ${needsBoundary?`<button type="button" class="btn-primary" data-confirm-boundary="${esc(agent.id)}" data-grant="${esc(g.id)}">确认补传范围</button><button type="button" class="btn-danger" data-discard-boundary="${esc(agent.id)}" data-grant="${esc(g.id)}">拒绝此范围</button>`:''}
            <button type="button" class="btn-danger" data-revoke-sync="${esc(agent.id)}" data-grant="${esc(g.id)}">撤销此会话同步</button>
          </div>`}
        </section>`;
      }).join('')}
      ${s.enabled?`<div class="action-row"><button type="button" class="btn-danger" data-disable-sync="${esc(agent.id)}">撤销全部对话同步授权</button></div>`:''}`;
    for(const sel of box.querySelectorAll('[data-project]')){sel.disabled=!!sel.closest('section').dataset.lockedProject;sel.onchange=()=>loadBranches(sel);if(sel.value)loadBranches(sel)}
    for(const b of box.querySelectorAll('[data-approve-sync]'))b.onclick=()=>approveSync(b);
    for(const b of box.querySelectorAll('[data-reject-sync]'))b.onclick=()=>rejectSync(b);
    for(const b of box.querySelectorAll('[data-revoke-sync]'))b.onclick=()=>revokeSync(b);
    for(const b of box.querySelectorAll('[data-confirm-boundary]'))b.onclick=()=>confirmBoundary(b);
    for(const b of box.querySelectorAll('[data-discard-boundary]'))b.onclick=()=>discardBoundary(b);
    const disable=box.querySelector('[data-disable-sync]');if(disable)disable.onclick=()=>disableSync(disable);
  }catch(e){box.innerHTML=`<p class="error">${esc(e.message)}</p>`;}
}
async function loadBranches(projectSelect){
  const box=projectSelect.closest('section'),branch=box.querySelector('[data-branch]'),stage=box.querySelector('[data-stage]'),lockedBranch=box.dataset.lockedBranch,lockedStage=box.dataset.lockedStage;
  branch.disabled=stage.disabled=true;branch.innerHTML='<option value="">读取中…</option>';stage.innerHTML='<option value="">选择研究阶段</option>';
  try{
    const ctx=await api(`v2/projects/${encodeURIComponent(projectSelect.value)}/context`),branches=ctx.branches||[];
    branch.innerHTML='<option value="">选择研究分支</option>'+branches.map(x=>`<option value="${esc(x.id)}">${esc(x.name||x.id)} · ${esc(x.status)}</option>`).join('');
    branch.disabled=!!lockedBranch;if(lockedBranch)branch.value=lockedBranch;
    const fillStages=()=>{const selected=branches.find(x=>x.id===branch.value),stages=selected?.stages||[];stage.innerHTML='<option value="">选择研究阶段</option>'+stages.map(s=>`<option value="${esc(s.id)}">${esc(s.definition?.name||s.stage)} · ${esc(s.status)}</option>`).join('');if(lockedStage)stage.value=lockedStage;stage.disabled=!!lockedStage||!stages.length};
    branch.onchange=fillStages;fillStages();
  }catch(e){branch.innerHTML=`<option value="">${esc(e.message)}</option>`;}
}
async function approveSync(button){
  const form=button.closest('section'),project=form.querySelector('[data-project]').value,branch=form.querySelector('[data-branch]').value,stage=form.querySelector('[data-stage]').value;
  if(!project||!branch||!stage){setStatus('请选择项目、活动分支和当前阶段。','error');return;}
  try{await api(`agents/${encodeURIComponent(button.dataset.approveSync)}/sync-requests/${encodeURIComponent(button.dataset.request)}/approve`,{project_id:project,branch_id:branch,stage_instance_id:stage});setStatus('已授权此 Codex 教学会话同步。','success');await load();}catch(e){setStatus(e.message,'error');}
}
async function rejectSync(button){try{await api(`agents/${encodeURIComponent(button.dataset.rejectSync)}/sync-requests/${encodeURIComponent(button.dataset.request)}/reject`,{});setStatus('已拒绝此教学会话同步。','success');await load();}catch(e){setStatus(e.message,'error');}}
async function confirmBoundary(button){if(!confirm('确认将待补传消息保存到原项目、分支和阶段？请确认这些消息都属于该旧教学会话。'))return;try{await api(`agents/${encodeURIComponent(button.dataset.confirmBoundary)}/sync-grants/${encodeURIComponent(button.dataset.grant)}/confirm-boundary`,{});setStatus('已确认历史补传范围；Hook 下次运行时会按原归属补传。','success');await load();}catch(e){setStatus(e.message,'error');}}
async function discardBoundary(button){try{await api(`agents/${encodeURIComponent(button.dataset.discardBoundary)}/sync-grants/${encodeURIComponent(button.dataset.grant)}/discard-boundary`,{});setStatus('已拒绝此补传范围。','success');await load();}catch(e){setStatus(e.message,'error');}}
async function revokeSync(button){if(!confirm('停止同步此 Codex 会话？已同步历史对话会保留。'))return;try{await api(`agents/${encodeURIComponent(button.dataset.revokeSync)}/sync-grants/${encodeURIComponent(button.dataset.grant)}/revoke`,{});setStatus('此教学会话的同步授权已撤销，历史记录保留。','success');await load();}catch(e){setStatus(e.message,'error');}}
async function disableSync(button){if(!confirm('撤销全部对话同步授权？历史记录会保留。'))return;try{await api(`agents/${encodeURIComponent(button.dataset.disableSync)}/sync-credential/revoke`,{});setStatus('对话同步授权已全部撤销。','success');await load();}catch(e){setStatus(e.message,'error');}}
async function enableSync(button){
  try{
    const result=await api(`agents/${encodeURIComponent(button.dataset.enableSync)}/sync-credential`,{});
    const text=hookInstructions(location.origin,result.sync_token);
    const box=document.querySelector(`[data-agent="${CSS.escape(button.dataset.enableSync)}"] .sync`);
    box.insertAdjacentHTML('afterbegin',`<section class="sub-card tone-purple"><div class="card-head"><h3>Codex Hook 一次性设置说明</h3><span class="status pending">仅显示一次</span></div><p>同步令牌只显示这一次；它只能登记会话，并在学生逐个批准后上传对应会话。</p><pre class="code-block" data-hook-copy></pre><div class="action-row"><button type="button" class="btn-primary" data-copy-hook>复制设置说明</button></div></section>`);
    box.querySelector('[data-hook-copy]').textContent=text;
    box.querySelector('[data-copy-hook]').onclick=async()=>{try{await navigator.clipboard.writeText(text);setStatus('已复制 Hook 设置说明。','success');}catch{setStatus('无法访问剪贴板，请在本页手动复制设置说明。','error');}};
    button.disabled=true;button.textContent='已生成同步设置说明';
  }catch(e){setStatus(e.message,'error');}
}
function wire(rows){
  for(const b of document.querySelectorAll('[data-revoke]'))b.onclick=async()=>{if(!confirm('撤销后，这个 Agent 的所有令牌和已授权对话同步立即失效。'))return;try{await api(`agents/${encodeURIComponent(b.dataset.revoke)}/revoke`,{});setStatus('Agent 授权已撤销。','success');await load();}catch(e){setStatus(e.message,'error');}};
  for(const b of document.querySelectorAll('[data-enable-sync]'))b.onclick=()=>enableSync(b);
}
$('#copy').onclick=()=>CodexStart.copyText(message,$('#copied'));
$('#launch').onclick=()=>CodexStart.launch(message,$('#request'));
$('#retry').onclick=()=>load();
CodexStart.watch(()=>{if(!document.querySelector('[data-hook-copy]'))load(true)});
if(location.hash==='#setup')$('#setup').open=true;
