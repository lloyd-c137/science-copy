// Fresh, disposable loopback demo database only. Screenshots use real service responses.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base='http://127.0.0.1:8876';
const password=process.env.DEMO_PASSWORD;
const out=process.env.SCREEN_DIR;
async function main(){
  assert(password && out,'Set DEMO_PASSWORD and SCREEN_DIR');
  const browser=await chromium.launch({channel:'chrome'});
  const errors=[];
  async function account(username){
    const page=await (await browser.newContext({viewport:{width:1280,height:960},baseURL:base})).newPage();
    page.setDefaultTimeout(6000);
    page.on('pageerror',err=>errors.push(err.message));
    assert.equal((await (await page.request.get('/api/me')).json()).demo,true);
    await page.goto('/manage.html');
    await page.fill('[name=username]',username);
    if(username==='student'){
      await page.fill('[name=password]','invalid-test-input');
      await page.click('form[data-submit=login] button');
      await page.getByText('账号或密码不正确。',{exact:true}).waitFor();
    }
    await page.fill('[name=password]',password);
    await page.click('form[data-submit=login] button');
    await page.waitForSelector('#project');
    return page;
  }
  const shot=(page,id)=>page.screenshot({path:out+'/'+id+'.png',fullPage:true});
  try{
    const t=await account('teacher'),s=await account('student');
    const pid=await s.inputValue('#project');
    const context=async()=> (await (await s.request.get('/api/v2/projects/'+pid+'/context')).json()).active_branch;
    const b=await context();
    assert.equal(b.requests.length,0,'Use a new demo DB');
    const instruction=async(...args)=>s.evaluate(args=>CodexStart.instruction(...args),args);
    const message=await instruction(base);
    await assert.rejects(instruction('https://wrong.example'));
    assert.equal(await instruction(base,'x&token=abc','other'),message);
    assert.ok((await instruction(base,pid,b.id)).includes(b.id));
    await s.context().grantPermissions(['clipboard-read','clipboard-write']);
    // A headless Chrome external-protocol dialog can swallow subsequent mouse clicks.
    const branchPage=await s.context().newPage();
    await branchPage.goto('/manage.html');
    await branchPage.click('[data-coach]');
    await branchPage.locator('#codex-request button').evaluate(el=>el.click());
    await branchPage.locator('#codex-request').filter({hasText:'已复制'}).waitFor();
    assert.equal(await branchPage.evaluate(()=>navigator.clipboard.readText()),await instruction(base,pid,b.id));
    await branchPage.close();
    await s.bringToFront();
    await s.click('a[href="/agent-connections.html"]');
    const state=msg=>s.locator('#state').filter({hasText:msg}).waitFor();
    await state('尚未连接');
    await s.reload();await state('尚未连接');
    await shot(s,'01-start');
    const launch=await s.context().newPage();
    await launch.goto('/agent-connections.html');
    const cdp=await s.context().newCDPSession(launch);
    await cdp.send('Page.enable');
    const links=[];
    cdp.on('Page.frameRequestedNavigation',e=>{if(e.url.startsWith('codex:'))links.push(e.url)});
    await launch.click('#launch');
    await launch.locator('#launch').evaluate(el=>el.click());
    await launch.waitForSelector('#request button');
    assert.deepEqual(links,['codex://new?prompt='+encodeURIComponent(message)]);
    assert.equal(new URL(links[0]).searchParams.get('prompt'),message);
    assert.equal(await launch.textContent('#state'),'尚未连接');
    await shot(launch,'01-request');
    await launch.close();
    await s.bringToFront();
    await s.click('#setup>summary');
    await s.click('#fallback>summary');
    await s.click('#copy');
    await s.locator('#copied').filter({hasText:'已复制'}).waitFor();
    assert.equal(await s.evaluate(()=>navigator.clipboard.readText()),message);
    await shot(s,'01-help');
    await s.reload();await state('尚未连接');
    // Only status rendering failures and transitions are simulated. No OAuth or sync credentials.
    await s.route('**/api/agents',route=>route.abort(),{times:1});
    await s.click('#retry');await state('暂时无法核验');
    await s.route('**/api/agents',route=>route.fulfill({status:503,json:{}}),{times:1});
    await s.click('#retry');await state('暂时无法核验');
    await s.click('#retry');await state('尚未连接');
    const agent={id:'fixture',name:'Test',created:1,scopes:['research:read']};
    await s.route('**/api/agents',route=>route.fulfill({json:[agent]}));
    await s.route('**/api/agents/fixture/sync-status',route=>route.fulfill({json:{pending:[],grants:[]}}));
    await s.click('#retry');await state('待核验');
    agent.verified_at=1;
    await s.reload();await state('只读');
    agent.scopes=[];
    await s.click('#retry');await state('授权已过期');
    agent.scopes=['research:write'];
    await s.click('#retry');await state('权限不足');
    agent.scopes=['research:read'];
    agent.revoked=2;
    await s.click('#retry');await state('授权已撤销');
    agent.revoked=null;agent.scopes.push('research:write');
    await s.click('#retry');await state('已连接');
    assert.equal(await s.locator('#setup').evaluate(x=>x.open),false);
    await s.unrouteAll();
    await t.goto('/agent-connections.html');await t.getByText('教师工作台',{exact:true}).waitFor();
    await t.click('#go');await t.waitForSelector('#activity');
    const res=await t.request.post('/api/v2/worksheet-templates',{data:{
      name:'观察记录',description:'写下观察及依据',activity_id:await t.inputValue('#activity'),
      schema:{fields:[{id:'note',type:'long_text',label:'我的观察',required:true}]},stage_ids:[b.current_stage]}});
    assert.equal(res.status(),200);
    await s.click('#go');
    const save=async(sel,value)=>{
      await s.fill(sel+' textarea',value);
      const saved=s.waitForResponse(r=>r.url().endsWith('/worksheets')&&r.request().method()==='POST');
      await s.click(sel+' button');assert.equal((await saved).status(),200);
    };
    await save('form[data-sheet]','午间东侧队伍更长。');
    await s.waitForSelector('[data-edit-sheet]');
    await shot(s,'02-work');
    async function apply(reflection){
      await s.fill('form[data-submit=request] textarea',reflection);
      const sent=s.waitForResponse(r=>r.url().endsWith('/requests'));
      await s.click('form[data-submit=request] button');assert.equal((await sent).status(),200);
      await t.selectOption('#project',pid);
      await t.click('[data-tab=review]');
      await t.waitForSelector('form[data-submit=decision]');
    }
    await apply('我想比较两侧排队人数，还没有记录日期。');
    const f=t.locator('form[data-submit=decision]');
    await f.locator('select').selectOption('REJECTED');
    assert.equal(await f.evaluate(x=>x.checkValidity()),false);
    await f.locator('[name=reason]').fill('缺少记录时间');
    await f.locator('[name=improvement]').fill('补充同一时点的比较');
    async function decide(){
      const response=t.waitForResponse(r=>r.request().method()==='POST'&&r.url().includes('/review-requests/'));
      await f.locator('button').click();assert.equal((await response).status(),200);
      await t.waitForSelector('[data-edit-stage]');
    }
    await decide();
    await s.reload();await s.getByText(/补充同一时点/).waitFor();
    await shot(s,'03-feedback');
    await s.click('[data-edit-sheet]');
    await save('form[data-wid]','周一中午十二点，东侧六人，西侧三人。');
    await s.getByText('修订 2',{exact:true}).waitFor();
    await apply('补了同一时点的比较。还需要观察其他日期。');
    for(const version of [1,2])await t.click('[data-version="'+version+'"][data-sheet-id] summary');
    await t.locator('[data-sheet-id][data-version="1"] pre').filter({hasText:'午间东侧'}).waitFor();
    await t.locator('[data-sheet-id][data-version="2"] pre').filter({hasText:'周一中午'}).waitFor();
    await shot(t,'04-review');
    await decide();
    await s.reload();
    const next=await context();
    assert.notEqual(next.current_stage,b.current_stage);
    assert.deepEqual(next.requests.map(x=>x.status),['APPROVED','REJECTED']);
    await s.waitForSelector('#sheet-area section');
    await shot(s,'05-next');
    // The homepage also loads the legacy evidence formatter. Verify both revisions there.
    await t.goto('/');
    await t.getByText('审阅与学情',{exact:true}).first().click();
    await t.locator('[data-action=manage-tab][data-key=review]').first().click();
    await t.selectOption('#tm-project',pid);
    for(const [version,text] of [[1,'午间东侧'],[2,'周一中午']]){
      const item=t.locator('[data-version="'+version+'"][data-sheet-id]');
      await item.locator('summary').click();
      await item.locator('pre').filter({hasText:text}).waitFor();
    }
    assert.deepEqual(errors,[]);
    console.log('PASS onboarding (status fixtures), live worksheet v1/v2, reject, revise, resubmit, approve, next stage');
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
