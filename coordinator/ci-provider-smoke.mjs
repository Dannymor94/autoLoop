// Real provider compatibility smoke against an EXISTING, read-only legacy result.
// No credentials printed; no writes, no owner ACK, no new queue or rerun.
import assert from 'node:assert/strict';
import {collectEvidence} from './al514-evidence-reader.mjs';
import {createEvidenceReader} from './batch-github-reader.mjs';
import {gitBlob} from './batch-store.mjs';
import {validate} from '../browser-loop/core.mjs';
import {deliveryIdentity,matchesIdentity} from '../browser-loop/delivery-identity.mjs';
import {ackText} from '../browser-loop/acceptance.mjs';
import {writeFile} from 'node:fs/promises';
const repo='Dannymor94/autoLoop',branch='smoke/al-514-chat-loop',commit='5f3aadafde113928f35ca3f8f7bf88c51c702255',run=46966001364;
const base='https://api.github.com/repos/'+repo;
const identity={repository:repo,branch,path:'loop-state.json',epoch:'al514-loop-1',revision:3,round:1,input_commit:commit,run_id:run,run_attempt:1,result_sha256:'8cf925f1dce9d93e95f3d67288e388d219ab6e80c0d1314e23cfffc0d7ee32b2'};
const token=process.env.GITHUB_TOKEN;
assert.ok(token,'READ_TOKEN_REQUIRED');
const opts={headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Cache-Control':'no-cache'},cache:'no-store',credentials:'omit',redirect:'error'};
async function get(path){
 const r=await fetch(base+path,{...opts,signal:AbortSignal.timeout(20000)});
 if(!r.ok)throw Error('READ_HTTP_'+r.status);
 return r.json();
}
const files=new Set(['.github/workflows/al514-chat-loop.yml','scripts/chat_loop.py','scripts/browser_queue.py','tests/test_chat_loop.py','loop-state.json']);
const provider=createEvidenceReader({token});
const reader={
 async file(path,ref){
  assert.ok(files.has(path)&&(ref===commit||(path==='loop-state.json'&&ref===branch)),'FILE_SCOPE');
  const f=await get('/contents/'+path+'?ref='+encodeURIComponent(ref));
  assert.ok(f.type==='file'&&f.path===path&&f.encoding==='base64'&&typeof f.content==='string'&&f.content.length<150000,'BAD_FILE');
  const b64=f.content.replace(/\s/g,'');const bytes=Buffer.from(b64,'base64');
  assert.equal(bytes.toString('base64'),b64,'BAD_ENCODING');
  assert.equal(gitBlob(bytes),f.sha,'BAD_BLOB');
  return {sha:f.sha,content:new TextDecoder('utf-8',{fatal:true}).decode(bytes)};
 },
 async json(path){
  assert.ok(path==='/actions/runs/'+run+'/attempts/1'||path==='/actions/runs/'+run+'/attempts/1/jobs?per_page=100'||path==='/issues/30'||/^\/issues\/30\/comments\?per_page=100&page=(?:[1-9]|1[01])$/.test(path),'READ_SCOPE');
  return get(path);
 },
 async log(id){assert.equal(id,143767089432,'JOB_SCOPE');return provider.log(id);}
};
try{
 const e=await collectEvidence(identity,reader);
 await validate(e.input);await validate(e.current,e.input);
 assert.ok(matchesIdentity(deliveryIdentity(e.current),identity),'IDENTITY_CHANGED');
 assert.equal(e.blob,'b8e06ede21312ff9dd6e735e0dd74b0398f458ac','LEGACY_BLOB_CHANGED');
 const reviews=await provider.approvals(run);assert.ok(Array.isArray(reviews),'BAD_APPROVAL_HISTORY');
 const report={status:'PASS',scope:'REAL_GITHUB_READ_ONLY',run_id:run,attempt:1,blob:e.blob,identity_verified:true,pinned_sources:4,successful_jobs:e.jobs.map(j=>({id:j.id,name:j.name,conclusion:j.conclusion})),execute_result:e.executeResult,matching_owner_ack:e.comments.filter(c=>c.body===ackText(identity)).length,approval_records:reviews.length,live_write:false};
 await writeFile('provider-proof.json',JSON.stringify(report,null,2)+'\n');
 console.log('AL514_PROVIDER_PROOF '+JSON.stringify(report));
}catch(e){
 const reason=/^[A-Z0-9_]+$/.test(e?.message||'')?e.message:'PROVIDER_CHECK_FAILED';
 await writeFile('provider-proof.json',JSON.stringify({status:'FAIL',scope:'REAL_GITHUB_READ_ONLY',reason,live_write:false},null,2)+'\n');
 console.error('AL514_PROVIDER_STOP '+reason);
 process.exitCode=1;
}
