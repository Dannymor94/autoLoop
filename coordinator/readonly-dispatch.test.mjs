import {test} from 'node:test';
import assert from 'node:assert/strict';
import {initial,resultIdentity,hash,PROJECTS} from './cloud-batch.mjs';
import {emptyJournal,reserve,publish,control,commitPair,validatePair} from './readonly-dispatch.mjs';
import {workerRecord} from './readonly-worker.mjs';
import {verifyDispatch,WORKER_PINS} from './readonly-dispatch-evidence.mjs';
const repo='Dannymor94/autoLoop',branch='smoke/al-514-batch-2',ref='refs/heads/'+branch,approved='a'.repeat(40);
const time='2026-12-13T04:24:10Z',sha=n=>n.toString(16).padStart(40,'0');
const seed=()=>({ledger:initial(),journal:emptyJournal()});
async function fixture(pair=seed(),project='autoLoop',round=1,n=10){
 const base=sha(n),commit=sha(n+1),run=n+100,job=n+1000,claimed=await reserve(pair,{baseCommit:base,project,round}),t=claimed.journal.records.at(-1);
 const context={repository:repo,ref,eventName:'push',actor:'Dannymor94',actorId:129791508,attempt:1,runId:run,commit};
 const event={repository:{full_name:repo},sender:{id:129791508},ref,after:commit,before:base,forced:false,deleted:false,head_commit:{message:'AL514 READONLY DISPATCH '+t.id}};
 const output=await workerRecord({event,context,pair:claimed});
 const h={base,commit,run,job,claimed,t,context,event,output,sourceChanged:false,runCount:1,logPrefix:time+' ##[group]GITHUB_TOKEN Permissions\n'+time+' Contents: read\n'+time+' Metadata: read\n'+time+' ##[endgroup]\n'+time+' Cache mode: write\n',logSuffix:'',runData:{id:run,run_attempt:1,head_sha:commit,head_branch:branch,path:WORKER_PINS[0],actor:{id:129791508},triggering_actor:{id:129791508},repository:{full_name:repo},head_repository:{full_name:repo},event:'push',status:'completed',conclusion:'success'}};
 h.reader={
  commit:async()=>({sha:commit,parents:[{sha:base}],message:event.head_commit.message}),
  file:async(path,at)=>{if(WORKER_PINS.includes(path))return {sha:h.sourceChanged&&at===commit?sha(8):sha(7),content:'fixed'};assert.ok([base,commit].includes(at));const p=at===base?pair:claimed;return {sha:sha(9),content:JSON.stringify(path==='cloud-batch.json'?p.ledger:p.journal)}},
  runs:async()=>({total_count:h.runCount,workflow_runs:[{id:run}]}),
  run:async()=>h.runData,
  jobs:async()=>({total_count:1,jobs:[{id:job,name:'readonly-worker',run_id:run,run_attempt:1,head_sha:commit,status:'completed',conclusion:'success',steps:[{name:'Fixed read-only result',status:'completed',conclusion:'success',started_at:time,completed_at:time}]}]}),
  log:async()=>h.logPrefix+time+' AL514_DISPATCH_RESULT '+JSON.stringify(h.output)+h.logSuffix
 };
 h.verify=(current=claimed)=>verifyDispatch({reader:h.reader,approvedCommit:approved,claimCommit:commit,current,runId:run});
 return h;
}
async function ack(pair,p,r,n){
 const identity=await resultIdentity(pair.ledger,p,r);
 return control(pair,{type:'ACCEPT',project:p,round:r,identity,ownerConfirmed:true,ownerId:129791508,receiptId:n.toString(16).padStart(64,'0'),evidenceSha256:await hash({fixture:n})});
}
test('nine fixed worker records, unique actual-run identities, sidecar history, atomic publication and mocked owner acceptance',async()=>{
 let pair=seed(),n=10;for(let r=1;r<=3;r++)for(const p of PROJECTS){const f=await fixture(pair,p,r,n);n+=10;const proof=await f.verify();pair=await publish(f.claimed,proof);assert.equal((await resultIdentity(pair.ledger,p,r)).run_id,f.run);pair=await ack(pair,p,r,n);}
 assert.equal(pair.ledger.revision,36);assert.equal(pair.journal.revision,18);assert.equal(pair.journal.records.length,9);assert.ok(pair.ledger.projects.every(p=>p.rounds.every(r=>r.state==='ACKED')));
});
test('reservation fences all other execution and leaves browser ledger unchanged',async()=>{const f=await fixture();assert.deepEqual(f.claimed.ledger,initial());await assert.rejects(reserve(f.claimed,{baseCommit:sha(20),project:'demo-B',round:1}),/UNRESOLVED_TICKET/);});
test('STOP permits recording a verified reserved result but not acceptance or new execution',async()=>{const f=await fixture(),stopped=await control(f.claimed,{type:'STOP'});const p=await publish(stopped,await f.verify(stopped));assert.equal(p.ledger.stopped,true);await assert.rejects(ack(p,'autoLoop',1,22),/STOPPED/);await assert.rejects(reserve(p,{baseCommit:sha(20),project:'demo-B',round:1}),/STOPPED_OR_INVALID/);});
test('independent pause blocks only new work in that project',async()=>{const pair=await control(seed(),{type:'PAUSE',project:'demo-A'});await assert.rejects(reserve(pair,{baseCommit:sha(20),project:'demo-A',round:1}),/STOPPED_OR_INVALID/);assert.equal((await fixture(pair,'demo-B')).t.project,'demo-B');});
test('worker refuses forced push, wrong base, rerun and wrong actor',async()=>{const f=await fixture();for(const args of [{event:{...f.event,forced:true}},{event:{...f.event,before:sha(999)}},{context:{...f.context,attempt:2}},{context:{...f.context,actorId:1}}])await assert.rejects(workerRecord({event:f.event,context:f.context,pair:f.claimed,...args}));});
for(const [name,mutate,error] of [
 ['source changed',h=>h.sourceChanged=true,'UNTRUSTED_SOURCE'],['multiple runs',h=>h.runCount=2,'AMBIGUOUS_RUN'],
 ['wrong run attempt',h=>h.runData.run_attempt=2,'BAD_RUN'],['failed run',h=>h.runData.conclusion='failure','BAD_RUN'],
 ['write permission',h=>h.logPrefix=h.logPrefix.replace(' ##[endgroup]', ' Issues: write\n'+time+' ##[endgroup]'),'BAD_LOG_SCOPE'],
 ['wrong ticket',h=>h.output.ticket_id='f'.repeat(64),'BAD_RESULT'],['wrong digest',h=>h.output.sha256='f'.repeat(64),'BAD_RESULT'],
 ['missing permissions group',h=>h.logPrefix=h.logPrefix.replace('GITHUB_TOKEN Permissions','Other group'),'BAD_LOG_SCOPE'],
 ['duplicate result',h=>h.logSuffix='\n'+time+' AL514_DISPATCH_RESULT '+JSON.stringify(h.output),'BAD_LOG_SCOPE']
])test(name,async()=>{const h=await fixture();mutate(h);await assert.rejects(h.verify(),new RegExp(error));});
test('duplicate publication, rollback and changing published ticket rejected',async()=>{const f=await fixture(),proof=await f.verify(),p=await publish(f.claimed,proof);await assert.rejects(publish(p,proof),/TICKET_MISMATCH/);await assert.rejects(validatePair(f.claimed,p));const bad=structuredClone(p);bad.journal.records[0].publication.job_id++;await assert.rejects(validatePair(bad,p),/JOURNAL_HISTORY_CHANGED/);});
for(const mode of ['ok','lost','conflict','stale','read-error'])test('atomic pair CAS '+mode,async()=>{
 const expected={head:sha(1),pair:seed()},next=await reserve(expected.pair,{baseCommit:expected.head,project:'autoLoop',round:1});
 let live=structuredClone(expected),reads=0,writes=0;
 const read=async()=>{reads++;if(mode==='read-error'&&reads===2)throw Error('READ');return structuredClone(mode==='stale'?{...live,head:sha(999)}:live)};
 const cas=async(h,p)=>{writes++;assert.equal(h,live.head);if(mode==='conflict')throw Error('409');live={head:sha(2),pair:p};if(mode==='lost')throw Error('LOST')};
 if(mode==='stale'){await assert.rejects(commitPair(expected,next,{read,cas}),/CAS_PRECONDITION_CHANGED/);assert.equal(writes,0);}
 else{const r=await commitPair(expected,next,{read,cas});assert.equal(r.status,mode==='ok'?'APPLIED':mode==='lost'?'RECONCILED':'RECONCILE_REQUIRED');assert.equal(writes,1);}
});
