// Isolated, preconfigured native client. No credentials, browser, or login required.
const {strict:assert}=require('node:assert');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'coach-start-'));
const origin='http://127.0.0.1:8876';
const script=path.resolve(__dirname,'static/codex-bootstrap.mjs');
const env={HOME:dir,USERPROFILE:dir,CODEX_HOME:path.join(dir,'.codex'),PATH:process.env.PATH};
const config=path.join(env.CODEX_HOME,'config.toml');
const skill=path.join(dir,'.agents/skills/research-tutor/SKILL.md');
const hash=text=>createHash('sha256').update(text).digest('hex');
const start=(url=origin)=>JSON.parse(execFileSync(process.execPath,[script,url],{
  env,cwd:dir,encoding:'utf8',stdio:['ignore','pipe','pipe'],timeout:15000
}));
try {
  fs.mkdirSync(env.CODEX_HOME);
  const original='mcp_oauth_credentials_store = "file"\n[mcp_servers.school]\nurl = "'+origin+'/mcp"\n';
  fs.writeFileSync(config,original);
  assert.throws(()=>start('http://example.org'));
  assert.throws(()=>start(origin+'/?key=invalid'));
  const first=start();
  assert.equal(first.server,'school');
  assert.equal(first.skill,'installed');
  const content=fs.readFileSync(skill,'utf8');
  const changed=fs.statSync(skill).mtimeMs;
  assert.equal(start().skill,'unchanged');
  assert.equal(fs.statSync(skill).mtimeMs,changed);
  const previous=content+'\nEarlier managed revision';
  fs.writeFileSync(skill,previous);
  fs.writeFileSync(path.join(path.dirname(skill),'.science-copy.sha256'),hash(previous));
  assert.equal(start().skill,'updated');
  assert.equal(fs.readFileSync(skill,'utf8'),content);
  fs.appendFileSync(skill,'private edit');
  assert.equal(start().skill,'preserved');
  assert.equal(fs.readFileSync(skill,'utf8'),content+'private edit');
  assert.equal(fs.readFileSync(config,'utf8'),original);
  const foreign=original.replace('school','proposal-coach').replace(origin,'https://school.invalid');
  fs.writeFileSync(config,foreign);
  assert.equal(start().connection,'conflict');
  assert.equal(fs.readFileSync(config,'utf8'),foreign);
  console.log('PASS origin checks, native alias reuse, managed install/update, local edits and conflicts');
}finally{fs.rmSync(dir,{recursive:true,force:true})}
