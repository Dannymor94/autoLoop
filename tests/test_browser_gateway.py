"""AL-502 synthetic JS gateway checks, executed by existing contract CI."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BrowserGatewayTests(unittest.TestCase):
    def test_gateway_core(self):
        code = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {chatRoute,register,validate,authorize,message} from './browser-gateway/core.mjs';
const a='https://chatgpt.com/g/g-p-demo/c/abcdefgh-1234';
const b='https://chatgpt.com/c/abcdefgh-5678';
const c=JSON.parse(readFileSync('browser-gateway/command.json','utf8'));
const routes=register({},'autoLoop',a,true);
assert.equal(chatRoute(a+'?x=1#test').url,a);
assert.equal(chatRoute(a).project,'g-p-demo');
assert.equal(chatRoute(b).project,null);
for (const u of ['https://chatgpt.com.evil.example/c/abcdefgh','https://chatgpt.com/','https://chatgpt.com/g/g-p-demo/project','http://chatgpt.com/c/abcdefgh','https://x@chatgpt.com/c/abcdefgh']) assert.throws(()=>chatRoute(u));
assert.throws(()=>register({},'autoLoop',a,false));
assert.throws(()=>register(routes,'autoLoop',b,true));
assert.throws(()=>register(routes,'other',a,true));
const multi=register(routes,'other',b,true);
assert.equal(Object.keys(multi).length,2);
assert.equal(authorize(c,multi,a,{}),message(c));
assert.throws(()=>authorize(c,multi,b,{}));
assert.throws(()=>authorize(c,{},a,{}));
assert.throws(()=>authorize(c,{autoLoop:{...routes.autoLoop,generation:2}},a,{}));
assert.throws(()=>authorize(c,multi,a,{'SMOKE-WEB-003':{state:'COPY_RESERVED'}}));
assert.throws(()=>authorize(c,multi,a,{'SMOKE-WEB-003':{state:'COPIED_NOT_SENT'}}));
for(const bad of [{...c,project_id:'other'},{...c,session_generation:2},{...c,command_id:'other'},{...c,extra:'x'},null]) assert.throws(()=>validate(bad));
const m=JSON.parse(readFileSync('browser-gateway/manifest.json','utf8'));
assert.equal(m.manifest_version,3);
assert.deepEqual(m.permissions,['activeTab','storage','clipboardWrite','alarms']);
assert.deepEqual(m.host_permissions,['https://api.github.com/*']);
assert.equal(m.content_scripts,undefined);
assert.deepEqual(m.background,{service_worker:'multi-worker.mjs',type:'module'});
assert.equal(m.action.default_popup,'multi-popup.html');
"""
        subprocess.run(["node", "--input-type=module", "-e", code],
                       cwd=ROOT, check=True, timeout=20)

    def test_popup_syntax(self):
        subprocess.run(["node", "--check", "browser-gateway/popup.mjs"],
                       cwd=ROOT, check=True, timeout=20)

    def test_dynamic_queue_and_popup(self):
        code = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {IDS,validateQueue,ready,fetchQueue,commandText} from './browser-gateway/queue.mjs';
import {createPoller,validateObservation,badgeFor,delayFor} from './browser-gateway/polling.mjs';
import {view,recoverReceipt} from './browser-gateway/view.mjs';
const seed=()=>({schema:1,revision:0,commands:IDS.map((id,i)=>({command_id:id,project_id:'autoLoop',session_generation:1,depends_on:i?IDS[i-1]:null,state:i?'WAITING':'READY',claim_id:null,evidence_comment_id:null}))});
const q=seed(), c=ready(q);
const html=readFileSync('browser-gateway/popup.html','utf8');
assert.ok(html.indexOf('id="status"')<html.indexOf('id="settings"'));
assert.match(commandText(c),/SMOKE-UX-001/);
let bad=seed();bad.commands[1].state='READY';assert.throws(()=>validateQueue(bad));
const claimed=seed();claimed.revision=1;claimed.commands[0].state='CLAIMED';claimed.commands[0].claim_id='claim-test-000001';
assert.equal(ready(claimed),null);
const unknown=structuredClone(claimed);unknown.revision=2;unknown.commands[0].state='UNKNOWN';
assert.equal(ready(unknown),null);assert.throws(()=>validateObservation({snapshot:unknown},claimed));
const acked=structuredClone(claimed);acked.revision=2;acked.commands[0].state='ACKED';acked.commands[0].evidence_comment_id=123;acked.commands[1].state='READY';
assert.equal(ready(acked).command_id,IDS[1]);
assert.throws(()=>validateObservation({snapshot:acked},q));
const tampered=structuredClone(acked);tampered.commands[0].evidence_comment_id=124;
assert.throws(()=>validateObservation({snapshot:acked},tampered));
tampered.revision=3;assert.throws(()=>validateObservation({snapshot:acked},tampered));
let now=1000000,store={},calls=0,source=q,err=null;
const poll=createPoller({read:async()=>structuredClone(store),write:async v=>{store={...store,...structuredClone(v)}},fetcher:async()=>{calls++;if(err)throw err;return structuredClone(source)},now:()=>now});
const [o1,o2]=await Promise.all([poll.refresh(true),poll.refresh(true)]);
assert.equal(calls,1);assert.deepEqual(o1,o2);
await poll.refresh();assert.equal(calls,1);
assert.equal(badgeFor(o1).text,'1');
assert.equal(badgeFor(o1,{[c.command_id]:{state:'COPY_RESERVED'}}).text,'');
err=Object.assign(Error('429'),{retryAt:now+600000});
let o=await poll.refresh(true);assert.equal(o.error,'429');assert.equal(badgeFor(o).text,'?');
assert.equal(view(o,true,true,null).kind,'offline');
await poll.refresh(true);assert.equal(calls,2);
now+=600001;err=null;source=acked;o=await poll.refresh(true);
assert.equal(o.snapshot.revision,2);assert.equal(o.error,null);
assert.equal(delayFor({},3,now),720000);
const response=()=>({ok:true,json:async()=>({encoding:'base64',sha:'a'.repeat(40),content:Buffer.from(JSON.stringify(q)).toString('base64')})});
assert.equal((await fetchQueue(async()=>response())).revision,0);
await assert.rejects(()=>fetchQueue(async()=>({ok:false,status:429,headers:{get:k=>k==='retry-after'?'600':null}})),e=>e.retryAt>Date.now()+590000);
assert.equal(view({snapshot:q},false,true,null).kind,'wrong');
assert.equal(view({snapshot:claimed},true,true,null).kind,'claimed');
assert.equal(view({snapshot:unknown},true,true,null).kind,'unknown');
assert.equal(view({snapshot:q},true,true,{state:'COPIED_NOT_SENT'}).kind,'copied');
assert.throws(()=>recoverReceipt(q,c,{state:'COPY_RESERVED'},false));
assert.throws(()=>recoverReceipt(claimed,c,{state:'COPY_RESERVED'},true));
assert.throws(()=>recoverReceipt(q,c,{state:'COPIED_NOT_SENT'},true));
assert.equal(recoverReceipt(q,c,{state:'COPY_RESERVED'},true).reason,'OWNER_ATTESTED_NOT_SENT');
// Actual popup module with mocked Chrome and DOM.
const a='https://chatgpt.com/g/g-p-demo/c/abcdefgh-1234';
let current=a,clipboard='old',rejectCopy=true,ob={snapshot:q,checkedAt:now,error:null,nextAt:now+180000};
store={routes:{autoLoop:{url:a,generation:1}},receipts:{}};
let els={};
const ids=['bind','open','fetch','copy','recover','recoverConfirm','confirm','settings','routeState','queueState','progress','receiptState','taskTitle','status','recoverPanel','previewPanel','preview','connection','diagnostics'];
for(const id of ids)els[id]={checked:false,disabled:true,hidden:false,dataset:{},textContent:'',value:'',addEventListener(ev,fn){this[ev]=fn}};
globalThis.document={getElementById:id=>els[id]};
globalThis.chrome={tabs:{query:async()=>[{url:current}],create:async()=>{}},runtime:{sendMessage:async()=>({observation:structuredClone(ob)})},storage:{local:{get:async()=>structuredClone(store),set:async v=>{store={...store,...structuredClone(v)}}},onChanged:{addListener(){}}}};
Object.defineProperty(globalThis,'navigator',{configurable:true,value:{locks:{request:async(_,fn)=>fn()},clipboard:{writeText:async t=>{if(rejectCopy)throw Error('clipboard rejected');clipboard=t}}}});
await import('./browser-gateway/popup.mjs?al508');await new Promise(r=>setTimeout(r,0));
assert.equal(els.copy.disabled,false);
await els.copy.click();assert.equal(clipboard,'old');assert.equal(store.receipts[c.command_id].state,'COPY_RESERVED');
assert.equal(els.recoverPanel.hidden,false);assert.equal(els.recover.disabled,true);
els.recoverConfirm.checked=true;els.recoverConfirm.change();await new Promise(r=>setTimeout(r,0));
assert.equal(els.recover.disabled,false);await els.recover.click();
assert.equal(store.receipts[c.command_id],undefined);assert.equal(store.recoveryHistory.length,1);
rejectCopy=false;await els.copy.click();assert.match(clipboard,/SMOKE-UX-001/);
assert.equal(store.receipts[c.command_id].state,'COPIED_NOT_SENT');assert.equal(els.copy.hidden,true);
ob={snapshot:acked,checkedAt:now,error:null};current='https://chatgpt.com/c/abcdefgh-5678';
await els.fetch.click();assert.equal(els.copy.disabled,true);assert.equal(els.open.hidden,false);
current=a;await els.fetch.click();assert.equal(els.copy.disabled,false);
// Snapshot becomes claimed before copy; no write to clipboard.
const next=structuredClone(acked);next.revision=3;next.commands[1].state='CLAIMED';next.commands[1].claim_id='claim-test-000002';ob={snapshot:next,checkedAt:now,error:null};
clipboard='unchanged';await els.copy.click();assert.equal(clipboard,'unchanged');assert.equal(els.copy.disabled,true);
ob={snapshot:next,checkedAt:now,error:'429',nextAt:now+600000};await els.fetch.click();assert.equal(els.copy.disabled,true);assert.match(els.taskTitle.textContent,/Нет связи/);
"""
        subprocess.run(["node", "--input-type=module", "-e", code],
                       cwd=ROOT, check=True, timeout=20)

    def test_worker_syntax(self):
        subprocess.run(["node", "--check", "browser-gateway/worker.mjs"],
                       cwd=ROOT, check=True, timeout=20)
