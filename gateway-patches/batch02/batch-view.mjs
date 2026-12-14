// Fixed synthetic cloud epoch, no write or browser submission authority.
import {validate,resultIdentity,PROJECTS} from './cloud-batch.mjs';
export const BATCH_SOURCE='https://api.github.com/repos/Dannymor94/autoLoop/contents/cloud-batch.json?ref=smoke/al-514-batch-2';
const require=(ok,code)=>{if(!ok)throw Error(code)};
export const receiptKey=i=>`${i.project}:${i.round}`;
export function sameBatchIdentity(a,b){return !!a&&!!b&&Object.keys(a).sort().join(',')==='epoch,input_commit,project,result_sha256,round,run_attempt,run_id'&&Object.keys(b).sort().join(',')===Object.keys(a).sort().join(',')&&Object.keys(a).every(k=>a[k]===b[k]);}
export async function fetchBatch(old,fetcher){
 if(old)await validate(old);
 const r=await fetcher(BATCH_SOURCE,{cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(12000),headers:{Accept:'application/vnd.github+json'}});
 if(!r.ok)throw Error('HTTP_'+r.status);
 const x=await r.json();require(x?.encoding==='base64'&&typeof x.content==='string'&&x.content.length<=48000&&/^[a-f0-9]{40}$/.test(x.sha),'BAD_BLOB');
 const q=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(atob(x.content.replace(/\s/g,'')),c=>c.charCodeAt(0))));
 return validate(q,old);
}
export async function batchProjects(q,{registry,config,fresh,receipts={}}){
 if(q)await validate(q);
 return Promise.all(PROJECTS.map(async alias=>{
  const p=q?.projects.find(p=>p.id===alias),rounds=p?.rounds??[],r=rounds.find(r=>r.state==='RESULT'),disabled=config.disabled.includes(alias),paused=config.paused||!!q?.stopped||!!p?.paused;
  const identity=fresh&&!disabled&&!paused&&r?await resultIdentity(q,alias,r.round):null;
  return {alias,bound:!!registry[alias],disabled,paused,state:paused?'PAUSED':disabled?'DISABLED':!fresh?'UNVERIFIED':rounds.every(r=>r.state==='ACKED')?'ACKED':rounds.find(r=>r.state!=='ACKED')?.state??'WAITING',acked:rounds.filter(r=>r.state==='ACKED').length,total:rounds.length,identity,reserved:!!(identity&&Object.hasOwn(receipts,receiptKey(identity)))};
 }));
}
export async function prepareBatchHandoff({preview,snapshot,checkedAt,now,config,stopped,enabled,routeMatches,documentMatches,receiptExists,error}){
 require(stopped===false&&enabled===true,'STOPPED');
 require(!error&&Number.isSafeInteger(now)&&Number.isSafeInteger(checkedAt)&&checkedAt<=now&&now-checkedAt<180000,'STALE_OBSERVATION');
 require(routeMatches===true&&documentMatches===true,'ROUTE_CHANGED');require(receiptExists===false,'RECONCILE_REQUIRED');
 await validate(snapshot);const p=snapshot.projects.find(p=>p.id===preview?.project);
 require(p&&!snapshot.stopped&&!p.paused&&!config.paused&&!config.disabled.includes(p.id),'STOPPED');
 const identity=await resultIdentity(snapshot,p.id,preview.round);require(sameBatchIdentity(identity,preview),'IDENTITY_CHANGED');
 const text=`AUTOLOOP AL-514 BATCH CALLBACK epoch=${identity.epoch} project=${identity.project} round=${identity.round} input=${identity.input_commit} run=${identity.run_id} attempt=${identity.run_attempt} digest=${identity.result_sha256}. Synthetic only; independently verify fixed batch ledger and exact run evidence. No execution, ACK, queue advancement or merge without separately authorized central acceptance.`;
 return {identity,text,state:'PREPARED_NOT_SENT'};
}
