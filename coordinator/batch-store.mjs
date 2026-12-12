// Coordinator-only GitHub Contents adapter for the NEW disposable epoch. Never import in Chrome.
import {createHash} from 'node:crypto';
import {validate} from './cloud-batch.mjs';
const BASE='https://api.github.com/repos/Dannymor94/autoLoop/contents/cloud-batch.json';
export const BRANCH='smoke/al-514-batch-2';
const req=(ok,code)=>{if(!ok)throw Error(code)};
const hex=s=>typeof s==='string'&&/^[a-f0-9]{40}$/.test(s);
export function gitBlob(bytes){return createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex')}
// Caller supplies a trusted coordinator token, not callback data. No live writer is activated by import.
export function createBatchStore({token,fetcher=fetch,allowWrites=false}={}){
 req(typeof token==='string'&&token.length>0&&!/[\r\n]/.test(token),'TOKEN_REQUIRED');
 const headers={Accept:'application/vnd.github+json',Authorization:'Bearer '+token,'X-GitHub-Api-Version':'2022-11-28','Cache-Control':'no-cache'};
 const options={cache:'no-store',credentials:'omit',redirect:'error'};
 async function read(){
  const r=await fetcher(BASE+'?ref='+BRANCH,{...options,headers,signal:AbortSignal.timeout(15000)});req(r.ok,'READ_HTTP_'+r.status);
  const x=await r.json();req(x?.type==='file'&&x.path==='cloud-batch.json'&&x.encoding==='base64'&&hex(x.sha)&&typeof x.content==='string'&&x.content.length<=48000,'BAD_BLOB');
  const base64=x.content.replace(/\s/g,'');req(/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(base64),'BAD_ENCODING');
  const bytes=Buffer.from(base64,'base64');req(bytes.length<=36000&&bytes.toString('base64')===base64&&gitBlob(bytes)===x.sha,'BAD_BLOB');
  const snapshot=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));await validate(snapshot);return {blob:x.sha,snapshot};
 }
 async function cas(expectedBlob,next){
  req(allowWrites===true,'WRITE_DISABLED');req(hex(expectedBlob),'BAD_BLOB');await validate(next);
  const bytes=Buffer.from(JSON.stringify(next,null,2)+'\n','utf8');req(bytes.length<=36000,'PAYLOAD_TOO_LARGE');
  const body={branch:BRANCH,sha:expectedBlob,message:'test(AL-514): bounded cloud epoch transition',content:bytes.toString('base64')};
  // One attempt, no retries or blind unlock. CAS result is reconciled by applyOnce.
  const r=await fetcher(BASE,{...options,method:'PUT',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(15000)});
  req(r.ok,'CAS_HTTP_'+r.status);const x=await r.json();req(x?.content?.sha===gitBlob(bytes)&&hex(x?.commit?.sha),'CAS_RESPONSE_UNVERIFIED');
 }
 return Object.freeze({read,cas});
}
