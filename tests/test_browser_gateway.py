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
assert.deepEqual(m.background,{service_worker:'worker.mjs',type:'module'});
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
const seed=()=>({schema:1,revision:0,commands:IDS.map((id,i)=>({command_id:id,project_id:'autoLoop',session_generation:1,depends_on:i?IDS[i-1]:null,state:i?'WAITING':'READY',claim_id:null,evidence_comment_id:null}))});
const html=readFileSync('browser-gateway/popup.html','utf8');
assert.ok(html.indexOf('id="status"')<html.indexOf('id="alias"'));
assert.match(commandText(ready(seed())),/SMOKE-DYN-001/);
let q=seed();
q.commands[1].state='READY';
assert.throws(()=>validateQueue(q));
q=seed();q.commands[0].state='CLAIMED';q.commands[0].claim_id='claim-test-000001';
assert.equal(ready(q),null);
q.commands[0].state='UNKNOWN';assert.equal(ready(q),null);
q.commands[0].state='ACKED';q.commands[0].evidence_comment_id=123;
q.commands[1].state='READY';assert.equal(ready(q).command_id,IDS[1]);
q=seed();
const response=()=>({ok:true,json:async()=>({encoding:'base64',sha:'a'.repeat(40),content:Buffer.from(JSON.stringify(q)).toString('base64')})});
assert.equal((await fetchQueue(async()=>response())).revision,0);
await assert.rejects(()=>fetchQueue(async()=>({ok:false,status:403})),/403/);
const a='https://chatgpt.com/g/g-p-demo/c/abcdefgh-1234';
let current=a,clipboard='old',store={routes:{autoLoop:{url:a,generation:1}},receipts:{}},els={};
function reset(){els=Object.fromEntries(['alias','confirm','bind','open','fetch','copy','preview','status','routeState','receiptState','queueState'].map(id=>[id,{value:id==='alias'?'autoLoop':'',checked:false,disabled:true,dataset:{},textContent:'',addEventListener(ev,fn){this[ev]=fn}}]))}
globalThis.document={getElementById:id=>els[id]};
globalThis.chrome={tabs:{query:async()=>[{url:current}],create:async()=>{}},storage:{local:{get:async()=>structuredClone(store),set:async v=>{store={...store,...structuredClone(v)}}},onChanged:{addListener(){}}}};
Object.defineProperty(globalThis,'navigator',{configurable:true,value:{locks:{request:async(_,fn)=>fn()},clipboard:{writeText:async t=>{clipboard=t}}}});
globalThis.fetch=async()=>response();
const tick=()=>new Promise(r=>setTimeout(r,0));
reset();await import('./browser-gateway/popup.mjs?first');await tick();
assert.match(els.routeState.textContent,/совпадает/);
assert.equal(els.copy.disabled,false);
await els.copy.click();assert.match(clipboard,/SMOKE-DYN-001/);
assert.equal(store.receipts[IDS[0]].state,'COPIED_NOT_SENT');
assert.equal(els.copy.disabled,true);
clipboard='TEST-123';reset();await import('./browser-gateway/popup.mjs?reload');await tick();
assert.equal(els.copy.disabled,true);await els.fetch.click();assert.equal(els.copy.disabled,true);
await els.copy.click();assert.equal(clipboard,'TEST-123');
// Central ACK persists even if local extension storage is reset.
q.commands[0].state='ACKED';q.commands[0].claim_id='claim-test-000001';q.commands[0].evidence_comment_id=123;
q.commands[1].state='READY';q.revision=2;store.receipts={};
await els.fetch.click();assert.match(els.preview.value,/SMOKE-DYN-002/);
current='https://chatgpt.com/c/abcdefgh-5678';await els.fetch.click();
assert.equal(els.copy.disabled,true);assert.match(els.routeState.textContent,/другой чат/);
current=a;await els.fetch.click();assert.equal(els.copy.disabled,false);
// Stale preview must not copy if command became claimed elsewhere.
q.commands[1].state='CLAIMED';q.commands[1].claim_id='claim-test-000002';q.revision=3;
await els.copy.click();assert.equal(clipboard,'TEST-123');assert.equal(els.copy.disabled,true);
assert.match(els.status.textContent,/Очередь изменилась/);
globalThis.fetch=async()=>({ok:false,status:429});await els.fetch.click();
assert.equal(els.copy.disabled,true);assert.match(els.queueState.textContent,/UNKNOWN/);
"""
        subprocess.run(["node", "--input-type=module", "-e", code],
                       cwd=ROOT, check=True, timeout=20)

    def test_worker_syntax(self):
        subprocess.run(["node", "--check", "browser-gateway/worker.mjs"],
                       cwd=ROOT, check=True, timeout=20)
