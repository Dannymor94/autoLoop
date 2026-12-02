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
assert.deepEqual(m.permissions,['activeTab','storage','clipboardWrite']);
assert.deepEqual(m.host_permissions,['https://raw.githubusercontent.com/*']);
assert.equal(m.content_scripts,undefined);
assert.equal(m.background,undefined);
"""
        subprocess.run(["node", "--input-type=module", "-e", code],
                       cwd=ROOT, check=True, timeout=20)

    def test_popup_syntax(self):
        subprocess.run(["node", "--check", "browser-gateway/popup.mjs"],
                       cwd=ROOT, check=True, timeout=20)

    def test_popup_status_and_duplicate_after_reload(self):
        code = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const html=readFileSync('browser-gateway/popup.html','utf8');
assert.ok(html.indexOf('id="status"')<html.indexOf('id="alias"'));
assert.ok(html.indexOf('id="receiptState"')<html.indexOf('id="copy"'));
const c=readFileSync('browser-gateway/command.json','utf8');
const a='https://chatgpt.com/g/g-p-demo/c/abcdefgh-1234';
let current=a, clipboard='old';
let store={routes:{autoLoop:{url:a,generation:1}},receipts:{}};
let els={};
function reset(){
  els=Object.fromEntries(['alias','confirm','bind','open','fetch','copy','preview','status','routeState','receiptState'].map(id=>[id,{value:id==='alias'?'autoLoop':'',checked:false,disabled:true,dataset:{},textContent:'',addEventListener(ev,fn){this[ev]=fn}}]));
}
globalThis.document={getElementById:id=>els[id]};
globalThis.chrome={tabs:{query:async()=>[{url:current}],create:async()=>{}},storage:{local:{get:async()=>structuredClone(store),set:async v=>{store={...store,...structuredClone(v)}}},onChanged:{addListener(){}}}};
Object.defineProperty(globalThis,'navigator',{configurable:true,value:{locks:{request:async(_,fn)=>fn()},clipboard:{writeText:async t=>{clipboard=t}}}});
globalThis.fetch=async()=>({ok:true,text:async()=>c});
const tick=()=>new Promise(r=>setTimeout(r,0));
reset();
await import('./browser-gateway/popup.mjs?first');
await tick();
assert.match(els.routeState.textContent,/совпадает/);
assert.match(els.receiptState.textContent,/не копировалась/);
assert.equal(els.copy.disabled,true);
await els.fetch.click();
assert.equal(els.copy.disabled,false);
await els.copy.click();
assert.match(clipboard,/SMOKE-WEB-003/);
assert.equal(store.receipts['SMOKE-WEB-003'].state,'COPIED_NOT_SENT');
assert.equal(els.copy.disabled,true);
assert.match(els.receiptState.textContent,/повтор запрещён/);
clipboard='TEST-123';
reset();
await import('./browser-gateway/popup.mjs?reload');
await tick();
assert.match(els.receiptState.textContent,/повтор запрещён/);
await els.fetch.click();
assert.equal(els.copy.disabled,true);
await els.copy.click();
assert.equal(clipboard,'TEST-123');
store.receipts={};
current='https://chatgpt.com/c/abcdefgh-5678';
reset();
await import('./browser-gateway/popup.mjs?wrong');
await tick();
await els.fetch.click();
assert.equal(els.copy.disabled,true);
assert.match(els.routeState.textContent,/другой чат/);
await els.copy.click();
assert.equal(clipboard,'TEST-123');
assert.deepEqual(store.receipts,{});
"""
        subprocess.run(["node", "--input-type=module", "-e", code],
                       cwd=ROOT, check=True, timeout=20)
