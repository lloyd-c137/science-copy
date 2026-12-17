// Browser events are launch requests only. Identity is confirmed by proposal_agent_status.
const CodexStart = (() => {
  function instruction(origin, project, branch) {
    const url = new URL(origin);
    if (origin !== location.origin || origin !== url.origin ||
        (url.protocol !== 'https:' && !(url.protocol === 'http:' && ['127.0.0.1','localhost','[::1]'].includes(url.hostname)))) {
      throw Error('请从学校提供的开题手记网址打开此页。');
    }
    const valid = id => typeof id === 'string' && /^[A-Za-z0-9_-]{1,80}$/.test(id);
    const hint = valid(project) ? '项目 ' + project + (valid(branch) ? '，分支 ' + branch : '') + '。' : '';
    return '我想用开题手记继续科研学习。请读取官方接入指南 ' + origin + '/agent.md ' +
      '，核对并复用已有连接，自动补齐必要配置，仅在需要本人操作时提醒我。' +
      hint + '核验账号和权限后，按工作台当前进度和老师的要求开始指导。';
  }
  function label(a) {
    if (a.revoked) return '授权已撤销';
    if (a.pending) return '已授权，等待返回 Codex';
    if (!a.scopes.length) return a.renewable ? '等待 Codex 续期' : '授权已过期';
    if (!a.scopes.includes('research:read')) return '权限不足';
    if (!a.verified_at) return '已授权，待核验';
    return a.scopes.includes('research:write') ? '已连接' : '已连接 · 只读';
  }
  function status(rows) {
    const states = rows.map(label);
    return states.find(s=>s==='已连接') || states.find(s=>s.startsWith('已连接')) ||
      states.find(s=>s.startsWith('已授权')) || states[0] || '尚未连接';
  }
  let check, timers=[], last=0;
  function returned() {
    if (!document.hidden && check) check();
  }
  window.addEventListener('focus',returned);
  document.addEventListener('visibilitychange',returned);
  window.addEventListener('pageshow',e=>{if(e.persisted) returned()});
  function launch(text, area) {
    if (Date.now()-last < 1500) return;
    last=Date.now();
    const copy=document.createElement('button');
    copy.className='btn-secondary';
    copy.type='button';
    copy.textContent='复制接入指令';
    copy.onclick=()=>copyText(text,area);
    area.hidden=false;
    area.replaceChildren('已请求打开 Codex，请发送预填消息。没打开？ ',copy);
    timers.forEach(clearTimeout);
    timers=[3000,9000,20000,45000,90000].map(delay=>setTimeout(returned,delay));
    try { location.assign('codex://new?prompt='+encodeURIComponent(text)); }
    catch { area.replaceChildren('请手动打开 Codex 并粘贴消息。',copy); }
  }
  async function copyText(text,area) {
    try {
      await navigator.clipboard.writeText(text);
      area.textContent='已复制。请在 Codex 新对话中粘贴并发送。';
    } catch {
      const field=document.createElement('textarea');
      field.readOnly=true;
      field.value=text;
      field.setAttribute('aria-label','接入指令');
      area.replaceChildren('请手动复制以下消息，粘贴到 Codex 并发送。',field);
      field.select();
    }
  }
  function workspace(button,origin,project,branch) {
    let area=document.getElementById('codex-request');
    if(!area) {
      area=document.createElement('p');
      area.id='codex-request';
      area.setAttribute('role','status');
    }
    button.after(area);
    try { launch(instruction(origin,project,branch),area); }
    catch { area.textContent='请从学校提供的开题手记网址进入，再重试。'; }
  }
  function watch(fn) { check=fn; queueMicrotask(fn); }
  return {instruction,label,status,launch,copyText,workspace,watch};
})();
