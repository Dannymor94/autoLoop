// Test the *built* browser module against a result published through the new transport.
// No actual network/chat/GitHub write. Invoked after exact integrated ZIP extraction.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import {initial,fixture,hash,PROJECTS} from '../coordinator/cloud-batch.mjs';
import {emptyJournal,reserve,publish,control} from '../coordinator/readonly-dispatch.mjs';
const root=resolve(process.argv[2]);
const {batchProjects,prepareBatchHandoff,fetchBatch}=await import(pathToFileURL(root+'/gateway-reference/batch-view.mjs').href);
let pair={ledger:initial(),journal:emptyJournal()};
const sha=n=>n.toString(16).padStart(40,'0');
for(const [i,p] of PROJECTS.entries()){
 pair=await reserve(pair,{baseCommit:sha(i+1),project:p,round:1});
 const t=pair.journal.records.at(-1),result=fixture(p,1);
 pair=await publish(pair,{ticket_id:t.id,base_commit:t.base_commit,project:p,round:1,input_commit:sha(i+20),run_id:i+100,run_attempt:1,job_id:i+200,result,sha256:await hash(result)});
}
const fetched=await fetchBatch(null,async()=>({ok:true,status:200,json:async()=>({encoding:'base64',sha:'a'.repeat(40),content:Buffer.from(JSON.stringify(pair.ledger)).toString('base64')})}));
assert.deepEqual(fetched,pair.ledger);
const registry=Object.fromEntries(PROJECTS.map((p,i)=>[p,{tabId:i+1,windowId:1,documentId:'doc'+i,url:'https://chatgpt.com/c/abcdefgh'+i}]));
const config={paused:false,disabled:[]};
const views=await batchProjects(fetched,{registry,config,fresh:true});
assert.deepEqual(views.map(p=>p.identity.project),PROJECTS);
for(const [i,p] of views.entries()){
 const h=await prepareBatchHandoff({preview:p.identity,snapshot:fetched,checkedAt:1000,now:1001,config,stopped:false,enabled:true,routeMatches:true,documentMatches:true,receiptExists:false,error:null});
 assert.equal(h.identity.run_id,i+100);assert.ok(h.text.includes('project='+p.alias));assert.equal(h.state,'PREPARED_NOT_SENT');
}
const stopped=await control(pair,{type:'STOP'});
const sv=await batchProjects(stopped.ledger,{registry,config,fresh:true});
assert.ok(sv.every(p=>p.identity===null&&p.paused));
console.log('PASS built Gateway compatibility: 3 distinct result identities, handoffs, STOP; schema unchanged');
