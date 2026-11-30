"""AL-505A public dashboard contract; no real network or credentials."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MobileDashboardSmokeTests(unittest.TestCase):
    def test_core(self):
        code = r"""
import assert from 'node:assert/strict';
import {API,COMMAND,chatRoute,commandText,ciState,snapshot,json} from './mobile-dashboard/core.mjs';
import {readFileSync} from 'node:fs';
const sha='a'.repeat(40);
const run={id:123,head_sha:sha,event:'pull_request',name:'Contract integrity',status:'completed',conclusion:'success'};
const route='https://chatgpt.com/g/g-p-example/c/abcd1234';
assert.equal(chatRoute(route+'?x=1#test'),route);
assert.equal(chatRoute('https://chatgpt.com/c/abcd1234'),'https://chatgpt.com/c/abcd1234');
for(const u of ['https://chatgpt.com.evil/c/abcd1234','https://chatgpt.com/','https://a@chatgpt.com/c/abcd1234','javascript:alert(1)',null]) assert.throws(()=>chatRoute(u));
assert.match(commandText(COMMAND),/SMOKE-MOBILE-001/);
assert.equal(commandText(JSON.parse(readFileSync('mobile-dashboard/command.json','utf8'))),commandText(COMMAND));
for(const c of [null,{...COMMAND,project_id:'other'},{...COMMAND,session_generation:2},{...COMMAND,extra:'evil'}]) assert.throws(()=>commandText(c));
assert.equal(ciState(sha,[run]).label,'PASS');
assert.equal(ciState(sha,[{...run,head_sha:'b'.repeat(40)}]).label,'UNKNOWN');
assert.equal(ciState(sha,[{...run,event:'push'}]).label,'UNKNOWN');
assert.equal(ciState(sha,[{...run,conclusion:'failure'}]).label,'FAILURE');
assert.equal(ciState(sha,[{...run,status:'in_progress',conclusion:null}]).label,'IN_PROGRESS');
assert.equal(ciState(sha,[]).label,'UNKNOWN');
const requests=[];
const fake=async(url,opts)=>{
  requests.push(url);
  assert.equal(opts.credentials,'omit');
  assert.equal(opts.redirect,'error');
  assert.equal(opts.cache,'no-store');
  assert.ok(url.startsWith(API+'/'));
  const value=url.includes('/issues/')?{state:'open'}:url.includes('/pulls/')?{number:8,state:'open',draft:true,head:{sha}}:{workflow_runs:[run]};
  return {ok:true,json:async()=>value};
};
const s=await snapshot(fake);
assert.equal(s.pr.state,'DRAFT');assert.equal(s.pr.ci.label,'PASS');assert.equal(s.partial,false);assert.equal(requests.length,5);
const fail=await snapshot(async()=>({ok:false,status:403}));
assert.equal(fail.partial,true);assert.equal(fail.pr.ci.label,'UNKNOWN');assert.ok(fail.issues.every(i=>i.state==='UNKNOWN'));
const partial=await snapshot(async(url,opts)=>url.includes('/actions/')?{ok:false,status:429}:fake(url,opts));
assert.equal(partial.pr.state,'DRAFT');assert.equal(partial.pr.ci.label,'UNKNOWN');assert.equal(partial.partial,true);
await assert.rejects(()=>json(API,async()=>({ok:false,status:404})),/HTTP 404/);
const html=readFileSync('mobile-dashboard/index.html','utf8');
assert.match(html,/name="viewport"/);
assert.match(html,/READ ONLY/);
assert.match(html,/connect-src https:\/\/api\.github\.com https:\/\/raw\.githubusercontent\.com/);
assert.doesNotMatch(html,/<script[^>]*src="https:/);
const m=JSON.parse(readFileSync('mobile-dashboard/manifest.webmanifest','utf8'));
assert.equal(m.display,'standalone');assert.equal(m.scope,'./');
"""
        subprocess.run(["node", "--input-type=module", "-e", code],
                       cwd=ROOT, check=True, timeout=20)

    def test_app_syntax(self):
        subprocess.run(["node", "--check", "mobile-dashboard/app.mjs"],
                       cwd=ROOT, check=True, timeout=20)
