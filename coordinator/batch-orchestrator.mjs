// Trusted coordinator candidate, fixed synthetic work only. Never imported by Chrome.
// The reader is an independently authenticated GitHub adapter. Do not construct it from callback data.
import {validate,resultIdentity,hash,applyOnce,EPOCH,PROJECTS} from './cloud-batch.mjs';
import {verifyAcceptanceApproval} from './batch-approval.mjs';
const REPO='Dannymor94/autoLoop', OWNER=129791508, BRANCH='smoke/al-514-batch-2';
const REF='refs/heads/'+BRANCH, WORKFLOW='.github/workflows/al514-batch-live.yml';
export const CODE_PATHS=Object.freeze([WORKFLOW,'coordinator/cloud-batch.mjs','coordinator/batch-store.mjs','coordinator/batch-orchestrator.mjs','coordinator/batch-entry.mjs','coordinator/batch-github-reader.mjs','coordinator/batch-approval.mjs']);
const req=(ok,code)=>{if(!ok)throw Error(code)};
const hex=(v,n)=>typeof v==='string'&&v.length===n&&/^[a-f0-9]+$/.test(v);
const pos=n=>Number.isSafeInteger(n)&&n>0;
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join(',')===k;
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const owner=a=>a?.id===OWNER&&a.login==='Dannymor94';
const proofKey='epoch,input_commit,project,result_sha256,round,run_attempt,run_id';
const identityOk=i=>keys(i,proofKey)&&i.epoch===EPOCH&&PROJECTS.includes(i.project)&&pos(i.round)&&i.round<=3&&hex(i.input_commit,40)&&pos(i.run_id)&&i.run_attempt===1&&hex(i.result_sha256,64);
const sameIdentity=(a,b)=>identityOk(a)&&identityOk(b)&&Object.keys(a).every(k=>a[k]===b[k]);
export function parseCommand(c){
 req(c?.schema===1&&c.epoch===EPOCH&&hex(c.expected_blob,40),'BAD_COMMAND');
 const base='action,epoch,expected_blob,schema';
 if(['STOP','RESUME'].includes(c.action))req(keys(c,base),'BAD_COMMAND');
 else if(['PAUSE','UNPAUSE'].includes(c.action))req(keys(c,'action,epoch,expected_blob,project,schema')&&PROJECTS.includes(c.project),'BAD_COMMAND');
 else if(c.action==='EXECUTE')req(keys(c,'action,epoch,expected_blob,project,round,schema')&&PROJECTS.includes(c.project)&&pos(c.round)&&c.round<=3,'BAD_COMMAND');
 else if(c.action==='ACCEPT')req(keys(c,'action,epoch,expected_blob,identity,schema')&&identityOk(c.identity),'BAD_COMMAND');
 else throw Error('BAD_COMMAND');
 return c;
}
async function pinCode(reader,approvedCommit,commit){
 req(hex(approvedCommit,40)&&hex(commit,40),'APPROVED_COMMIT_REQUIRED');
 for(const path of CODE_PATHS){
  const [approved,actual]=await Promise.all([reader.file(path,approvedCommit),reader.file(path,commit)]);
  req(hex(approved?.sha,40)&&approved.sha===actual?.sha,'UNTRUSTED_SOURCE');
 }
}
function checkRunIdentity(r,id,commit){
 req(r?.id===id&&r.run_attempt===1&&r.head_sha===commit&&r.head_branch===BRANCH&&r.event==='push'&&r.path===WORKFLOW&&r.repository?.full_name===REPO&&r.head_repository?.full_name===REPO&&owner(r.actor)&&owner(r.triggering_actor),'BAD_RUN');
}
function checkRun(r,id,commit,status){checkRunIdentity(r,id,commit);req(r.status===status&&(status!=='completed'||r.conclusion==='success'),'BAD_RUN');}
async function commandAt(reader,commit){
 const f=await reader.file('batch-command.json',commit);
 req(hex(f?.sha,40)&&typeof f.content==='string'&&f.content.length<=4096,'BAD_COMMAND_FILE');
 return parseCommand(JSON.parse(f.content));
}
async function ledgerAt(reader,commit){
 const f=await reader.file('cloud-batch.json',commit);
 req(hex(f?.sha,40)&&typeof f.content==='string'&&f.content.length<=36000,'BAD_LEDGER_FILE');
 const q=JSON.parse(f.content);await validate(q);return {blob:f.sha,snapshot:q};
}
function extractResult(log,step){
 const start=Date.parse(step?.started_at),end=Date.parse(step?.completed_at);
 req(typeof log==='string'&&log.length<=2000000&&Number.isFinite(start)&&Number.isFinite(end)&&start<=end,'BAD_LOG');
 const records=[];
 for(const line of log.split(/\r?\n/)){
  const m=line.match(/^(\S+) AL514_RESULT (.+)$/);
  if(!m)continue;
  const at=Date.parse(m[1]);req(Number.isFinite(at)&&at>=start&&at<end+1000,'RESULT_OUTSIDE_STEP');
  records.push(JSON.parse(m[2]));
 }
 req(records.length===1&&keys(records[0],'blob,identity')&&hex(records[0].blob,40)&&identityOk(records[0].identity),'BAD_RESULT_LOG');
 return records[0];
}
async function verifyExecution({reader,approvedCommit,identity,current}){
 req(identityOk(identity),'BAD_IDENTITY');
 const {input_commit:commit,run_id:id}=identity;
 await pinCode(reader,approvedCommit,commit);
 const run=await reader.run(id,1);checkRun(run,id,commit,'completed');
 const cmd=await commandAt(reader,commit);
 req(cmd.action==='EXECUTE'&&cmd.project===identity.project&&cmd.round===identity.round,'BAD_EXECUTION_COMMAND');
 const input=await ledgerAt(reader,commit);
 req(input.blob===cmd.expected_blob&&!input.snapshot.stopped,'BAD_EXECUTION_INPUT');
 const p=input.snapshot.projects.find(p=>p.id===identity.project);
 req(!p.paused&&p.rounds[identity.round-1].state==='READY','BAD_EXECUTION_INPUT');
 const js=await reader.jobs(id,1);
 req(js?.total_count===1&&Array.isArray(js.jobs)&&js.jobs.length===1,'BAD_JOBS');
 const job=js.jobs[0];
 req(pos(job.id)&&job.name==='fixed-batch'&&job.run_id===id&&job.run_attempt===1&&job.head_sha===commit&&job.status==='completed'&&job.conclusion==='success'&&Array.isArray(job.steps),'BAD_JOB');
 const steps=job.steps.filter(s=>s.name==='Bounded operation');
 req(steps.length===1&&steps[0].status==='completed'&&steps[0].conclusion==='success','BAD_STEP');
 const logged=extractResult(await reader.log(job.id),steps[0]);
 req(sameIdentity(logged.identity,identity),'RESULT_IDENTITY_CHANGED');
 const historical=await reader.blob(logged.blob);
 req(historical?.sha===logged.blob&&typeof historical.content==='string'&&historical.content.length<=36000,'BAD_RESULT_BLOB');
 const proof=JSON.parse(historical.content);await validate(proof,input.snapshot);
 req(sameIdentity(await resultIdentity(proof,identity.project,identity.round),identity),'BAD_RESULT_PROOF');
 await validate(current.snapshot,proof);
 req(sameIdentity(await resultIdentity(current.snapshot,identity.project,identity.round),identity),'RESULT_IDENTITY_CHANGED');
 return hash({identity,proof_blob:logged.blob,input_blob:input.blob,job_id:job.id,run_id:id,attempt:1,approved_commit:approvedCommit});
}
// Event and context must come from the trusted Actions runner, not from a browser or prompt.
export async function runOperation({event,context,approvedCommit,acceptEnvironmentId,reader,store}){
 req(context?.repository===REPO&&context.ref===REF&&context.eventName==='push'&&context.actorId===OWNER&&context.actor==='Dannymor94'&&context.triggeringActor==='Dannymor94'&&context.attempt===1&&pos(context.runId)&&hex(context.commit,40)&&context.workflowRef===REPO+'/'+WORKFLOW+'@'+REF,'UNTRUSTED_CONTEXT');
 req(event?.repository?.full_name===REPO&&owner(event.sender)&&event.ref===REF&&event.after===context.commit&&event.deleted===false&&event.forced===false,'UNTRUSTED_EVENT');
 await pinCode(reader,approvedCommit,context.commit);
 checkRun(await reader.run(context.runId,1),context.runId,context.commit,'in_progress');
 const cmd=await commandAt(reader,context.commit),input=await ledgerAt(reader,context.commit);
 req(typeof event.head_commit?.message==='string'&&event.head_commit.message.startsWith('AL514 '+cmd.action+' '),'COMMAND_ROUTE_MISMATCH');
 req(cmd.expected_blob===input.blob,'COMMAND_PRECONDITION_CHANGED');
 const current=await store.read();
 req(current.blob===input.blob&&equal(current.snapshot,input.snapshot),'COMMAND_PRECONDITION_CHANGED');
 const apply=async(before,op)=>applyOnce(before,op,store);
 if(cmd.action==='EXECUTE'){
  // One fixed synthetic claim per run, no re-execution of an unresolved claim.
  req(!current.snapshot.projects.some(p=>p.rounds.some(r=>r.state==='CLAIMED')),'UNRESOLVED_CLAIM');
  const claim={input_commit:context.commit,run_id:context.runId,run_attempt:1};
  const op={type:'CLAIM',project:cmd.project,round:cmd.round,claim};
  const claimed=await apply(current,op);
  if(!['APPLIED','RECONCILED'].includes(claimed.status))return {status:'RECONCILE_REQUIRED'};
  const after=await store.read(),p=after.snapshot.projects.find(p=>p.id===cmd.project),r=p.rounds[cmd.round-1];
  req(r.state==='CLAIMED'&&equal(r.claim,claim),'CLAIM_NOT_CONFIRMED');
  // No shell/LLM/external effects; RESULT computes only the fixed fixture in transition.
  const result=await apply(after,{type:'RESULT',project:cmd.project,round:cmd.round,claim});
  if(!['APPLIED','RECONCILED'].includes(result.status))return {status:'RECONCILE_REQUIRED'};
  const done=await store.read(),identity=await resultIdentity(done.snapshot,cmd.project,cmd.round);
  req(identity.input_commit===context.commit&&identity.run_id===context.runId,'CLAIM_NOT_CONFIRMED');
  return {status:'RESULT',record:{blob:done.blob,identity}};
 }
 if(cmd.action==='ACCEPT'){
  // This owner-origin ACCEPT command is the explicit attestation, not a local preview or mutable comment.
  const identity=cmd.identity,evidenceSha256=await verifyExecution({reader,approvedCommit,identity,current});
  const approval=await verifyAcceptanceApproval({reader,runId:context.runId,commit:context.commit,identity,environmentId:acceptEnvironmentId});
  const receiptId=await hash({identity,owner_id:OWNER,confirmation_commit:context.commit,confirmation_run:context.runId,evidenceSha256,approval});
  const out=await apply(current,{type:'ACCEPT',project:identity.project,round:identity.round,identity,ownerConfirmed:true,ownerId:OWNER,receiptId,evidenceSha256});
  return {status:out.status,revision:out.revision};
 }
 const out=await apply(current,{type:cmd.action,project:cmd.project});
 return {status:out.status,revision:out.revision};
}

// Diagnostic only. No re-execution, no reset, no CAS. A terminal claim without a
// committed result remains blocked even when a fixed fixture could be recalculated.
export async function inspectBatch({reader,store,approvedCommit}){
 const current=await store.read();await validate(current.snapshot);req(hex(current.blob,40),'BAD_BLOB');
 const items=[];
 for(const p of current.snapshot.projects){for(const row of p.rounds){
  const item={project:p.id,round:row.round,state:row.state,paused:p.paused||current.snapshot.stopped,status:row.state};
  if(row.state==='CLAIMED'||row.state==='RESULT'){
   item.run_id=row.claim.run_id;item.run_attempt=row.claim.run_attempt;
   try{
    if(row.state==='RESULT'){
     const identity=await resultIdentity(current.snapshot,p.id,row.round);
     item.evidence_sha256=await verifyExecution({reader,approvedCommit,identity,current});item.status='RESULT_PROOF_VERIFIED';
    }else{
     const claim=row.claim;req(claim.run_attempt===1,'BAD_RUN');await pinCode(reader,approvedCommit,claim.input_commit);
     const cmd=await commandAt(reader,claim.input_commit),input=await ledgerAt(reader,claim.input_commit);
     req(cmd.action==='EXECUTE'&&cmd.project===p.id&&cmd.round===row.round&&cmd.expected_blob===input.blob,'BAD_EXECUTION_INPUT');
     req(!input.snapshot.stopped&&input.snapshot.projects.find(x=>x.id===p.id)?.rounds[row.round-1]?.state==='READY'&&!input.snapshot.projects.find(x=>x.id===p.id)?.paused,'BAD_EXECUTION_INPUT');
     await validate(current.snapshot,input.snapshot);
     const run=await reader.run(claim.run_id,1);checkRunIdentity(run,claim.run_id,claim.input_commit);
     item.status=['queued','in_progress','waiting','requested','pending'].includes(run.status)?'WAIT_EXACT_RUN':run.status==='completed'?'TERMINAL_CLAIM_REVIEW_REQUIRED':'UNKNOWN_RUN_STATE';
    }
   }catch(e){item.status='RECONCILE_REQUIRED';item.reason=/^[A-Z0-9_]+$/.test(e?.message||'')?e.message:'EVIDENCE_UNAVAILABLE';}
  }else if(row.state==='ACKED')item.status='ACKED_RECORD_PRESENT';
  items.push(item);
 }}
 const latest=await store.read();req(latest.blob===current.blob&&equal(latest.snapshot,current.snapshot),'DIAGNOSIS_STALE');
 return {epoch:EPOCH,revision:current.snapshot.revision,blob:current.blob,stopped:current.snapshot.stopped,scope:'READ_ONLY',items};
}
