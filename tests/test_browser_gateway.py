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
