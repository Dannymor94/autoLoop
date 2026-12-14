import {test} from 'node:test';
import assert from 'node:assert/strict';
import {initial,PROJECTS} from './cloud-batch.mjs';
import {emptyJournal,reserve,publish,control} from './readonly-dispatch.mjs';
import {workerRecord} from './readonly-worker.mjs';
import {WORKER_PINS,verifyDispatch} from './readonly-dispatch-evidence.mjs';
import {makeDeliveryPlan,planDelivered,expectedCallback} from './readonly-delivery.mjs';
import {createDispatchStore} from './readonly-dispatch-store.mjs';
const repo='Dannymor94/autoLoop',branch='smoke/al-514-batch-2',ref='refs/heads/'+branch,sha=n=>n.toString(16).padStart(40,'0'),approvedCommit=sha(999),time='2026-12-14T14:00:00Z';
const owner={id:129791508},sourcePaths=['README.md',...WORKER_PINS],sourceFiles=Object.fromEntries(sourcePaths.map((p,i)=>[p,{sha:sha(500+i),content:'fixed source'}]));
async function fixture(){
 let pair={ledger:initial(),journal:emptyJournal()},n=1,head,tree,writes=0,mode='ok';
 const commits=new Map(),files=new Map(),trees=new Map(),runs=new Map(),jobs=new Map(),logs=new Map(),runIds=new Map();
 function record(h,p,parent,message){
  const tr=sha(300+n++),f={...sourceFiles,'cloud-batch.json':{sha:sha(100+n++),content:JSON.stringify(p.ledger)},'dispatch-journal.json':{sha:sha(100+n++),content:JSON.stringify(p.journal)}};
  files.set(h,f);commits.set(h,{sha:h,tree:{sha:tr},parents:[{sha:parent}],message});trees.set(tr,{truncated:false,tree:Object.entries(f).map(([path,x])=>({path,type:'blob',mode:'100644',sha:x.sha}))});return tr;
 }
 record(approvedCommit,pair,sha(998),'source');
 const reader={commit:async h=>commits.get(h),file:async(p,h)=>files.get(h)?.[p],runs:async h=>({total_count:1,workflow_runs:[{id:runIds.get(h)}]}),run:async id=>runs.get(id),jobs:async id=>jobs.get(id),log:async id=>logs.get(id)};
 for(const project of PROJECTS){
  const base=sha(n++),claim=sha(n++),run=n+1000,job=n+2000;
  record(base,pair,approvedCommit,'base');const claimed=await reserve(pair,{baseCommit:base,project,round:1}),t=claimed.journal.records.at(-1),message='AL514 READONLY DISPATCH '+t.id;
  record(claim,claimed,base,message);
  const event={repository:{full_name:repo},sender:owner,ref,after:claim,before:base,forced:false,deleted:false,head_commit:{message}};
  const context={repository:repo,ref,eventName:'push',actor:'Dannymor94',actorId:owner.id,attempt:1,runId:run,commit:claim};
  const output=await workerRecord({event,context,pair:claimed});
  runIds.set(claim,run);runs.set(run,{id:run,run_attempt:1,head_sha:claim,head_branch:branch,path:WORKER_PINS[0],actor:owner,triggering_actor:owner,repository:{full_name:repo},head_repository:{full_name:repo},event:'push',status:'completed',conclusion:'success'});
  jobs.set(run,{total_count:1,jobs:[{id:job,name:'readonly-worker',run_id:run,run_attempt:1,head_sha:claim,status:'completed',conclusion:'success',steps:[{name:'Fixed read-only result',status:'completed',conclusion:'success',started_at:time,completed_at:time}]}]});
  logs.set(job,[time+' ##[group]GITHUB_TOKEN Permissions',time+' Contents: read',time+' Metadata: read',time+' ##[endgroup]',time+' Cache mode: write',time+' AL514_DISPATCH_RESULT '+JSON.stringify(output)].join('\n'));
  pair=await publish(claimed,await verifyDispatch({reader,approvedCommit,claimCommit:claim,current:claimed,runId:run}));
 }
 head=sha(n++);tree=record(head,pair,approvedCommit,'current');
 const current={head,pair},plan=await makeDeliveryPlan(current),callbacks=plan.items.map(x=>expectedCallback(x.identity));
 const authorize=async p=>({confirmation:p.confirmation,owner_id:owner.id,source:'TRUSTED_INTERACTIVE_OWNER_ATTESTATION'});
 const provider={ref:async()=>head,commit:async(_,h)=>commits.get(h),tree:async(_,t)=>trees.get(t),file:async(_,p,h)=>files.get(h)?.[p],
  createTree:async(_,b,e)=>{assert.equal(b,tree);assert.deepEqual(e.map(x=>x.path),['cloud-batch.json','dispatch-journal.json']);const t=sha(700+n++);trees.set(t,{pending:{ledger:JSON.parse(e[0].content),journal:JSON.parse(e[1].content)}});return t},
  createCommit:async(_,parent,t,message)=>{assert.equal(parent,head);assert.match(message,/^AL514 READONLY ACCEPT /);const h=sha(800+n++);record(h,trees.get(t).pending,parent,message);return h},
  updateRef:async(_,b,h,expected,force)=>{assert.equal(b,branch);assert.equal(expected,head);assert.equal(force,false);writes++;if(mode==='conflict')return false;head=h;tree=commits.get(h).tree.sha;if(mode==='lost')throw Error('LOST');return true}
 };
 return {current,plan,callbacks,authorize,reader,approvedCommit,provider,logs,writes:()=>writes,mode:v=>mode=v};
}
const args=f=>({current:f.current,plan:f.plan,callbacks:f.callbacks,reader:f.reader,approvedCommit:f.approvedCommit,authorize:f.authorize});
test('three exact delivery proofs release only next round and retain journal',async()=>{const f=await fixture(),next=await planDelivered(args(f));assert.equal(next.ledger.revision,15);assert.deepEqual(next.journal,f.current.pair.journal);assert.ok(next.ledger.projects.every(p=>p.rounds[0].state==='ACKED'&&p.rounds[0].receipt.owner_id===owner.id&&p.rounds[1].state==='READY'&&p.rounds[2].state==='WAITING'));assert.equal(new Set(next.ledger.projects.map(p=>p.rounds[0].receipt.id)).size,3);});
for(const [name,alter,err] of [
 ['no explicit human attestation',a=>a.authorize=undefined,'INTERACTIVE_AUTHORIZER_REQUIRED'],
 ['generic go not an attestation',a=>a.authorize=async()=>({confirmation:'go',owner_id:owner.id,source:'TRUSTED_INTERACTIVE_OWNER_ATTESTATION'}),'OWNER_ATTESTATION_REQUIRED'],
 ['callback cannot substitute authorizer',a=>a.authorize=async p=>({confirmation:p.confirmation,owner_id:owner.id,source:'BROWSER_CALLBACK'}),'OWNER_ATTESTATION_REQUIRED'],
 ['wrong owner',a=>a.authorize=async p=>({confirmation:p.confirmation,owner_id:1,source:'TRUSTED_INTERACTIVE_OWNER_ATTESTATION'}),'OWNER_ATTESTATION_REQUIRED'],
 ['missing callback',a=>a.callbacks=a.callbacks.slice(1),'CALLBACK_SET_MISMATCH'],
 ['duplicate callback',a=>a.callbacks=[a.callbacks[0],a.callbacks[0],a.callbacks[2]],'CALLBACK_SET_MISMATCH'],
 ['stale head',a=>a.current={...a.current,head:sha(12345)},'STALE_DELIVERY_PLAN'],
 ['forged item',a=>a.plan={...a.plan,items:a.plan.items.slice(1)},'STALE_DELIVERY_PLAN']
])test(name,async()=>{const f=await fixture(),a=args(f);alter(a);await assert.rejects(planDelivered(a),new RegExp(err));assert.equal(f.writes(),0);});
test('historical log missing cannot authorize',async()=>{const f=await fixture();f.logs.clear();await assert.rejects(planDelivered(args(f)),/BAD_LOG/);});
test('STOP and per-project pause affect plan',async()=>{const f=await fixture(),p=await control(f.current.pair,{type:'PAUSE',project:'demo-B'});assert.equal((await makeDeliveryPlan({head:f.current.head,pair:p})).items.length,2);await assert.rejects(makeDeliveryPlan({head:f.current.head,pair:await control(p,{type:'STOP'})}),/STOPPED_OR_UNRESOLVED/);});
for(const mode of ['ok','lost','conflict'])test('separate acceptance store '+mode+' one expected-head write',async()=>{const f=await fixture();f.mode(mode);const store=createDispatchStore({provider:f.provider,reader:f.reader,approvedCommit,allowWrites:true,interactiveAuthorizer:f.authorize});const out=await store.acceptDelivered({plan:f.plan,callbacks:f.callbacks});assert.equal(out.status,mode==='ok'?'APPLIED':mode==='lost'?'RECONCILED':'RECONCILE_REQUIRED');assert.equal(f.writes(),1);if(mode!=='conflict')assert.ok((await store.read()).pair.ledger.projects.every(p=>p.rounds[0].state==='ACKED'));});
test('generic CAS cannot bypass separate acceptance method',async()=>{const f=await fixture(),store=createDispatchStore({provider:f.provider,reader:f.reader,approvedCommit,allowWrites:true,interactiveAuthorizer:f.authorize});await assert.rejects(store.cas(f.current.head,await planDelivered(args(f))),/OPERATION_NOT_ENABLED/);assert.equal(f.writes(),0);});
test('store requires explicit opt-in authorizer and write permission',async()=>{const f=await fixture(),ro=createDispatchStore({provider:f.provider,reader:f.reader,approvedCommit,interactiveAuthorizer:f.authorize}),noAuth=createDispatchStore({provider:f.provider,reader:f.reader,approvedCommit,allowWrites:true});await assert.rejects(ro.acceptDelivered({plan:f.plan,callbacks:f.callbacks}),/WRITE_DISABLED/);await assert.rejects(noAuth.acceptDelivered({plan:f.plan,callbacks:f.callbacks}),/INTERACTIVE_AUTHORIZER_REQUIRED/);assert.equal(f.writes(),0);});
