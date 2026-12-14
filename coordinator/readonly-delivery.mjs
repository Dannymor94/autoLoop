// Interactive synthetic-only acceptance. No automatic chat wake, write, or human
// authentication here. Trusted interactive host must explicitly authorize the exact plan.
import {validatePair,control} from './readonly-dispatch.mjs';
import {resultIdentity,hash,PROJECTS,EPOCH} from './cloud-batch.mjs';
import {verifyDispatch} from './readonly-dispatch-evidence.mjs';
const req=(ok,code)=>{if(!ok)throw Error(code)};
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join(',')===k;
const clone=x=>structuredClone(x);
export async function makeDeliveryPlan({head,pair}){
 req(hex(head,40),'BAD_HEAD');await validatePair(pair);
 req(!pair.ledger.stopped&&!pair.journal.records.some(t=>t.state==='RESERVED'),'STOPPED_OR_UNRESOLVED');
 const items=[];
 for(const p of pair.ledger.projects){
  if(p.paused)continue;
  const r=p.rounds.find(x=>x.state==='RESULT');if(!r)continue;
  const identity=await resultIdentity(pair.ledger,p.id,r.round);
  const t=pair.journal.records.find(x=>x.project===p.id&&x.round===r.round);
  req(t?.state==='PUBLISHED','MISSING_PUBLICATION');
  items.push({identity,ticket_id:t.id,job_id:t.publication.job_id});
 }
 req(items.length>0&&items.length<=PROJECTS.length,'NO_ELIGIBLE_RESULT');
 const payload={schema:1,scope:'AL514_SYNTHETIC_DELIVERY_ONLY',epoch:EPOCH,head,items};
 const digest=await hash(payload);
 return {...payload,digest,confirmation:'AL514 OWNER CONFIRM DELIVERED '+head+' '+digest};
}
export function expectedCallback(i){
 return 'AUTOLOOP AL-514 BATCH CALLBACK epoch='+i.epoch+' project='+i.project+' round='+i.round+' input='+i.input_commit+' run='+i.run_id+' attempt='+i.run_attempt+' digest='+i.result_sha256+'. Synthetic only; independently verify fixed batch ledger and exact run evidence. No execution, ACK, queue advancement or merge without separately authorized central acceptance.';
}
// Host sees actual user attestation separately from callback. A bare "go", screenshot,
// preview, or owner-origin GitHub push cannot authorize this operation. This interface
// trusts the injected host; do not expose it directly as a browser/HTTP endpoint.
export async function planDelivered({current,plan,callbacks,reader,approvedCommit,authorize}){
 const canonical=await makeDeliveryPlan(current);
 req(eq(plan,canonical),'STALE_DELIVERY_PLAN');
 req(Array.isArray(callbacks)&&callbacks.length===plan.items.length&&new Set(callbacks).size===callbacks.length&&plan.items.every(x=>callbacks.includes(expectedCallback(x.identity))),'CALLBACK_SET_MISMATCH');
 req(typeof authorize==='function','INTERACTIVE_AUTHORIZER_REQUIRED');
 const a=await authorize(clone(plan));
 req(keys(a,'confirmation,owner_id,source')&&a.source==='TRUSTED_INTERACTIVE_OWNER_ATTESTATION'&&a.owner_id===129791508&&a.confirmation===plan.confirmation,'OWNER_ATTESTATION_REQUIRED');
 // Independent verification of original execution, not just of the published row.
 let next=clone(current.pair);
 for(const item of plan.items){
  const i=item.identity,t=current.pair.journal.records.find(x=>x.id===item.ticket_id);
  const [l,j]=await Promise.all([reader.file('cloud-batch.json',i.input_commit),reader.file('dispatch-journal.json',i.input_commit)]);
  req(hex(l?.sha,40)&&hex(j?.sha,40)&&typeof l.content==='string'&&typeof j.content==='string'&&l.content.length<=36000&&j.content.length<=36000,'BAD_HISTORICAL_INPUT');
  const input={ledger:JSON.parse(l.content),journal:JSON.parse(j.content)};
  await validatePair(input);await validatePair(current.pair,input);
  const proof=await verifyDispatch({reader,approvedCommit,claimCommit:i.input_commit,current:input,runId:i.run_id});
  req(proof.ticket_id===item.ticket_id&&proof.job_id===item.job_id&&proof.project===i.project&&proof.round===i.round&&proof.input_commit===i.input_commit&&proof.run_attempt===i.run_attempt&&proof.sha256===i.result_sha256&&t.publication.job_id===proof.job_id,'EXECUTION_PROOF_CHANGED');
  const evidenceSha256=await hash({proof,plan_digest:plan.digest,approval:a});
  const receiptId=await hash({identity:i,head:current.head,plan_digest:plan.digest,evidenceSha256});
  next=await control(next,{type:'ACCEPT',project:i.project,round:i.round,identity:i,ownerConfirmed:true,ownerId:a.owner_id,receiptId,evidenceSha256});
 }
 return validatePair(next,current.pair);
}
