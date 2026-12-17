"use strict";
// Presentation helpers only. Data, forms, transitions and persistence stay in app.js.
function craftMark() {
  return '<span class="craft-mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>';
}
function craftBrand() { return '<div class="brand">'+craftMark()+'<span>开题手记</span></div>'; }
const craftTreeState=new Map();
function craftBranch(key,label,content,css=''){
  const id=state.user.id+':'+key;
  return '<details class="nav-branch '+css+'" data-tree="'+esc(id)+'"'+(craftTreeState.get(id)===false?'':' open')+'><summary>'+label+'</summary><div class="nav-children">'+content+'</div></details>';
}
document.addEventListener('toggle',event=>{if(event.target.matches?.('[data-tree]'))craftTreeState.set(event.target.dataset.tree,event.target.open);},true);
function craftAvatar(user) {
  const tones={violet:['#f0ecfc','#55418e'],sky:['#eaf4fe','#2c5678'],mint:['#eef9f2','#245c43'],amber:['#fef7df','#755618'],rose:['#fdf1f6','#7a3656'],ink:['#ecebf1','#25262d']};
  const av=user?.avatar||'';
  if(!av) return icon('user',20);
  const text=av.startsWith('emoji:')?av.slice(6):(String(user?.name||'').trim()[0]||'研').toUpperCase();
  const key=av.startsWith('tone:')?av.slice(5):'violet';
  const [bg,fg]=tones[key]||tones.violet;
  return '<span class="sidebar-avatar" style="background:'+bg+';color:'+fg+'" aria-hidden="true">'+esc(text)+'</span>';
}
const TEACHER_CONFIG_TABS = [
  ['stage', '阶段设计', 'layers'],
  ['worksheet', 'Worksheet 模板', 'paper'],
  ['skill', '教学 Skills', 'pen'],
  ['rubric', '评价量规', 'book'],
];
const TEACHER_REVIEW_TABS = [
  ['review', '审批队列', 'bubble'],
  ['feedback', '教师反馈', 'bubble'],
  ['analysis', '学习分析', 'layers'],
  ['history', '对话历史', 'book'],
];
function cfSidebarCollapsed() {
  try { return localStorage.getItem('cf-sidebar-collapsed') === '1'; } catch { return false; }
}
function cfSectionOpen(key, defaultOpen = false) {
  try {
    const v = localStorage.getItem('cf-nav-open:' + key);
    return v === null ? defaultOpen : v === '1';
  } catch { return defaultOpen; }
}
function recentVisitKey() {
  return 'cf-recent:' + (state.user?.id || 'anon');
}
function recentVisits() {
  try { return JSON.parse(localStorage.getItem(recentVisitKey()) || '[]'); } catch { return []; }
}
function recordRecentVisit(entry) {
  if (!state.user || !entry?.id) return;
  try {
    const next = [entry, ...recentVisits().filter(x => !(x.type === entry.type && x.id === entry.id))].slice(0, 5);
    localStorage.setItem(recentVisitKey(), JSON.stringify(next));
  } catch {}
}
function cfHomeIcon() {
  return '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1V9.5"/></svg>';
}
function cfClockIcon() {
  return '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>';
}
function cfNavBtn(action, label, sym, selected, extra = '') {
  const ic = sym === 'home' ? cfHomeIcon() : icon(sym, 16);
  return btn(action, ic + '<span class="cf-nav-text">' + label + '</span>',
    'cf-nav-item' + (selected ? ' selected' : ''),
    extra + ' title="' + esc(label) + '"' + (selected ? ' aria-current="page"' : ''));
}
function cfAccordion(key, title, icHtml, itemsMarkup, { defaultOpen = false, badge = '' } = {}) {
  const open = cfSectionOpen(key, defaultOpen);
  return '<div class="cf-accordion' + (open ? ' is-open' : '') + '" data-cf-section="' + esc(key) + '">' +
    '<button type="button" class="cf-acc-trigger" data-action="toggle-cf-section" data-section="' + esc(key) + '" aria-expanded="' + String(open) + '" title="' + esc(title) + '">' +
      icHtml +
      '<span class="cf-nav-text">' + esc(title) + '</span>' +
      (badge ? '<span class="cf-new-pill cf-nav-text">' + esc(badge) + '</span>' : '') +
      '<svg class="cf-acc-chevron cf-nav-text" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>' +
    '</button>' +
    '<div class="cf-acc-body"><div class="cf-acc-line">' + itemsMarkup + '</div></div></div>';
}
function cfRecentMarkup() {
  const rows = recentVisits();
  const body = rows.length
    ? rows.map(r => {
        const action = r.type === 'manage' ? 'manage-tab' : 'project';
        const attr = r.type === 'manage' ? 'data-key="' + esc(r.id) + '"' : 'data-id="' + esc(r.id) + '"';
        const sel = r.type === 'manage' ? state.manageTab === r.id : state.project?.id === r.id;
        return '<button type="button" class="cf-recent-item' + (sel ? ' selected' : '') + '" data-action="' + action + '" ' + attr + '>' +
          '<strong>' + esc(r.title) + '</strong><span>' + esc(r.sub) + '</span></button>';
      }).join('')
    : '<p class="cf-recent-empty">暂无最近访问记录</p>';
  return cfAccordion('recent', '最近访问', cfClockIcon(), body, { defaultOpen: rows.length > 0 });
}
function cfProjectTabs(p) {
  const title = isResearch() ? researchProjectTitle(p) : (p.title && p.title !== '尚未确定题目' ? p.title : p.activity?.title || '我的研究项目');
  const tabs = [
    ['work', '当前任务', 'pen'],
    ...(isResearch() ? [['research', '研究工作区', 'layers']] : []),
    ['card', '开题计划与答辩', 'book'],
    ['learning', '学习记录', 'layers'],
    ['files', '材料', 'clip'],
    ['feedback', '批注', 'bubble'],
  ];
  const items = tabs.map(([k, label, sym]) => {
    const u = unreadCount(k);
    const badge = u ? '<span class="unread-count" aria-label="' + u + ' 条未读">' + u + '</span>' : '';
    return btn('tab', icon(sym, 15) + '<span class="cf-nav-text">' + label + '</span>' + badge,
      'cf-nav-subitem' + (state.tab === k ? ' selected' : ''),
      'data-key="' + k + '" title="' + esc(label) + '"' + (state.tab === k ? ' aria-current="page"' : ''));
  }).join('');
  return cfAccordion('project', title, icon('book', 16), items, { defaultOpen: true });
}
function craftMast() {
  const collapsed = !!state.user && cfSidebarCollapsed() && window.innerWidth > 900;
  document.body.classList.toggle('signed-in', !!state.user);
  document.body.classList.toggle('sidebar-collapsed', collapsed);
  document.body.classList.remove('nav-open');
  if (!state.user) return '<header class="mast login-mast">'+craftBrand()+'</header>';
  const p = state.project;
  const homeSelected = !p && !state.manageTab;
  const navBody = teacher()
    ? '<div class="cf-nav-list">' + cfNavBtn('home', '工作台概览', 'home', homeSelected) + '</div>' +
      cfRecentMarkup() +
      '<div class="cf-section-heading cf-nav-text">教学管理</div>' +
      cfAccordion('teach-config', '教研配置', icon('layers', 16),
        TEACHER_CONFIG_TABS.map(([k, label, sym]) =>
          btn('manage-tab', icon(sym, 15) + '<span class="cf-nav-text">' + label + '</span>',
            'cf-nav-subitem' + (state.manageTab === k ? ' selected' : ''),
            'data-key="' + k + '" title="' + esc(label) + '"' + (state.manageTab === k ? ' aria-current="page"' : ''))
        ).join(''),
        { defaultOpen: TEACHER_CONFIG_TABS.some(([k]) => state.manageTab === k), badge: '新' }) +
      cfAccordion('teach-review', '审阅与学情', icon('bubble', 16),
        TEACHER_REVIEW_TABS.map(([k, label, sym]) =>
          btn('manage-tab', icon(sym, 15) + '<span class="cf-nav-text">' + label + '</span>',
            'cf-nav-subitem' + (state.manageTab === k ? ' selected' : ''),
            'data-key="' + k + '" title="' + esc(label) + '"' + (state.manageTab === k ? ' aria-current="page"' : ''))
        ).join(''),
        { defaultOpen: TEACHER_REVIEW_TABS.some(([k]) => state.manageTab === k) }) +
      (p ? '<div class="cf-section-heading cf-nav-text">当前项目</div>' + cfProjectTabs(p) : '')
    : '<div class="cf-nav-list">' + cfNavBtn('projects', '我的项目', 'home', homeSelected) + '</div>' +
      cfRecentMarkup() +
      (p ? '<div class="cf-section-heading cf-nav-text">当前研究</div>' + cfProjectTabs(p) : '') +
      '<div class="cf-section-heading cf-nav-text">研究工具</div>' +
      cfAccordion('student-tools', '进阶与连接', icon('book', 16),
        '<a class="cf-nav-subitem" href="/manage.html">' + icon('layers', 15) + '<span class="cf-nav-text">分支与申请</span></a>' +
        '<a class="cf-nav-subitem" href="/agent-connections.html">' + icon('out', 15) + '<span class="cf-nav-text">连接 Codex</span></a>',
        { defaultOpen: false });
  const collapseBtn = '<button type="button" class="cf-collapse-btn" data-action="toggle-sidebar" title="' + (collapsed ? '展开侧边栏' : '收起侧边栏') + '" aria-label="' + (collapsed ? '展开侧边栏' : '收起侧边栏') + '">' +
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    (collapsed ? '<path d="m9 18 6-6-6-6"/>' : '<path d="m15 18-6-6 6-6"/>') + '</svg></button>';
  return '<header class="mobile-top">'+btn('toggle-nav','☰','icon-btn mobile-menu','aria-label="打开导航" aria-controls="craft-sidebar" aria-expanded="false"')+craftBrand()+'</header>'+
    '<button class="nav-scrim" data-action="close-nav" aria-label="关闭导航" tabindex="-1"></button>'+
    '<aside class="craft-sidebar" id="craft-sidebar" aria-label="工作空间导航"'+(window.innerWidth<=900?' inert':'')+'>'+
    '<div class="cf-sidebar-head">' + craftBrand() + collapseBtn + '</div>' +
    '<nav class="space-navigation" aria-label="主导航">' + navBody + '</nav>' +
    '<footer class="sidebar-account"><div>'+craftAvatar(state.user)+'<span class="cf-nav-text">'+esc(state.user.name)+'</span></div><div class="account-actions">'+
    '<a class="text-btn" href="/settings.html">设置</a><a class="text-btn" href="/agent-connections.html">'+icon('out',16)+'<span>连接 Codex</span></a>'+(p&&!teacher()?btn('reset-project',icon('trash',16)+'<span>清空</span>','text-btn reset-entry','title="清空当前项目"'):'')+btn('logout',icon('logout',16)+'<span>退出</span>','text-btn')+'</div></footer></aside>';
}
function craftLogin() {
  return mast()+'<main id="main" class="login"><div class="login-docs" aria-hidden="true">'+
    [['purple','pen','当前任务'],['yellow','user','老师的要求'],['green','layers','研究材料'],['blue','paper','开题卡']]
      .map(([tone,symbol,label])=>'<div class="preview-doc tone-'+tone+'"><h2>'+icon(symbol,26)+' '+label+'</h2><div class="login-preview-lines"></div></div>').join('')+'</div>'+
    '<section class="login-form"><h1>登录</h1><form id="login-form" class="form-stack"><label>教学账号<input name="username" required autocomplete="username"></label><label>密码<input name="password" type="password" required autocomplete="current-password"></label><div class="error" role="alert"></div><button class="primary">登录</button></form></section></main>';
}
function craftHome() {
  const h=state.home, acts=h.activities||[], projects=(h.projects||[]).filter(p=>!state.activity||String(p.activity_id)===state.activity);
  return mast()+'<main id="main" class="wrap student-home"><header class="home-heading"><div><h1>我的项目</h1></div><div class="filters"><select id="activity-filter" aria-label="筛选开题活动"><option value="">全部活动</option>'+acts.map(a=>'<option value="'+esc(a.id)+'" '+(String(a.id)===state.activity?'selected':'')+'>'+esc(a.title)+'</option>').join('')+'</select>'+btn('refresh-projects','刷新','text-btn')+'</div></header>'+
    (projects.length?projects.map(p=>{
      const activity=acts.find(a=>String(a.id)===String(p.activity_id));
      const supplement=p.status==='active'&&p.review?.decision==='supplement';
      return '<section class="home-project"><div class="home-feature"><article class="project-preview tone-purple"><div class="project-symbol">'+icon('book',48)+'</div><div><span class="caption">'+esc(activity?.title||'开题活动')+'</span><h2>'+esc(p.title||'我的第一个研究问题')+'</h2><span class="doc-chip">'+esc(supplement?'补充证据':p.status==='review'?'等待老师审阅':p.status==='approved'?'已开题':names[(p.current_step||1)-1]+' · 第 '+(p.current_step||1)+' 阶段')+'</span><p>'+esc(p.next_action||'继续讨论，把观察和证据整理成自己的研究。')+'</p>'+btn('project','继续当前任务','primary','data-id="'+esc(p.id)+'"')+'</div></article><aside class="requirements-preview tone-yellow"><h2>老师的要求</h2><p>'+esc(supplement?p.review.deliverable:activity?.requirements||'进入项目，查看本次活动的具体要求。')+'</p>'+(supplement?'<small>'+esc(p.review.owner)+'负责 · '+esc(p.review.due)+'复核</small>':'')+'</aside></div><h2 class="home-progress-title">研究进展</h2><div class="home-document-grid">'+[
        ['当前任务','pen','tone-purple',names[(p.current_step||1)-1],'work'],
        ['我的开题卡','book','tone-pink','研究问题、价值与年度范围','card'],
        ['学习记录','layers','tone-blue','讨论和学习反馈','learning'],
        ['研究材料','clip','tone-yellow','文献、观察与小试记录','files'],
        ['老师批注','bubble','tone-green','查看意见，回应老师','feedback']
      ].map(([label,symbol,tone,preview,key])=>'<button class="home-document '+tone+'" data-action="project-tab" data-id="'+esc(p.id)+'" data-key="'+key+'">'+icon(symbol,23)+'<h3>'+label+'</h3><div class="document-preview-lines"><p>'+esc(preview)+'</p><span aria-hidden="true">'+icon('arrow',14)+'</span></div></button>').join('')+'</div></section>';
    }).join(''):'<section class="panel empty">老师发布开题活动后，你可以在这里开始选题。</section>')+'</main>';
}
function craftTaskLayout(content) {
  const template=document.createElement('template'); template.innerHTML=content;
  const root=template.content.querySelector('.focus-work');
  if (!root || root.querySelector('.review-summary')) return content;
  root.classList.add('craft-task-layout');
  const strip=root.querySelector('.stage-strip'); if(strip)strip.remove();
  const aside=document.createElement('aside'); aside.className='craft-progress';
  aside.innerHTML='<details'+(window.innerWidth>680?' open':'')+'><summary>研究进度 <span>（6 步）</span></summary>'+road()+'</details>';
  root.append(aside);
  const requirement=root.querySelector('.support-options');
  if(requirement) { const folds=requirement.querySelectorAll(':scope > details'); if(folds.length>1)folds[0].remove(); }
  return template.innerHTML;
}
function craftReview(content) {
  const template=document.createElement('template');template.innerHTML=content;
  const summary=template.content.querySelector('.review-summary');
  if(!summary)return content;
  summary.querySelector('.stage-strip')?.remove();
  const wrapper=document.createElement('div');wrapper.className='craft-review-layout';
  const source=document.createElement('section');source.className='panel review-source';
  source.innerHTML='<h2>'+esc(state.project.title)+'</h2><div class="meta">'+esc(state.project.student_name)+' '+statusLabel(state.project.status)+'</div>'+state.project.steps.map(s=>'<section class="review-source-section"><h3><span class="section-number">'+String(s.number).padStart(2,'0')+'</span>'+esc(names[s.number-1])+'</h3><dl>'+ (taskRows(s)||'<p class="hint">尚未记录成果</p>')+'</dl></section>').join('');
  if(isResearch())source.innerHTML='<h2>'+esc(state.project.title)+'</h2>'+researchSubmittedView();
  const label=document.createElement('div');label.className='draft-title';label.innerHTML='<h2>审阅草稿</h2>';
  const pending=summary.querySelector('.review-pending');if(pending)label.append(pending);
  summary.prepend(label);wrapper.append(source,summary);
  return wrapper.outerHTML+fold('老师的要求',requirement());
}
function craftProjectChrome(p) {
  const title=isResearch()?researchProjectTitle(p):p.title==='尚未确定题目'?'我的第一个研究问题':p.title;
  return '<nav aria-label="返回与项目位置" class="crumb'+(teacher()?' teacher-project-nav':'')+'">'+
    btn(teacher()?'home':'projects',icon('back',17)+(teacher()?'返回老师工作台':'我的项目'),teacher()?'workspace-return':'text-btn')+
    (isResearch()?'':'<span class="crumb-divider">›</span><span class="project-location">'+esc(p.activity?.title||'开题活动')+'</span>')+'</nav>'+
    '<section class="hero project-context"><h1>'+esc(title||'我的研究项目')+'</h1><div class="meta">'+statusLabel(p.status)+
    (p.status==='approved'&&p.review?.due?'<span>首项交付 '+esc(p.review.due)+'</span>':p.review?.decision==='supplement'&&p.status==='active'?'<span>补证复核 '+esc(p.review.due||'待约定')+'</span>':p.activity?.deadline?'<span>开题期限 '+esc(p.activity.deadline)+'</span>':'')+'</div></section>';
}
function craftCloseNav(restoreFocus=false) {
  document.body.classList.remove('nav-open');
  const toggle=document.querySelector('.mobile-menu');toggle?.setAttribute('aria-expanded','false');
  document.getElementById('main')?.removeAttribute('inert');
  document.querySelector('.craft-sidebar')?.toggleAttribute('inert',window.innerWidth<=900);
  if(restoreFocus)toggle?.focus();
}
function craftToggleNav() {
  if(document.body.classList.contains('nav-open'))return craftCloseNav(true);
  document.body.classList.add('nav-open');
  document.querySelector('.craft-sidebar')?.removeAttribute('inert');
  document.querySelector('.mobile-menu')?.setAttribute('aria-expanded','true');
  document.getElementById('main')?.setAttribute('inert','');
  document.querySelector('.craft-sidebar button, .craft-sidebar a')?.focus();
}
document.addEventListener('keydown',event=>{
  if(!document.body.classList.contains('nav-open'))return;
  if(event.key==='Escape'){event.preventDefault();craftCloseNav(true);}
  if(event.key==='Tab'){
    const buttons=[...document.querySelectorAll('.craft-sidebar button,.craft-sidebar a,.craft-sidebar summary')].filter(el=>el.checkVisibility());
    const first=buttons[0],last=buttons.at(-1);
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}
  }
});
window.matchMedia('(min-width: 901px)').addEventListener('change',()=>craftCloseNav());
