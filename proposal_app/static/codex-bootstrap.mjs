// Run once by Codex from the trusted guide, never by the browser. No daemon or token handling.
import {createHash, randomUUID} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {lstatSync, mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {homedir} from 'node:os';
import {join, resolve} from 'node:path';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
function stat(path) {
  try { return lstatSync(path); }
  catch (err) { if (err.code !== 'ENOENT') throw err; }
}
function put(path, data, update) {
  const tmp = update ? path + '.' + randomUUID() : path;
  writeFileSync(tmp, data, {flag:'wx',mode:0o600});
  if (update) renameSync(tmp,path);
}

async function install(origin) {
  const source = origin + '/skills/research-tutor/SKILL.md';
  const target = join(homedir(),'.agents','skills','research-tutor');
  const legacy = join(process.env.CODEX_HOME || join(homedir(),'.codex'),'skills','research-tutor');
  const dir = stat(legacy) ? legacy : target;
  if ((dir === legacy && stat(target) && resolve(target)!==resolve(legacy)) ||
      (stat(dir) && !stat(dir).isDirectory())) return 'preserved';
  const file=join(dir,'SKILL.md'), receipt=join(dir,'.science-copy.sha256');
  const update=!!stat(dir);
  let prior;
  if (update) {
    if (!stat(file)?.isFile() || !stat(receipt)?.isFile()) return 'preserved';
    prior=readFileSync(file,'utf8');
    if (!prior.includes('\nmanaged-by: science-copy\n') || !prior.includes('\nsource: '+source+'\n') ||
        hash(prior)!==readFileSync(receipt,'utf8').trim()) return 'preserved';
  }
  const response=await fetch(source,{redirect:'error',signal:AbortSignal.timeout(12000)});
  if(!response.ok) throw Error();
  const content=await response.text();
  const header=content.split('\n---\n')[0].split('\n');
  if(content.length>64000 || header[0]!=='---' || !header.includes('name: research-tutor') ||
     !header.includes('managed-by: science-copy') || !header.includes('source: '+source)) throw Error();
  if (content===prior) return 'unchanged';
  if(!update) mkdirSync(dir,{recursive:true,mode:0o700});
  if(update && readFileSync(file,'utf8')!==prior) return 'preserved';
  put(file,content,update);
  put(receipt,hash(content)+'\n',update);
  return update?'updated':'installed';
}

function servers() {
  return JSON.parse(execFileSync('codex',['mcp','list','--json'],{
    encoding:'utf8',timeout:30000,stdio:['ignore','pipe','ignore']
  }));
}
async function bootstrap(origin) {
  const url=new URL(origin);
  if(url.origin!==origin || !(url.protocol==='https:' ||
      (url.protocol==='http:' && ['localhost','127.0.0.1','[::1]'].includes(url.hostname)))) throw Error();
  const endpoint=origin+'/mcp';
  const rows=servers();
  const matches=rows.filter(r=>r.transport?.url===endpoint);
  // Do not add a second server beside an ambiguous configuration for this resource.
  for(const row of rows) {
    if(!row.transport?.url || row.transport.url===endpoint) continue;
    const other=new URL(row.transport.url);
    if(other.origin===origin && other.pathname.replace(/\/+$/,'')==='/mcp') return {connection:'conflict'};
  }
  const name='proposal-coach';
  if(matches.length>1 || (!matches.length && rows.some(r=>r.name===name))) return {connection:'conflict'};
  const existing=matches[0];
  if(existing && (!existing.enabled || existing.transport.bearer_token_env_var ||
      existing.transport.http_headers || existing.transport.env_http_headers ||
      !/^[a-zA-Z0-9_][a-zA-Z0-9_-]*$/.test(existing.name))) return {connection:'conflict'};
  const skill=await install(origin);
  if(!existing) {
    // Native add can start OAuth. Never retry automatically on denial, timeout or cancellation.
    execFileSync('codex',['mcp','add',name,'--url',endpoint],{stdio:'ignore',timeout:300000});
  }
  const row=existing || servers().find(r=>r.name===name && r.transport?.url===endpoint);
  if(!row) throw Error();
  return {skill,server:row.name,connection:existing?'reuse':'added',auth:row.auth_status};
}

try { console.log(JSON.stringify(await bootstrap(process.argv[2]))); }
catch { console.error('未完成接入。请检查网络、客户端权限或授权结果，保留已有配置。'); process.exitCode=1; }
