// Read-only trusted provider adapter, Node only. Fixed repository and exact endpoint families.
import {gitBlob} from './batch-store.mjs';
import {CODE_PATHS} from './batch-orchestrator.mjs';
const BASE='https://api.github.com/repos/Dannymor94/autoLoop';
const req=(ok,code)=>{if(!ok)throw Error(code)};
const hex=s=>typeof s==='string'&&/^[a-f0-9]{40}$/.test(s);
const positive=n=>Number.isSafeInteger(n)&&n>0;
const allowed=new Set([...CODE_PATHS,'cloud-batch.json','batch-command.json']);
function decode(x,max){
 req(x?.encoding==='base64'&&hex(x.sha)&&typeof x.content==='string'&&x.content.length<=Math.ceil(max/3)*4+max,'BAD_BLOB');
 const raw=x.content.replace(/\s/g,'');req(/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(raw),'BAD_ENCODING');
 const bytes=Buffer.from(raw,'base64');
 req(bytes.length<=max&&bytes.toString('base64')===raw&&gitBlob(bytes)===x.sha,'BAD_BLOB');
 return {sha:x.sha,content:new TextDecoder('utf-8',{fatal:true}).decode(bytes)};
}
export function createEvidenceReader({token,fetcher=fetch}={}){
 req(typeof token==='string'&&token.length>0&&!/[\r\n]/.test(token),'TOKEN_REQUIRED');
 const opts={cache:'no-store',credentials:'omit',redirect:'error',headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Cache-Control':'no-cache'}};
 async function get(path){
  const r=await fetcher(BASE+path,{...opts,signal:AbortSignal.timeout(15000)});
  req(r.ok,'READ_HTTP_'+r.status);return r.json();
 }
 async function file(path,ref){
  req(allowed.has(path)&&hex(ref),'BAD_FILE_SCOPE');
  const f=await get('/contents/'+path+'?ref='+ref);
  req(f?.type==='file'&&f.path===path,'BAD_FILE');
  return decode(f,100000);
 }
 async function blob(sha){req(hex(sha),'BAD_BLOB_SCOPE');const f=decode(await get('/git/blobs/'+sha),36000);req(f.sha===sha,'BAD_BLOB');return f;}
 async function run(id,attempt){req(positive(id)&&attempt===1,'BAD_RUN_SCOPE');return get('/actions/runs/'+id+'/attempts/1');}
 async function approvals(id){req(positive(id),'BAD_RUN_SCOPE');return get('/actions/runs/'+id+'/approvals');}
 async function jobs(id,attempt){req(positive(id)&&attempt===1,'BAD_RUN_SCOPE');return get('/actions/runs/'+id+'/attempts/1/jobs?per_page=100');}
 // GitHub returns a short-lived log download URL. Never forward the API Authorization
 // header to it. Redirect is handled explicitly; only the expected HTTPS artifact hosts.
 async function log(id){
  req(positive(id),'BAD_JOB_SCOPE');
  const r=await fetcher(BASE+'/actions/jobs/'+id+'/logs',{...opts,redirect:'manual',signal:AbortSignal.timeout(15000)});
  req(r.status===302,'BAD_LOG_REDIRECT');
  const location=r.headers.get('location');req(typeof location==='string'&&location.length<=8192,'BAD_LOG_REDIRECT');
  const u=new URL(location);
  // Current GitHub Actions logs use Azure Blob Storage; fail closed on provider changes.
  req(u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&/^[a-z0-9]+\.blob\.core\.windows\.net$/.test(u.hostname),'BAD_LOG_HOST');
  const downloaded=await fetcher(u.href,{cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(15000)});
  req(downloaded.ok,'LOG_HTTP_'+downloaded.status);
  req(downloaded.body&&typeof downloaded.body.getReader==='function','BAD_LOG_BODY');
  const reader=downloaded.body.getReader();let size=0;const chunks=[];
  try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;req(size<=2000000,'LOG_TOO_LARGE');chunks.push(Buffer.from(value));}}
  finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
  return new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks));
 }
 return Object.freeze({file,blob,run,jobs,log,approvals});
}
