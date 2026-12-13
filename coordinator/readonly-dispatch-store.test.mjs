import {test} from 'node:test';
import assert from 'node:assert/strict';
import {initial} from './cloud-batch.mjs';
import {emptyJournal,reserve,control,commitPair} from './readonly-dispatch.mjs';
import {WORKER_PINS} from './readonly-dispatch-evidence.mjs';
import {createDispatchStore} from './readonly-dispatch-store.mjs';
const repo='Dannymor94/autoLoop',branch='smoke/al-514-batch-2',sha=n=>n.toString(16).padStart(40,'0');
function fixture(){
 let head=sha(1),tree=sha(2),n=10,pair={ledger:initial(),journal:emptyJournal()},writes=0,mode='ok';
 const commits=new Map(),trees=new Map(),allFiles=new Map();
 function record(h,tr,p){
  const files=Object.fromEntries(['README.md',...WORKER_PINS].map((path,i)=>[path,{sha:sha(100+i),content:'fixed'}]));
  for(const [path,value] of [['cloud-batch.json',p.ledger],['dispatch-journal.json',p.journal]])files[path]={sha:sha(++n),content:JSON.stringify(value)};
  allFiles.set(h,files);commits.set(h,{sha:h,tree:{sha:tr}});trees.set(tr,{truncated:false,tree:Object.entries(files).map(([path,f])=>({path,type:'blob',mode:'100644',sha:f.sha}))});
 }
 record(head,tree,pair);const approvedCommit=head;
 const provider={
  ref:async(r,b)=>{assert.equal(r,repo);assert.equal(b,branch);return head},
  commit:async(r,h)=>{assert.equal(r,repo);return commits.get(h)},
  tree:async(r,t)=>{assert.equal(r,repo);const obj=structuredClone(trees.get(t));if(mode==='extra-tree')obj.tree.push({path:'foreign',type:'blob',mode:'100644',sha:sha(999)});return obj},
  file:async(r,path,h)=>{assert.equal(r,repo);return allFiles.get(h)[path]},
  createTree:async(r,b,entries)=>{assert.equal(r,repo);assert.equal(b,tree);assert.deepEqual(entries.map(e=>e.path),['cloud-batch.json','dispatch-journal.json']);const tr=sha(++n);trees.set(tr,{pending:{ledger:JSON.parse(entries[0].content),journal:JSON.parse(entries[1].content)}});return tr},
  createCommit:async(r,parent,tr,message)=>{assert.equal(r,repo);assert.equal(parent,head);assert.match(message,/^AL514 READONLY (DISPATCH |CONTROL )/);const h=sha(++n);record(h,tr,trees.get(tr).pending);return h},
  updateRef:async(r,b,h,expected,force)=>{assert.equal(r,repo);assert.equal(b,branch);assert.equal(expected,head);assert.equal(force,false);writes++;if(mode==='conflict')return false;head=h;tree=commits.get(h).tree.sha;return true}
 };
 return {store:createDispatchStore({provider,approvedCommit,allowWrites:true}),readonly:createDispatchStore({provider,approvedCommit}),writes:()=>writes,mode:v=>mode=v};
}
test('exact branch and two-file atomic CAS with protected source pins',async()=>{const f=fixture(),before=await f.store.read(),next=await reserve(before.pair,{baseCommit:before.head,project:'autoLoop',round:1});assert.equal((await commitPair(before,next,f.store)).status,'APPLIED');assert.deepEqual((await f.store.read()).pair,next);assert.equal(f.writes(),1);});
test('default read-only store cannot mutate',async()=>{const f=fixture(),b=await f.readonly.read(),next=await control(b.pair,{type:'STOP'});await assert.rejects(f.readonly.cas(b.head,next),/WRITE_DISABLED/);assert.equal(f.writes(),0);});
test('unapproved extra tree path rejected',async()=>{const f=fixture();f.mode('extra-tree');await assert.rejects(f.store.read(),/TREE_SCOPE_CHANGED/);assert.equal(f.writes(),0);});
test('STOP control uses the same atomic CAS and no new ticket',async()=>{const f=fixture(),b=await f.store.read(),next=await control(b.pair,{type:'STOP'});assert.equal((await commitPair(b,next,f.store)).status,'APPLIED');assert.equal((await f.store.read()).pair.ledger.stopped,true);assert.equal(f.writes(),1);});
test('ref CAS conflict is not retried',async()=>{const f=fixture(),b=await f.store.read(),next=await reserve(b.pair,{baseCommit:b.head,project:'demo-B',round:1});f.mode('conflict');assert.equal((await commitPair(b,next,f.store)).status,'RECONCILE_REQUIRED');assert.equal(f.writes(),1);});
