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
function reviewSubmissionEvidence(r){
  const snap=JSON.parse(r.snapshot);
  const title=snap.name||'申请记录';
  return `<h3>${esc(title)}</h3><p>${esc(snap.requirements)}</p>
    <p>${esc(r.reflection||r.reason)}</p>
    ${(snap.worksheets||[]).map(w=>`<details data-sheet-id="${esc(w.id)}" data-version="${esc(w.revision)}" data-branch-id="${esc(r.branch)}"><summary>提交时的工作簿 · 修订 ${esc(w.revision)}</summary><pre></pre></details>`).join('')}
    ${r.decision_reason?`<p>${r.decided_by==='system'?'系统退回':'决定理由'} · ${esc(r.decision_reason)}</p><p>改进建议 · ${esc(r.improvement)}</p>`:''}`;
}
