import {test} from 'node:test';
import assert from 'node:assert/strict';
import {initial,resultIdentity,transition} from './cloud-batch.mjs';
import {gitBlob} from './batch-store.mjs';
import {runOperation,parseCommand,CODE_PATHS,inspectBatch} from './batch-orchestrator.mjs';
const REPO='Dannymor94/autoLoop',BRANCH='smoke/al-514-batch-2',REF='refs/heads/'+BRANCH,PATH='.github/workflows/al514-batch-live.yml';
const owner={id:129791508,login:'Dannymor94'},approved='a'.repeat(40);
const time='2026-12-12T10:00:00Z',end='2026-12-12T10:00:04Z';
const encode=q=>{const content=JSON.stringify(q);return {sha:gitBlob(Buffer.from(content)),content};};
const envId=777,review={state:'approved',comment:'confirmed exact command',user:{...owner,type:'User'},environments:[{id:envId,name:'al514-accept',url:'https://api.github.com/repos/Dannymor94/autoLoop/environments/al514-accept'}]};
function harness(){
 let snapshot=initial(),count=0,id=100,writes=0,mode='ok';
 const commits=new Map(),runs=new Map(),logs=new Map(),blobs=new Map(),jobs=new Map();
 function saved(){const f=encode(snapshot);blobs.set(f.sha,f);return {blob:f.sha,snapshot:structuredClone(snapshot)};}
 const store={read:async()=>saved(),cas:async(b,next)=>{writes++;if(mode==='conflict'||b!==saved().blob)throw Error('409');snapshot=structuredClone(next);saved();if(mode==='lost')throw Error('lost response');}};
 const reader={
  file:async(path,ref)=>{if(CODE_PATHS.includes(path))return {sha:'d'.repeat(40),content:'fixed source'};const v=commits.get(ref);assert.ok(v);return path==='batch-command.json'?encode(v.command):v.ledger;},
  run:async(id,a)=>{assert.equal(a,1);return structuredClone(runs.get(id));},
  jobs:async(id,a)=>{assert.equal(a,1);return structuredClone(jobs.get(id));},
  blob:async(b)=>structuredClone(blobs.get(b)),log:async(id)=>logs.get(id),approvals:async()=>[structuredClone(review)]
 };
 function begin(op){
  const commit=(++count).toString(16).padStart(40,'0'),runId=++id;
  const command={schema:1,epoch:'al514-batch-2',expected_blob:saved().blob,...op};
  const context={repository:REPO,ref:REF,eventName:'push',actor:'Dannymor94',actorId:owner.id,triggeringActor:'Dannymor94',attempt:1,runId,commit,workflowRef:REPO+'/'+PATH+'@'+REF};
  const event={repository:{full_name:REPO},sender:owner,ref:REF,after:commit,deleted:false,forced:false,head_commit:{message:'AL514 '+op.action+' synthetic command'}};
  commits.set(commit,{command,ledger:encode(snapshot)});
  runs.set(runId,{id:runId,run_attempt:1,head_sha:commit,head_branch:BRANCH,event:'push',path:PATH,repository:{full_name:REPO},head_repository:{full_name:REPO},actor:owner,triggering_actor:owner,status:'in_progress',conclusion:null});
  return {event,context,approvedCommit:approved,acceptEnvironmentId:envId,reader,store};
 }
 async function execute(project,round){const a=begin({action:'EXECUTE',project,round}),r=await runOperation(a);assert.equal(r.status,'RESULT');const run=runs.get(a.context.runId);run.status='completed';run.conclusion='success';const jobId=run.id+1000;jobs.set(run.id,{total_count:1,jobs:[{id:jobId,name:'fixed-batch',run_id:run.id,run_attempt:1,head_sha:run.head_sha,status:'completed',conclusion:'success',steps:[{name:'Bounded operation',status:'completed',conclusion:'success',started_at:time,completed_at:end}]}]});logs.set(jobId,time+' AL514_RESULT '+JSON.stringify(r.record));return r.record.identity;}
 return {begin,execute,reader,store,commits,runs,logs,jobs,blobs,get:()=>structuredClone(snapshot),writes:()=>writes,mode:v=>mode=v,change:async op=>{snapshot=await transition(snapshot,op);}};
}
const accept=(h,identity)=>h.begin({action:'ACCEPT',identity});
test('nine fixed executions and independent owner acceptance, all receipts atomic',async()=>{const h=harness();for(let n=1;n<=3;n++){const ids=[];for(const p of ['autoLoop','demo-A','demo-B'])ids.push(await h.execute(p,n));for(const i of ids.reverse()){const r=await runOperation(accept(h,i));assert.equal(r.status,'APPLIED');}}assert.equal(h.get().revision,36);assert.equal(h.writes(),27);assert.ok(h.get().projects.every(p=>p.rounds.every(r=>r.state==='ACKED'&&r.receipt.owner_id===owner.id)));});
test('command is not arbitrary execution',()=>{const c={schema:1,epoch:'al514-batch-2',expected_blob:'a'.repeat(40),action:'EXECUTE',project:'autoLoop',round:1};assert.equal(parseCommand(c),c);for(const x of [{...c,shell:'id'},{...c,project:'other'},{...c,round:4},{...c,action:'RUN'}])assert.throws(()=>parseCommand(x),/BAD_COMMAND/);});
for(const [name,mutate,error] of [
 ['wrong actor',a=>a.context.actorId=1,'UNTRUSTED_CONTEXT'],
 ['rerun',a=>a.context.attempt=2,'UNTRUSTED_CONTEXT'],
 ['wrong branch',a=>a.context.ref='refs/heads/main','UNTRUSTED_CONTEXT'],
 ['forced push',a=>a.event.forced=true,'UNTRUSTED_EVENT'],
 ['wrong event sender',a=>a.event.sender={id:1,login:'other'},'UNTRUSTED_EVENT'],
 ['missing approval',a=>a.approvedCommit='','APPROVED_COMMIT_REQUIRED'],
 ['changed source',a=>{const f=a.reader.file;a.reader={...a.reader,file:async(p,r)=>r===a.context.commit&&CODE_PATHS.includes(p)?{sha:'f'.repeat(40)}:f(p,r)}},'UNTRUSTED_SOURCE']
])test(name,async()=>{const h=harness(),a=h.begin({action:'EXECUTE',project:'autoLoop',round:1});mutate(a);await assert.rejects(runOperation(a),new RegExp(error));assert.equal(h.writes(),0);});
test('stale command fails before write',async()=>{const h=harness(),a=h.begin({action:'EXECUTE',project:'autoLoop',round:1});await h.change({type:'PAUSE',project:'demo-B'});await assert.rejects(runOperation(a),/COMMAND_PRECONDITION_CHANGED/);assert.equal(h.writes(),0);});
test('global stop and isolated pause',async()=>{const h=harness();await runOperation(h.begin({action:'PAUSE',project:'demo-A'}));await assert.rejects(runOperation(h.begin({action:'EXECUTE',project:'demo-A',round:1})),/STOPPED/);await runOperation(h.begin({action:'STOP'}));await assert.rejects(runOperation(h.begin({action:'EXECUTE',project:'autoLoop',round:1})),/STOPPED/);assert.equal(h.writes(),2);});
test('unresolved claim forbids a second task',async()=>{const h=harness();await h.change({type:'CLAIM',project:'autoLoop',round:1,claim:{input_commit:'1'.repeat(40),run_id:11,run_attempt:1}});await assert.rejects(runOperation(h.begin({action:'EXECUTE',project:'demo-A',round:1})),/UNRESOLVED_CLAIM/);assert.equal(h.writes(),0);});
test('CAS conflict does not execute result or retry',async()=>{const h=harness();h.mode('conflict');assert.equal((await runOperation(h.begin({action:'EXECUTE',project:'autoLoop',round:1}))).status,'RECONCILE_REQUIRED');assert.equal(h.writes(),1);assert.equal(h.get().revision,3);});
test('lost response reconciles each CAS once',async()=>{const h=harness();h.mode('lost');const r=await runOperation(h.begin({action:'EXECUTE',project:'autoLoop',round:1}));assert.equal(r.status,'RESULT');assert.equal(h.writes(),2);});
for(const [name,mutate,error] of [
 ['failed prior run',(h,i)=>h.runs.get(i.run_id).conclusion='failure','BAD_RUN'],
 ['wrong prior step',(h,i)=>h.jobs.get(i.run_id).jobs[0].steps[0].conclusion='failure','BAD_STEP'],
 ['missing result log',(h,i)=>h.logs.set(i.run_id+1000,'noise'),'BAD_RESULT_LOG'],
 ['duplicate result log',(h,i)=>h.logs.set(i.run_id+1000,h.logs.get(i.run_id+1000)+'\n'+h.logs.get(i.run_id+1000)),'BAD_RESULT_LOG'],
 ['wrong digest',(h,i)=>{i.result_sha256='f'.repeat(64)},'RESULT_IDENTITY_CHANGED'],
 ['missing immutable blob',(h,i)=>{const b=JSON.parse(h.logs.get(i.run_id+1000).split(' AL514_RESULT ')[1]).blob;const original=h.reader.blob;h.reader.blob=async sha=>sha===b?undefined:original(sha)},'BAD_RESULT_BLOB']
])test(name,async()=>{const h=harness(),i=await h.execute('autoLoop',1);mutate(h,i);const before=h.writes();await assert.rejects(runOperation(accept(h,i)),new RegExp(error));assert.equal(h.writes(),before);});
test('duplicate acceptance rejected and no extra write',async()=>{const h=harness(),i=await h.execute('autoLoop',1);await runOperation(accept(h,i));const before=h.writes();await assert.rejects(runOperation(accept(h,i)));assert.equal(h.writes(),before);});

for(const [name,mutate,error] of [
 ['no review',a=>a.reader={...a.reader,approvals:async()=>[]},'APPROVAL_REQUIRED_OR_AMBIGUOUS'],
 ['wrong reviewer',a=>a.reader={...a.reader,approvals:async()=>[{...review,user:{id:2,login:'other',type:'User'}}]},'APPROVAL_UNVERIFIED'],
 ['duplicate review',a=>a.reader={...a.reader,approvals:async()=>[review,review]},'APPROVAL_REQUIRED_OR_AMBIGUOUS'],
 ['rejected review',a=>a.reader={...a.reader,approvals:async()=>[{...review,state:'rejected'}]},'APPROVAL_UNVERIFIED'],
 ['wrong environment ID',a=>a.acceptEnvironmentId=999,'APPROVAL_ENVIRONMENT_CHANGED'],
 ['missing environment ID',a=>a.acceptEnvironmentId=undefined,'APPROVAL_CONFIGURATION_REQUIRED'],
 ['wrong commit routing',a=>a.event.head_commit.message='AL514 EXECUTE other','COMMAND_ROUTE_MISMATCH']
])test(name,async()=>{const h=harness(),i=await h.execute('autoLoop',1),a=accept(h,i);mutate(a);const before=h.writes();await assert.rejects(runOperation(a),new RegExp(error));assert.equal(h.writes(),before);});

test('read-only diagnosis verifies exact result and preserves ledger',async()=>{const h=harness();await h.execute('autoLoop',1);const before=h.writes(),snapshot=h.get(),report=await inspectBatch({reader:h.reader,store:h.store,approvedCommit:approved});assert.equal(report.scope,'READ_ONLY');assert.equal(report.items[0].status,'RESULT_PROOF_VERIFIED');assert.match(report.items[0].evidence_sha256,/^[a-f0-9]{64}$/);assert.equal(h.writes(),before);assert.deepEqual(h.get(),snapshot);});
for(const state of ['in_progress','completed'])test('unresolved claim '+state+' diagnosed without replay',async()=>{const h=harness(),a=h.begin({action:'EXECUTE',project:'autoLoop',round:1}),claim={input_commit:a.context.commit,run_id:a.context.runId,run_attempt:1};await h.change({type:'CLAIM',project:'autoLoop',round:1,claim});h.runs.get(claim.run_id).status=state;const report=await inspectBatch({reader:h.reader,store:h.store,approvedCommit:approved});assert.equal(report.items[0].status,state==='completed'?'TERMINAL_CLAIM_REVIEW_REQUIRED':'WAIT_EXACT_RUN');assert.equal(h.writes(),0);});
test('unavailable proof is reported, not accepted',async()=>{const h=harness(),i=await h.execute('autoLoop',1);h.logs.delete(i.run_id+1000);const before=h.writes(),report=await inspectBatch({reader:h.reader,store:h.store,approvedCommit:approved});assert.equal(report.items[0].status,'RECONCILE_REQUIRED');assert.equal(h.writes(),before);});
test('diagnosis discarded if ledger changes during reads',async()=>{const h=harness();let n=0;const store={read:async()=>{if(++n===2)await h.change({type:'PAUSE',project:'demo-B'});return h.store.read();}};await assert.rejects(inspectBatch({reader:h.reader,store,approvedCommit:approved}),/DIAGNOSIS_STALE/);assert.equal(h.writes(),0);});
