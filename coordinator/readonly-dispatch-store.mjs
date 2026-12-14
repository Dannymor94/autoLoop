// Capability adapter for the existing GitHub connector, NOT a browser or Actions writer.
// Provider methods must be bound to the named repository; getRef/updateRef use exact branch.
// updateRef must enforce expectedHead and fast-forward, not an unconditional REST PATCH.
import {validatePair,reserve,publish,control} from './readonly-dispatch.mjs';
import {WORKER_PINS,verifyDispatch} from './readonly-dispatch-evidence.mjs';
import {planDelivered} from './readonly-delivery.mjs';
const REPO='Dannymor94/autoLoop',BRANCH='smoke/al-514-batch-2';
const req=(ok,code)=>{if(!ok)throw Error(code)};
const hex=s=>typeof s==='string'&&/^[a-f0-9]{40}$/.test(s);
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const files=['README.md','cloud-batch.json','dispatch-journal.json',...WORKER_PINS].sort();
export function createDispatchStore({provider,reader,approvedCommit,allowWrites=false,interactiveAuthorizer=null}){
 req(hex(approvedCommit),'APPROVED_COMMIT_REQUIRED');
 async function treeAt(head){
  req(hex(head),'BAD_HEAD');const c=await provider.commit(REPO,head);
  req(c?.sha===head&&hex(c.tree?.sha),'BAD_COMMIT');
  const t=await provider.tree(REPO,c.tree.sha);
  req(t?.truncated===false&&Array.isArray(t.tree),'BAD_TREE');
  const blobs=t.tree.filter(e=>e.type==='blob');
  req(blobs.length===files.length&&eq(blobs.map(e=>e.path).sort(),files)&&blobs.every(e=>hex(e.sha)&&e.mode==='100644')&&t.tree.every(e=>e.type==='blob'||e.type==='tree'),'TREE_SCOPE_CHANGED');
  return {tree:c.tree.sha,blobs:Object.fromEntries(blobs.map(e=>[e.path,e.sha]))};
 }
 async function read(){
  const head=await provider.ref(REPO,BRANCH);const current=await treeAt(head),approved=await treeAt(approvedCommit);
  for(const path of [...WORKER_PINS,'README.md'])req(current.blobs[path]===approved.blobs[path],'SOURCE_CHANGED');
  async function json(path){const f=await provider.file(REPO,path,head);req(f?.sha===current.blobs[path]&&typeof f.content==='string'&&f.content.length<=36000,'BAD_FILE');return JSON.parse(f.content)}
  const pair=await validatePair({ledger:await json('cloud-batch.json'),journal:await json('dispatch-journal.json')});
  req(await provider.ref(REPO,BRANCH)===head,'HEAD_CHANGED_DURING_READ');
  return {head,pair};
 }
 async function cas(expectedHead,next){
  req(allowWrites===true,'WRITE_DISABLED');req(hex(expectedHead),'BAD_HEAD');const live=await read();
  req(live.head===expectedHead,'CAS_PRECONDITION_CHANGED');await validatePair(next,live.pair);
  const a=live.pair.journal.records.at(-1),b=next.journal.records.at(-1);let message;
  if(next.journal.records.length===live.pair.journal.records.length+1&&b?.state==='RESERVED'){
   req(eq(next,await reserve(live.pair,{baseCommit:expectedHead,project:b.project,round:b.round})),'INVALID_RESERVATION');
   message='AL514 READONLY DISPATCH '+b.id;
  }else if(a?.state==='RESERVED'&&b?.state==='PUBLISHED'&&a.id===b.id){
   const p=b.publication;
   req(reader,'EVIDENCE_READER_REQUIRED');
   const proof=await verifyDispatch({reader,approvedCommit,claimCommit:p.input_commit,current:live.pair,runId:p.run_id});
   req(eq(next,await publish(live.pair,proof)),'INVALID_PUBLICATION');
   message='AL514 READONLY RESULT '+a.id;
  }else if(eq(next.journal,live.pair.journal)){
   const ops=[{type:'STOP'},{type:'RESUME'},...live.pair.ledger.projects.flatMap(p=>[{type:'PAUSE',project:p.id},{type:'UNPAUSE',project:p.id}])];
   const matched=[];
   for(const op of ops){let planned;try{planned=await control(live.pair,op)}catch{continue}if(eq(next,planned))matched.push(op)}
   req(matched.length===1,'OPERATION_NOT_ENABLED');
   message='AL514 READONLY CONTROL '+matched[0].type+(matched[0].project?' '+matched[0].project:'');
  }else throw Error('OPERATION_NOT_ENABLED');
  await writePair(expectedHead,next,message);
 }
 async function writePair(expectedHead,next,message){
  const base=await treeAt(expectedHead);
  const tree=await provider.createTree(REPO,base.tree,[
   {path:'cloud-batch.json',mode:'100644',type:'blob',content:JSON.stringify(next.ledger,null,2)+'\n'},
   {path:'dispatch-journal.json',mode:'100644',type:'blob',content:JSON.stringify(next.journal,null,2)+'\n'}
  ]);
  req(hex(tree),'BAD_NEW_TREE');
  const commit=await provider.createCommit(REPO,expectedHead,tree,message);req(hex(commit),'BAD_NEW_COMMIT');
  // No force, no retry. Exact readback is performed by commitPair.
  req(await provider.updateRef(REPO,BRANCH,commit,expectedHead,false)===true,'CAS_NOT_CONFIRMED');
 }
 // A separate opt-in method; generic CAS still rejects ACCEPT. An independent trusted
 // host authorizer is mandatory, and is never constructed from callback contents.
 async function acceptDelivered({plan,callbacks}){
  req(allowWrites===true,'WRITE_DISABLED');req(typeof interactiveAuthorizer==='function'&&reader,'INTERACTIVE_AUTHORIZER_REQUIRED');
  const current=await read();
  const next=await planDelivered({current,plan,callbacks,reader,approvedCommit,authorize:interactiveAuthorizer});
  const live=await read();req(live.head===current.head&&eq(live.pair,current.pair),'CAS_PRECONDITION_CHANGED');
  let failed=false;try{await writePair(current.head,next,'AL514 READONLY ACCEPT '+plan.digest);}catch{failed=true;}
  try{const after=await read();if(after.head!==current.head&&eq(after.pair,next))return {status:failed?'RECONCILED':'APPLIED',head:after.head,revision:next.ledger.revision};}catch{}
  return {status:'RECONCILE_REQUIRED',head:null,revision:null};
 }
 return Object.freeze({read,cas,acceptDelivered});
}
