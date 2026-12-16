"use strict";
const MANAGE_LABELS = {
  stage: '阶段设计',
  review: '审批队列',
  worksheet: 'Worksheet 模板',
  skill: '教学 Skills',
  rubric: '评价量规',
  feedback: '教师反馈',
  analysis: '学习分析',
  history: '对话历史',
};
const MANAGE_STATUS = {
  ACTIVE: ['active', '活跃'],
  ARCHIVED: ['archived', '已存档'],
  PENDING: ['pending', '待审阅'],
  APPROVED: ['approved', '已批准'],
  REJECTED: ['rejected', '已驳回'],
  COMPLETE: ['approved', '已完成'],
  FAILED: ['rejected', '失败'],
  STAGE_ADVANCE: ['review', '申请阶段审批'],
  STAGE_ROLLBACK: ['warning', '申请回退'],
};
function manageBadge(raw) {
  const key = String(raw ?? '').trim();
  const [cls, label] = MANAGE_STATUS[key] || ['', key];
  return '<span class="status ' + cls + '">' + esc(label) + '</span>';
}
function manageField(name, label, value = '', type = 'text', required = true) {
  return '<label>' + label + '<input name="' + name + '" type="' + type + '" value="' + esc(value) + '"' + (required ? ' required' : '') + '></label>';
}
function manageArea(name, label, value = '', required = true) {
  return '<label>' + label + '<textarea name="' + name + '"' + (required ? ' required' : '') + '>' + esc(value) + '</textarea></label>';
}
function manageFormCard(title, fields, submit, label = '保存', extra = '') {
  return '<section class="panel" style="margin-top:16px"><h3>' + title + '</h3><form class="form-stack" data-manage-submit="' + submit + '" ' + extra + '>' + fields + '<div class="action-row"><button type="submit" class="btn-primary">' + label + '</button></div></form></section>';
}

async function renderTeacherManage() {
  if (!teacher()) return;
  const tab = state.manageTab || 'stage';
  const acts = state.home?.activities || [];
  const allProjects = state.home?.projects || [];
  if (!acts.length) {
    app.innerHTML = mast() + '<main id="main" class="wrap teacher-dashboard"><header class="dashboard-heading"><div><h1>教学管理 · ' + esc(MANAGE_LABELS[tab] || tab) + '</h1></div><button type="button" class="btn-secondary" data-action="home">← 返回老师工作台</button></header><section class="panel"><p class="quiet">还没有开题活动，请先在老师工作台点击「发布活动」。</p></section></main>';
    return;
  }
  const aid = state.activity && acts.some(a => String(a.id) === String(state.activity)) ? String(state.activity) : String(acts[0].id);
  state.activity = aid;
  const scopedProjects = allProjects.filter(p => String(p.activity_id) === aid);
  const projectPool = scopedProjects.length ? scopedProjects : allProjects;
  const pid = state.manageProject && projectPool.some(p => String(p.id) === String(state.manageProject)) ? String(state.manageProject) : String(projectPool[0]?.id || '');
  state.manageProject = pid;

  app.innerHTML = mast() + '<main id="main" class="wrap teacher-dashboard">' +
    '<header class="dashboard-heading"><div><h1>教学管理 · ' + esc(MANAGE_LABELS[tab] || tab) + '</h1></div>' +
    '<button type="button" class="btn-secondary" data-action="home">← 返回老师工作台</button></header>' +
    '<section class="panel" style="margin-bottom:18px;padding:18px 24px"><div class="utility-form-grid">' +
      '<label>教学活动<select id="tm-activity">' + acts.map(a => '<option value="' + esc(a.id) + '"' + (String(a.id) === aid ? ' selected' : '') + '>' + esc(a.title) + '</option>').join('') + '</select></label>' +
      '<label>学生项目<select id="tm-project">' + (projectPool.length ? projectPool.map(p => '<option value="' + esc(p.id) + '"' + (String(p.id) === pid ? ' selected' : '') + '>' + esc(p.student_name) + ' · ' + esc(p.title || '尚未确定题目') + '</option>').join('') : '<option value="">暂无学生项目</option>') + '</select></label>' +
    '</div></section>' +
    '<div id="tm-panel"><section class="panel"><p class="quiet">正在读取…</p></section></div></main>';

  document.getElementById('tm-activity').onchange = async e => {
    state.activity = e.target.value;
    state.manageProject = '';
    await renderTeacherManage();
  };
  document.getElementById('tm-project').onchange = async e => {
    state.manageProject = e.target.value;
    await loadTeacherManagePanel(tab, aid, state.manageProject);
  };
  await loadTeacherManagePanel(tab, aid, pid);
}

async function loadTeacherManagePanel(tab, aid, pid) {
  const panel = document.getElementById('tm-panel');
  if (!panel) return;
  try {
    if (tab === 'stage') {
      const rows = await api('v2/activities/' + encodeURIComponent(aid) + '/stages');
      panel.innerHTML = (rows.map(s =>
        '<article class="panel" style="margin-bottom:12px"><div class="card-head"><strong>' + (s.position + 1) + '. ' + esc(s.name) + ' <span class="quiet">v' + s.version + '</span></strong>' +
        '<span class="status ' + (s.enabled ? 'enabled' : 'disabled') + '">' + (s.enabled ? '启用' : '停用') + '</span></div>' +
        '<p>' + esc(s.description) + '</p><div class="action-row"><button type="button" class="btn-secondary" data-tm-edit-stage="' + esc(s.id) + '">编辑</button></div></article>'
      ).join('') || '<section class="panel"><p class="quiet">暂无阶段定义。</p></section>') +
      manageFormCard('新增或编辑阶段',
        manageField('name', '阶段名称') +
        manageField('position', '排序（从 0 开始）', String(rows.length), 'number') +
        manageArea('description', '教学说明') +
        manageArea('requirements', '教学要求') +
        '<label>状态<select name="enabled"><option value="true">启用</option><option value="false">停用</option></select></label>',
        'stage');
      panel.querySelectorAll('[data-tm-edit-stage]').forEach(b => b.onclick = () => {
        const s = rows.find(x => x.id === b.dataset.tmEditStage);
        const f = panel.querySelector('[data-manage-submit="stage"]');
        f.elements.name.value = s.name;
        f.elements.position.value = s.position;
        f.elements.description.value = s.description;
        f.elements.requirements.value = s.requirements;
        f.elements.enabled.value = String(!!s.enabled);
        f.dataset.id = s.id;
        f.dataset.version = s.version;
        f.querySelector('button[type=submit]').textContent = '保存新版本';
        f.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    } else if (tab === 'review') {
      const rows = (await api('v2/review-requests')).filter(r=>r.project===pid);
      panel.innerHTML = rows.length ? rows.map(r =>
        '<article class="panel" style="margin-bottom:12px"><div class="card-head"><div class="action-row" style="margin:0">' + manageBadge(r.kind) + manageBadge(r.status) + '</div><span class="quiet">' + esc(r.project) + '</span></div>' +
        reviewSubmissionEvidence(r) +
        '<details class="fold-raw"><summary>查看申请快照</summary><pre>' + esc(JSON.stringify(JSON.parse(r.snapshot), null, 2)) + '</pre></details>' +
        (r.status === 'PENDING'
          ? '<form class="form-stack" style="margin-top:14px" data-manage-submit="decision" data-id="' + esc(r.id) + '">' +
            '<label>决定<select name="decision"><option value="APPROVED">批准</option><option value="REJECTED">驳回</option></select></label>' +
            manageField('reason', '决定理由', '', 'text', false) +
            manageArea('improvement', '反馈或改进建议') +
            '<div class="action-row"><button type="submit" class="btn-primary">提交决定</button></div></form>'
          : '') +
        '</article>'
      ).join('') : '<section class="panel"><p class="quiet">目前没有待处理或历史审批申请。</p></section>';
      for (const el of panel.querySelectorAll('[data-sheet-id]')) el.ontoggle = () => showSubmission(el);
      for (const f of panel.querySelectorAll('[data-manage-submit="decision"]')) {
        const toggle = () => {
          const rejected = f.elements.decision.value === 'REJECTED';
          f.elements.reason.required = rejected;
          f.elements.improvement.required = rejected;
        };
        f.elements.decision.onchange = toggle;
        toggle();
      }
    } else if (tab === 'worksheet') {
      const [stages, templates] = await Promise.all([
        api('v2/activities/' + encodeURIComponent(aid) + '/stages'),
        api('v2/worksheet-templates?activity_id=' + encodeURIComponent(aid)),
      ]);
      panel.innerHTML = (templates.map(t =>
        '<article class="panel" style="margin-bottom:12px"><div class="card-head"><strong>' + esc(t.name) + ' <span class="quiet">v' + t.version + '</span></strong>' +
        '<span class="status info">' + (t.stage_ids?.length || 0) + ' 个阶段</span></div>' +
        '<p>' + esc(t.description) + '</p><div class="action-row"><button type="button" class="btn-secondary" data-tm-edit-template="' + esc(t.id) + '">编辑</button></div></article>'
      ).join('') || '<section class="panel"><p class="quiet">暂无 Worksheet 模板。</p></section>') +
      manageFormCard('创建或编辑 Worksheet 模板',
        manageField('name', '模板名称') +
        manageField('description', '用途说明') +
        '<label>字段 Schema（受限 JSON）<textarea name="schema" required>' + esc(JSON.stringify({ fields: [{ id: 'observation', label: '观察记录', type: 'long_text', required: true }] }, null, 2)) + '</textarea></label>' +
        '<label>关联阶段<select name="stage_ids" multiple>' + stages.map(s => '<option value="' + esc(s.id) + '">' + esc(s.name) + '</option>').join('') + '</select></label>',
        'template');
      panel.querySelectorAll('[data-tm-edit-template]').forEach(b => b.onclick = () => {
        const t = templates.find(x => x.id === b.dataset.tmEditTemplate);
        const f = panel.querySelector('[data-manage-submit="template"]');
        f.elements.name.value = t.name;
        f.elements.description.value = t.description;
        f.elements.schema.value = JSON.stringify(t.schema, null, 2);
        Array.from(f.elements.stage_ids.options).forEach(o => { o.selected = (t.stage_ids || []).includes(o.value); });
        f.dataset.id = t.id;
        f.dataset.version = t.version;
        f.querySelector('button[type=submit]').textContent = '保存新版本';
        f.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    } else if (tab === 'skill') {
      const [stages, skills] = await Promise.all([
        api('v2/activities/' + encodeURIComponent(aid) + '/stages'),
        api('v2/skills'),
      ]);
      const zipImportCard =
        '<section class="panel" style="margin-bottom:16px">' +
          '<div class="card-head"><h3>导入 Skill 压缩包 (.zip)</h3><span class="status info">自动解析 · 预览发布</span></div>' +
          '<p class="quiet" style="margin:0 0 12px">上传包含 <code>SKILL.md</code> 与可选 <code>references/*.md</code> 的压缩包，平台将自动解析名称、简介与参考资料。</p>' +
          '<label class="zip-dropzone" id="tm-zip-drop">' +
            '<input type="file" id="tm-skill-zip" accept=".zip,application/zip" hidden>' +
            '<strong>点击选择或拖拽 .zip 压缩包到此处</strong>' +
            '<span class="quiet">最大支持 2MB，自动忽略 __MACOSX 等系统临时文件</span>' +
          '</label>' +
          '<p id="tm-zip-status" class="utility-status" role="status"></p>' +
          '<div id="tm-zip-preview" hidden></div>' +
        '</section>';
      panel.innerHTML = zipImportCard + (skills.map(s =>
        '<article class="panel" style="margin-bottom:12px"><div class="card-head"><strong>' + esc(s.name) + ' <span class="quiet">v' + s.version + '</span></strong>' +
        '<span class="status ' + (s.enabled ? 'enabled' : 'disabled') + '">' + (s.enabled ? '已发布' : '已停用') + '</span></div>' +
        '<p>' + esc(s.description) + '</p>' +
        '<div class="action-row"><button type="button" class="btn-secondary" data-tm-edit-skill="' + esc(s.id) + '">编辑与发布新版本</button>' +
        '<button type="button" class="btn-secondary" data-tm-skill-history="' + esc(s.id) + '">版本历史</button></div>' +
        '<div id="tm-hist-' + esc(s.id) + '" hidden style="margin-top:12px"></div></article>'
      ).join('') || '<section class="panel"><p class="quiet">暂无教学 Skill。</p></section>') +
      manageFormCard('创建或发布教学 Skill',
        manageField('name', 'Skill 名称') +
        manageField('description', '简介') +
        manageArea('content', 'SKILL.md 正文内容') +
        '<label>参考资料 JSON<textarea name="references">[]</textarea></label>' +
        '<div class="utility-form-grid">' +
          '<label>关联阶段（可多选，不选表示全局适用）<select name="stage_ids" multiple>' + stages.map(s => '<option value="' + esc(s.id) + '">' + esc(s.name) + '</option>').join('') + '</select></label>' +
          '<label>发布状态<select name="enabled"><option value="true">发布启用</option><option value="false">停用下线</option></select></label>' +
        '</div>',
        'skill', '发布 Skill', 'data-skill-form') +
      '';

      const zipInput = document.getElementById('tm-skill-zip');
      const zipDrop = document.getElementById('tm-zip-drop');
      const zipStatus = document.getElementById('tm-zip-status');
      const zipPreview = document.getElementById('tm-zip-preview');
      const handleZipFile = async file => {
        if (!file) return;
        zipStatus.textContent = '正在解析 ' + file.name + '…';
        delete zipStatus.dataset.state;
        try {
          const buf = await file.arrayBuffer();
          const bytes = new Uint8Array(buf);
          let bin = '';
          for (let i = 0; i < bytes.length; i += 0x8000) {
            bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
          }
          const parsed = await api('v2/skills/parse-zip', { filename: file.name, data_base64: btoa(bin) });
          zipStatus.textContent = '解析完成，请确认下方预览内容后发布。';
          zipStatus.dataset.state = 'success';
          zipPreview.hidden = false;
          const verBadge = parsed.existing
            ? '<span class="status warning">更新同名 Skill（v' + parsed.existing.version + ' → v' + (parsed.existing.version + 1) + '）</span>'
            : '<span class="status approved">全新 Skill（v1）</span>';
          zipPreview.innerHTML =
            '<div class="sub-card tone-purple" style="margin-top:14px">' +
              '<div class="card-head"><strong>' + esc(parsed.name) + '</strong>' + verBadge + '</div>' +
              '<p style="margin:0 0 10px">' + esc(parsed.description) + '</p>' +
              '<dl class="kv-list">' +
                '<div><dt>包含文件</dt><dd>' + parsed.files.map(x => '<code>' + esc(x) + '</code>').join(' · ') + '</dd></div>' +
                '<div><dt>参考资料</dt><dd>' + (parsed.references.length ? parsed.references.length + ' 份（' + parsed.references.map(r => esc(r.name)).join('、') + '）' : '无') + '</dd></div>' +
              '</dl>' +
              '<details class="fold-raw" open><summary>预览 SKILL.md 正文</summary><pre class="code-block" style="margin:0">' + esc(parsed.content) + '</pre></details>' +
              (parsed.references.length
                ? '<details class="fold-raw"><summary>预览参考资料 (' + parsed.references.length + ')</summary><div>' +
                  parsed.references.map(r => '<div class="sub-card"><strong>' + esc(r.name) + '</strong><pre class="code-block">' + esc(r.content) + '</pre></div>').join('') +
                  '</div></details>'
                : '') +
              '<div class="utility-form-grid" style="margin-top:14px">' +
                '<label>关联阶段（可多选，不选表示全局适用）<select id="tm-zip-stages" multiple>' + stages.map(s => '<option value="' + esc(s.id) + '">' + esc(s.name) + '</option>').join('') + '</select></label>' +
                '<label>发布状态<select id="tm-zip-enabled"><option value="true">发布启用</option><option value="false">停用下线</option></select></label>' +
              '</div>' +
              '<div class="action-row">' +
                '<button type="button" class="btn-primary" id="tm-zip-publish">确认并发布 Skill</button>' +
                '<button type="button" class="btn-secondary" id="tm-zip-fill">填入下方编辑器微调</button>' +
                '<button type="button" class="btn-secondary" id="tm-zip-cancel">取消</button>' +
              '</div>' +
            '</div>';
          document.getElementById('tm-zip-cancel').onclick = () => {
            zipPreview.hidden = true;
            zipPreview.innerHTML = '';
            zipStatus.textContent = '';
            zipInput.value = '';
          };
          document.getElementById('tm-zip-fill').onclick = () => {
            f.elements.name.value = parsed.name;
            f.elements.description.value = parsed.description;
            f.elements.content.value = parsed.content;
            f.elements.references.value = JSON.stringify(parsed.references || [], null, 2);
            const chosenStages = Array.from(document.getElementById('tm-zip-stages').selectedOptions, o => o.value);
            Array.from(f.elements.stage_ids.options).forEach(o => { o.selected = chosenStages.includes(o.value); });
            f.elements.enabled.value = document.getElementById('tm-zip-enabled').value;
            if (parsed.existing) {
              f.dataset.id = parsed.existing.id;
              f.dataset.version = parsed.existing.version;
              f.querySelector('button[type=submit]').textContent = '发布新版本 (v' + (parsed.existing.version + 1) + ')';
              resetBtn.hidden = false;
            } else {
              delete f.dataset.id;
              delete f.dataset.version;
              f.querySelector('button[type=submit]').textContent = '发布 Skill';
            }
            f.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
          };
          document.getElementById('tm-zip-publish').onclick = async () => {
            const pubBtn = document.getElementById('tm-zip-publish');
            pubBtn.disabled = true;
            pubBtn.textContent = '正在发布…';
            try {
              const payload = {
                activity_id: aid,
                name: parsed.name,
                description: parsed.description,
                content: parsed.content,
                references: parsed.references || [],
                stage_ids: Array.from(document.getElementById('tm-zip-stages').selectedOptions, o => o.value),
                enabled: document.getElementById('tm-zip-enabled').value === 'true',
              };
              if (parsed.existing) {
                payload.id = parsed.existing.id;
                payload.version = parsed.existing.version;
              }
              await api('v2/skills', payload);
              notify('Skill 已发布');
              await renderTeacherManage();
            } catch (err) {
              pubBtn.disabled = false;
              pubBtn.textContent = '确认并发布 Skill';
              zipStatus.textContent = err.message;
              zipStatus.dataset.state = 'error';
            }
          };
        } catch (err) {
          zipPreview.hidden = true;
          zipStatus.textContent = err.message;
          zipStatus.dataset.state = 'error';
        }
      };
      zipInput.onchange = () => handleZipFile(zipInput.files[0]);
      zipDrop.ondragover = e => { e.preventDefault(); zipDrop.classList.add('is-dragover'); };
      zipDrop.ondragleave = () => zipDrop.classList.remove('is-dragover');
      zipDrop.ondrop = e => {
        e.preventDefault();
        zipDrop.classList.remove('is-dragover');
        if (e.dataTransfer?.files?.[0]) handleZipFile(e.dataTransfer.files[0]);
      };
      const f = panel.querySelector('[data-manage-submit="skill"]');
      f.querySelector('.action-row').insertAdjacentHTML('beforeend', '<button type="button" class="btn-secondary" data-tm-reset-skill hidden>取消编辑 / 新建</button>');
      const resetBtn = f.querySelector('[data-tm-reset-skill]');
      resetBtn.onclick = () => {
        f.reset();
        delete f.dataset.id;
        delete f.dataset.version;
        f.elements.references.value = '[]';
        f.elements.enabled.value = 'true';
        f.querySelector('button[type=submit]').textContent = '发布 Skill';
        resetBtn.hidden = true;
      };
      panel.querySelectorAll('[data-tm-edit-skill]').forEach(b => b.onclick = async () => {
        const s = await api('v2/skills/' + encodeURIComponent(b.dataset.tmEditSkill));
        f.elements.name.value = s.name;
        f.elements.description.value = s.description;
        f.elements.content.value = s.content;
        f.elements.references.value = JSON.stringify(s.references || [], null, 2);
        Array.from(f.elements.stage_ids.options).forEach(o => { o.selected = (s.stage_ids || []).includes(o.value); });
        f.elements.enabled.value = String(Boolean(s.enabled));
        f.dataset.id = s.id;
        f.dataset.version = s.version;
        f.querySelector('button[type=submit]').textContent = '发布新版本 (v' + (s.version + 1) + ')';
        resetBtn.hidden = false;
        f.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
      panel.querySelectorAll('[data-tm-skill-history]').forEach(b => b.onclick = async () => {
        const box = document.getElementById('tm-hist-' + b.dataset.tmSkillHistory);
        const rows = await api('v2/skills/' + encodeURIComponent(b.dataset.tmSkillHistory) + '/versions');
        box.hidden = false;
        box.innerHTML = rows.map(v =>
          '<div class="sub-card"><div class="card-head"><strong>v' + v.version + '</strong><span class="quiet">' + esc(v.created) + '</span></div>' +
          '<p style="margin:0">' + esc(v.definition?.description || '') + '</p></div>'
        ).join('') || '<p class="quiet">暂无版本历史。</p>';
      });
    } else if (tab === 'rubric') {
      const rows = await api('v2/activities/' + encodeURIComponent(aid) + '/rubrics');
      panel.innerHTML = (rows.map(r =>
        '<article class="panel" style="margin-bottom:12px"><div class="card-head"><strong>' + esc(r.name) + ' <span class="quiet">v' + r.version + '</span></strong>' +
        '<span class="status info">' + (r.dimensions?.length || 0) + ' 个维度</span></div>' +
        '<details class="fold-raw"><summary>查看维度定义</summary><pre>' + esc(JSON.stringify(r.dimensions, null, 2)) + '</pre></details>' +
        '<div class="action-row"><button type="button" class="btn-secondary" data-tm-edit-rubric="' + esc(r.id) + '">编辑</button></div></article>'
      ).join('') || '<section class="panel"><p class="quiet">暂无评价量规。</p></section>') +
      manageFormCard('创建或编辑量规',
        manageField('name', '量规名称') +
        manageArea('dimensions', '维度 JSON', JSON.stringify([
          { name: '学生自主性', levels: ['待形成', '有初步表现', '能独立说明'] },
          { name: '认知复杂性', levels: ['待形成', '有初步表现', '能独立说明'] },
          { name: '文献调研与使用', levels: ['待形成', '有初步表现', '能独立说明'] },
          { name: '理论和方法迁移', levels: ['待形成', '有初步表现', '能独立说明'] },
        ], null, 2)),
        'rubric');
      panel.querySelectorAll('[data-tm-edit-rubric]').forEach(b => b.onclick = () => {
        const r = rows.find(x => x.id === b.dataset.tmEditRubric);
        const f = panel.querySelector('[data-manage-submit="rubric"]');
        f.elements.name.value = r.name;
        f.elements.dimensions.value = JSON.stringify(r.dimensions, null, 2);
        f.dataset.id = r.id;
        f.dataset.version = r.version;
        f.querySelector('button[type=submit]').textContent = '保存新版本';
        f.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    } else if (tab === 'feedback') {
      if (!pid) { panel.innerHTML = '<section class="panel"><p class="quiet">暂无学生项目。</p></section>'; return; }
      const c = await api('v2/projects/' + encodeURIComponent(pid) + '/context');
      const b = c.branches.find(x => x.status === 'ACTIVE') || c.branches[0];
      if (!b) { panel.innerHTML = '<section class="panel"><p class="quiet">暂无研究分支。</p></section>'; return; }
      const rows = await api('v2/feedback?branch_id=' + encodeURIComponent(b.id));
      panel.innerHTML = '<section class="panel" style="margin-bottom:12px"><h3>' + esc(b.name) + ' · 教师反馈</h3>' +
        (rows.map(f => '<div class="sub-card"><p style="margin:0 0 6px">' + esc(f.content) + '</p><small class="quiet">' + esc(f.created) + '</small></div>').join('') || '<p class="quiet">暂无反馈记录。</p>') +
        '</section>' +
        manageFormCard('新增反馈', manageField('branch_id', '分支', b.id) + manageField('target_ref', '关联目标', 'branch') + manageArea('content', '反馈内容'), 'feedback');
    } else if (tab === 'analysis') {
      if (!pid) { panel.innerHTML = '<section class="panel"><p class="quiet">暂无学生项目。</p></section>'; return; }
      const [c, rubrics, reports] = await Promise.all([
        api('v2/projects/' + encodeURIComponent(pid) + '/context'),
        api('v2/activities/' + encodeURIComponent(aid) + '/rubrics'),
        api('v2/learning-analyses?project_id=' + encodeURIComponent(pid)),
      ]);
      const stageChoices = c.branches.flatMap(b => b.stages).filter((s, i, a) => a.findIndex(x => x.stage === s.stage) === i);
      panel.innerHTML = (reports.map(r =>
        '<article class="panel" style="margin-bottom:12px"><div class="card-head"><strong>分析报告 <span class="quiet">' + esc(r.created) + '</span></strong>' + manageBadge(r.status) + '</div>' +
        '<p>量规 v' + r.rubric_version + ' · ' + r.evidence_refs.length + ' 条证据</p>' +
        '<details class="fold-raw"><summary>查看分析详情</summary><pre>' + esc(JSON.stringify(r.result, null, 2)) + '</pre></details></article>'
      ).join('') || '<section class="panel"><p class="quiet">暂无学习分析报告。</p></section>') +
      manageFormCard('按需生成学习过程分析',
        '<label>分支<select name="branch_id">' + c.branches.map(b => '<option value="' + esc(b.id) + '">' + esc(b.name) + ' · ' + esc(MANAGE_STATUS[b.status]?.[1] || b.status) + '</option>').join('') + '</select></label>' +
        '<label>量规<select name="rubric_id">' + rubrics.map(r => '<option value="' + esc(r.id) + '">' + esc(r.name) + ' · v' + r.version + '</option>').join('') + '</select></label>' +
        '<div class="utility-form-grid">' + manageField('from_date', '开始日期（可选）', '', 'date', false) + manageField('to_date', '结束日期（可选）', '', 'date', false) + '</div>' +
        '<label>阶段范围<select name="stage_ids" multiple>' + stageChoices.map(s => '<option value="' + esc(s.stage) + '">' + esc(s.definition.name) + '</option>').join('') + '</select></label>',
        'analysis', '生成分析');
    } else if (tab === 'history') {
      if (!pid) { panel.innerHTML = '<section class="panel"><p class="quiet">暂无学生项目。</p></section>'; return; }
      const rows = await api('projects/' + encodeURIComponent(pid) + '/discussions');
      panel.innerHTML = rows.conversations.map(c =>
        '<article class="panel" style="margin-bottom:12px"><div class="card-head"><strong>' + esc(c.title || c.thread_id) + '</strong><span class="status info">' + c.messages.length + ' 条消息</span></div>' +
        '<p class="quiet">' + esc(c.branch_id || '旧版未归属') + ' · ' + esc(c.stage_instance_id || '阶段未归属') + '</p>' +
        '<details class="fold-raw"><summary>查看已授权同步消息</summary><div>' + c.messages.map(m =>
          '<div class="sub-card"><div class="card-head"><strong>' + esc(m.role) + '</strong><span class="quiet">' + esc(m.time) + '</span></div><p style="margin:0;white-space:pre-wrap">' + esc(m.text) + '</p></div>'
        ).join('') + '</div></details></article>'
      ).join('') || '<section class="panel"><p class="quiet">暂无已登记的教学对话。</p></section>';
    }
  } catch (err) {
    panel.innerHTML = '<section class="panel"><p class="error">' + esc(err.message) + '</p></section>';
  }
}

document.addEventListener('submit', async e => {
  const f = e.target;
  const kind = f?.dataset?.manageSubmit;
  if (!kind) return;
  e.preventDefault();
  const aid = document.getElementById('tm-activity')?.value || state.activity;
  const pid = document.getElementById('tm-project')?.value || state.manageProject;
  try {
    const d = Object.fromEntries(new FormData(f));
    if (kind === 'stage') {
      d.activity_id = aid;
      d.position = Number(d.position);
      d.enabled = d.enabled === 'true';
      if (f.dataset.id) { d.id = f.dataset.id; d.version = Number(f.dataset.version); }
      await api('v2/activities/' + encodeURIComponent(aid) + '/stages' + (d.id ? '/' + encodeURIComponent(d.id) : ''), d);
    } else if (kind === 'template') {
      d.activity_id = aid;
      d.schema = JSON.parse(d.schema);
      d.stage_ids = Array.from(f.elements.stage_ids.selectedOptions, x => x.value);
      d.ui_schema = {};
      if (f.dataset.id) { d.id = f.dataset.id; d.version = Number(f.dataset.version); }
      await api('v2/worksheet-templates', d);
    } else if (kind === 'skill') {
      d.activity_id = aid;
      d.references = JSON.parse(d.references || '[]');
      d.stage_ids = Array.from(f.elements.stage_ids.selectedOptions, x => x.value);
      d.enabled = d.enabled === 'true';
      if (f.dataset.id) { d.id = f.dataset.id; d.version = Number(f.dataset.version); }
      await api('v2/skills', d);
    } else if (kind === 'rubric') {
      d.dimensions = JSON.parse(d.dimensions);
      if (f.dataset.id) { d.id = f.dataset.id; d.version = Number(f.dataset.version); }
      await api('v2/activities/' + encodeURIComponent(aid) + '/rubrics', d);
    } else if (kind === 'feedback') {
      await api('v2/feedback', d);
    } else if (kind === 'analysis') {
      d.project_id = pid;
      d.stage_ids = Array.from(f.elements.stage_ids.selectedOptions, x => x.value);
      const out = await api('v2/learning-analyses', d);
      if (out.status !== 'COMPLETE' && out.error) throw Error(out.error);
    } else if (kind === 'decision') {
      await api('v2/review-requests/' + encodeURIComponent(f.dataset.id), d);
    }
    notify('已保存');
    await renderTeacherManage();
  } catch (err) {
    notify(err.message);
  }
});
