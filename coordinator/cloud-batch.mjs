// AL-514 batch candidate: fixed synthetic epoch, no network/CLI/browser operations.
// A trusted coordinator, NOT a callback payload, must authenticate run evidence and owner confirmation.
export const EPOCH='al514-batch-2';
export const PROJECTS=Object.freeze(['autoLoop','demo-A','demo-B']);
const STATES=['WAITING','READY','CLAIMED','RESULT','ACKED'];
const req=(ok,code)=>{if(!ok)throw Error(code)};
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join(',')===k;
const nat=n=>Number.isSafeInteger(n)&&n>=0;
const pos=n=>nat(n)&&n>0;
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b); // conservative ordering
const clone=x=>structuredClone(x);
const level=s=>STATES.indexOf(s);
export function initial(){return {schema:2,epoch:EPOCH,revision:3,stopGeneration:0,stopped:false,projects:PROJECTS.map(id=>({id,pauseGeneration:0,paused:false,rounds:[1,2,3].map(round=>({round,state:round===1?'READY':'WAITING',claim:null,result:null,receipt:null}))}))};}
export function fixture(project,round){req(PROJECTS.includes(project)&&pos(round)&&round<=3,'BAD_TASK');return {check:'triangular-sum',project,round,value:round*(round+1)/2};}
export async function hash(value){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value)))),b=>b.toString(16).padStart(2,'0')).join('');}
function validClaim(c){return keys(c,'input_commit,run_attempt,run_id')&&hex(c.input_commit,40)&&pos(c.run_id)&&pos(c.run_attempt);}
function identity(p,r){return {epoch:EPOCH,project:p.id,round:r.round,input_commit:r.claim.input_commit,run_id:r.claim.run_id,run_attempt:r.claim.run_attempt,result_sha256:r.result.sha256};}
function validIdentity(a,b){return keys(a,'epoch,input_commit,project,result_sha256,round,run_attempt,run_id')&&Object.keys(b).every(k=>a[k]===b[k]);}
export async function validate(q,old=null){
 req(keys(q,'epoch,projects,revision,schema,stopGeneration,stopped')&&q.schema===2&&q.epoch===EPOCH&&nat(q.revision)&&nat(q.stopGeneration)&&q.stopped===(q.stopGeneration%2===1)&&Array.isArray(q.projects)&&q.projects.length===3,'BAD_LEDGER');
 let rev=q.stopGeneration;const runs=new Set(),receipts=new Set();
 for(let i=0;i<3;i++){
  const p=q.projects[i];req(keys(p,'id,pauseGeneration,paused,rounds')&&p.id===PROJECTS[i]&&nat(p.pauseGeneration)&&p.paused===(p.pauseGeneration%2===1)&&Array.isArray(p.rounds)&&p.rounds.length===3,'BAD_PROJECT');rev+=p.pauseGeneration;
  let previous=true;
  for(let j=0;j<3;j++){
   const r=p.rounds[j],n=j+1;req(keys(r,'claim,receipt,result,round,state')&&r.round===n&&STATES.includes(r.state)&&(previous?r.state!=='WAITING':r.state==='WAITING'),'BAD_SEQUENCE');
   const l=level(r.state);rev+=l;
   if(l>=2){req(validClaim(r.claim)&&!runs.has(r.claim.run_id),'BAD_CLAIM');runs.add(r.claim.run_id);}else req(r.claim===null,'UNEXPECTED_CLAIM');
   if(l>=3){const v=fixture(p.id,n);req(keys(r.result,'sha256,value')&&keys(r.result.value,'check,project,round,value')&&Object.keys(v).every(k=>r.result.value[k]===v[k])&&r.result.sha256===await hash(v),'BAD_RESULT');}else req(r.result===null,'UNEXPECTED_RESULT');
   if(l===4){const a=r.receipt;req(keys(a,'evidence_sha256,id,identity,owner_id')&&a.owner_id===129791508&&hex(a.id,64)&&hex(a.evidence_sha256,64)&&validIdentity(a.identity,identity(p,r))&&!receipts.has(a.id),'BAD_RECEIPT');receipts.add(a.id);}else req(r.receipt===null,'UNEXPECTED_RECEIPT');
   if(old){const a=old.projects[i].rounds[j];req(l>=level(a.state)&&(!a.claim||eq(a.claim,r.claim))&&(!a.result||eq(a.result,r.result))&&(!a.receipt||eq(a.receipt,r.receipt)),'HISTORY_CHANGED');}
   previous=r.state==='ACKED';
  }
  if(old)req(p.pauseGeneration>=old.projects[i].pauseGeneration,'CONTROL_ROLLBACK');
 }
 req(Number.isSafeInteger(rev)&&rev===q.revision,'BAD_REVISION');
 if(old)req(q.stopGeneration>=old.stopGeneration&&q.revision>=old.revision&&(q.revision!==old.revision||eq(q,old)),'HISTORY_CHANGED');
 return q;
}
export async function resultIdentity(q,project,round){await validate(q);const p=q.projects.find(x=>x.id===project),r=p?.rounds[round-1];req(r?.round===round&&r.state==='RESULT','NO_RESULT');return identity(p,r);}
// All changes are pure plans. Global STOP forbids new execution and acceptance; recording an
// already claimed result is allowed for reconciliation. Controls only change on explicit request.
export async function transition(q,op){
 await validate(q);const next=clone(q);
 if(op?.type==='STOP'||op?.type==='RESUME'){
  const want=op.type==='STOP';req(next.stopped!==want,'CONTROL_UNCHANGED');next.stopped=want;next.stopGeneration++;next.revision++;return validate(next,q);
 }
 const p=next.projects.find(x=>x.id===op?.project);req(p,'BAD_PROJECT');
 if(op.type==='PAUSE'||op.type==='UNPAUSE'){
  const want=op.type==='PAUSE';req(p.paused!==want,'CONTROL_UNCHANGED');p.paused=want;p.pauseGeneration++;next.revision++;return validate(next,q);
 }
 req(pos(op.round)&&op.round<=3,'BAD_TASK');const r=p.rounds[op.round-1];
 if(op.type==='CLAIM'){
  req(!next.stopped&&!p.paused,'STOPPED');req(r.state==='READY'&&validClaim(op.claim),'NOT_READY');r.state='CLAIMED';r.claim=clone(op.claim);next.revision++;
 }else if(op.type==='RESULT'){
  req(r.state==='CLAIMED'&&eq(r.claim,op.claim),'CLAIM_MISMATCH');const v=fixture(p.id,r.round);r.state='RESULT';r.result={value:v,sha256:await hash(v)};next.revision++;
 }else if(op.type==='ACCEPT'){
  req(!next.stopped&&!p.paused,'STOPPED');req(r.state==='RESULT'&&validIdentity(op.identity,identity(p,r)),'IDENTITY_CHANGED');
  // Authenticated owner attestation and independent run-evidence digest must be supplied by
  // the trusted coordinator. This pure function cannot authenticate either by itself.
  req(op.ownerConfirmed===true&&op.ownerId===129791508&&hex(op.receiptId,64)&&hex(op.evidenceSha256,64),'CONFIRMATION_REQUIRED');
  r.receipt={id:op.receiptId,owner_id:op.ownerId,identity:identity(p,r),evidence_sha256:op.evidenceSha256};r.state='ACKED';next.revision++;
  if(r.round<3){const following=p.rounds[r.round];req(following.state==='WAITING','BAD_SEQUENCE');following.state='READY';next.revision++;}
 }else throw Error('UNKNOWN_OPERATION');
 return validate(next,q);
}
// One whole-ledger CAS, no retries. A trusted storage adapter supplies a real atomic compare-and-swap.
export async function applyOnce(expected,op,{read,cas}){
 req(hex(expected?.blob,40),'BAD_BLOB');await validate(expected.snapshot);
 const live=await read();req(live?.blob===expected.blob&&eq(live.snapshot,expected.snapshot),'CAS_PRECONDITION_CHANGED');
 const next=await transition(live.snapshot,op);let failed=false;
 try{await cas(expected.blob,clone(next));}catch{failed=true;}
 try{const after=await read();if(hex(after?.blob,40)&&after.blob!==expected.blob){if(eq(after.snapshot,next))return {status:failed?'RECONCILED':'APPLIED',revision:next.revision};
  // Only ACK acceptance can be reconciled via monotonic history; controls/claims need exact readback.
  if(op.type==='ACCEPT'){await validate(after.snapshot,next);if(after.snapshot.revision>next.revision)return {status:'RECONCILED_ADVANCED',revision:after.snapshot.revision};}
 }}catch{}
 return {status:'RECONCILE_REQUIRED',revision:null};
}
