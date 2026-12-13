// Read-only Actions transport for the existing schema-2 browser ledger.
// Two files in ONE branch-head CAS: cloud-batch.json and dispatch-journal.json.
// No mutation of the original proof or dormant batch-2 from this pure module.
import {validate,transition,fixture,hash,PROJECTS,EPOCH} from './cloud-batch.mjs';
const req=(ok,code)=>{if(!ok)throw Error(code)};
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
const pos=n=>Number.isSafeInteger(n)&&n>0;
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join(',')===k;
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const clone=x=>structuredClone(x);
export const JOURNAL_SCHEMA=1;
export const emptyJournal=()=>({schema:JOURNAL_SCHEMA,epoch:EPOCH,revision:0,records:[]});
function row(q,p,r){return q.projects.find(x=>x.id===p)?.rounds[r-1]}
function taskKey(p,r){return p+':'+r}
export async function ticketId(base,project,round){req(hex(base,40)&&PROJECTS.includes(project)&&pos(round)&&round<=3,'BAD_TICKET');return hash({epoch:EPOCH,base_commit:base,project,round});}
export async function validatePair(pair,old=null){
 req(keys(pair,'journal,ledger'),'BAD_PAIR');const {journal:j,ledger:q}=pair;
 await validate(q,old?.ledger??null);
 req(keys(j,'epoch,records,revision,schema')&&j.schema===1&&j.epoch===EPOCH&&Number.isSafeInteger(j.revision)&&j.revision>=0&&Array.isArray(j.records)&&j.records.length<=9,'BAD_JOURNAL');
 let rev=0,active=0;const ids=new Set(),tasks=new Set(),runs=new Set();
 for(const [i,t] of j.records.entries()){
  req(keys(t,'base_commit,id,project,publication,round,state')&&hex(t.base_commit,40)&&PROJECTS.includes(t.project)&&pos(t.round)&&t.round<=3&&t.id===await ticketId(t.base_commit,t.project,t.round)&&!ids.has(t.id)&&!tasks.has(taskKey(t.project,t.round)),'BAD_TICKET');
  ids.add(t.id);tasks.add(taskKey(t.project,t.round));rev++;
  const r=row(q,t.project,t.round);
  if(t.state==='RESERVED'){
   active++;req(t.publication===null&&i===j.records.length-1&&r.state==='READY','BAD_RESERVATION');
  }else{
   req(t.state==='PUBLISHED','BAD_TICKET_STATE');rev++;
   const p=t.publication;req(keys(p,'input_commit,job_id,run_attempt,run_id,sha256')&&hex(p.input_commit,40)&&pos(p.job_id)&&pos(p.run_id)&&p.run_attempt===1&&hex(p.sha256,64)&&!runs.has(p.run_id),'BAD_PUBLICATION');runs.add(p.run_id);
   req(['RESULT','ACKED'].includes(r.state)&&r.claim.input_commit===p.input_commit&&r.claim.run_id===p.run_id&&r.claim.run_attempt===p.run_attempt&&r.result.sha256===p.sha256,'LEDGER_PUBLICATION_MISMATCH');
  }
  if(old&&i<old.journal.records.length){
   const prior=old.journal.records[i];req(t.id===prior.id&&t.base_commit===prior.base_commit&&t.project===prior.project&&t.round===prior.round&&(!prior.publication||eq(t,prior)),'JOURNAL_HISTORY_CHANGED');
  }
 }
 req(active<=1&&rev===j.revision,'BAD_JOURNAL_REVISION');
 for(const p of q.projects)for(const r of p.rounds){
  req(r.state!=='CLAIMED','LEGACY_CLAIM_NOT_ALLOWED');
  if(['RESULT','ACKED'].includes(r.state))req(j.records.some(t=>t.project===p.id&&t.round===r.round&&t.state==='PUBLISHED'),'MISSING_PUBLICATION');
 }
 if(old)req(j.records.length>=old.journal.records.length&&j.revision>=old.journal.revision&&(j.revision!==old.journal.revision||eq(j,old.journal)),'JOURNAL_HISTORY_CHANGED');
 return pair;
}
export async function reserve(pair,{baseCommit,project,round}){
 await validatePair(pair);const p=pair.ledger.projects.find(x=>x.id===project);
 req(p&&pos(round)&&round<=3&&!pair.ledger.stopped&&!p.paused,'STOPPED_OR_INVALID');
 req(!pair.journal.records.some(t=>t.state==='RESERVED'),'UNRESOLVED_TICKET');
 req(row(pair.ledger,project,round).state==='READY','NOT_READY');
 const next=clone(pair);next.journal.records.push({id:await ticketId(baseCommit,project,round),base_commit:baseCommit,project,round,state:'RESERVED',publication:null});next.journal.revision++;
 return validatePair(next,pair);
}
// verifier supplies authenticated proof from exact immutable claim commit, not callback data.
// Result binding and publishing are atomic in both files; STOP allows recording already executed
// reserved work, but never a new reservation. Temporarily clear controls only in the pure
// transition input, restore them before validation; no intermediate write or control change.
export async function publish(pair,proof){
 await validatePair(pair);const t=pair.journal.records.at(-1);
 req(t?.state==='RESERVED'&&proof?.ticket_id===t.id&&proof.project===t.project&&proof.round===t.round&&proof.base_commit===t.base_commit,'TICKET_MISMATCH');
 req(hex(proof.input_commit,40)&&pos(proof.run_id)&&proof.run_attempt===1&&pos(proof.job_id),'BAD_RUN');
 const value=fixture(t.project,t.round),digest=await hash(value);
 req(eq(proof.result,value)&&proof.sha256===digest,'BAD_RESULT');
 const next=clone(pair),r=row(next.ledger,t.project,t.round);
 // Model's exact CLAIM + RESULT final state; reservation already fenced the execution.
 r.claim={input_commit:proof.input_commit,run_id:proof.run_id,run_attempt:1};r.result={value,sha256:digest};r.state='RESULT';next.ledger.revision+=2;
 const a=next.journal.records.at(-1);a.state='PUBLISHED';a.publication={input_commit:proof.input_commit,run_id:proof.run_id,run_attempt:1,job_id:proof.job_id,sha256:digest};next.journal.revision++;
 return validatePair(next,pair);
}
export async function control(pair,op){
 await validatePair(pair);
 req(['STOP','RESUME','PAUSE','UNPAUSE','ACCEPT'].includes(op?.type),'BAD_CONTROL');
 // ACCEPT is invoked only by a separately authorized coordinator after exact independent
 // receipt verification. This pure planner does NOT establish human authorization.
 const next={journal:clone(pair.journal),ledger:await transition(pair.ledger,op)};
 return validatePair(next,pair);
}
// One expected-head CAS, no retries. The adapter MUST commit both files in the same tree.
// Exact readback only: a later head is not sufficient proof that this write took effect.
export async function commitPair(expected,next,{read,cas}){
 req(hex(expected?.head,40),'BAD_HEAD');await validatePair(expected.pair);await validatePair(next,expected.pair);
 const live=await read();req(live?.head===expected.head&&eq(live.pair,expected.pair),'CAS_PRECONDITION_CHANGED');
 let failed=false;try{await cas(expected.head,clone(next));}catch{failed=true;}
 try{const after=await read();if(hex(after?.head,40)&&after.head!==expected.head&&eq(after.pair,next))return {status:failed?'RECONCILED':'APPLIED',head:after.head};}catch{}
 return {status:'RECONCILE_REQUIRED',head:null};
}
