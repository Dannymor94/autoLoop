"""Node protocol and syntax tests for Chrome pilot, no actual browser/network."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class PrivateBrowserTests(unittest.TestCase):
    def test_syntax_and_protocol(self):
        for name in ("core.mjs","popup.mjs"):
            subprocess.run(["node","--check",str(ROOT/"browser-private"/name)],check=True,capture_output=True,text=True)
        subprocess.run(["node","--check",str(ROOT/"web/app.js")],check=True,capture_output=True,text=True)
        program = r"""
import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
Object.defineProperty(globalThis,"crypto",{value:webcrypto,configurable:true});
import {validRoute,validTicket,canonical,sha256,validateScope,verifyPayload} from "./browser-private/core.mjs";
const url="https://chatgpt.com/c/synthetic-chat-0001";
assert(validRoute(url));
for(const bad of [url+"?x=1",url+"\n",url+"/",url+"#x","https://chatgpt.com.evil.invalid/c/synthetic-chat-0001"])assert(!validRoute(bad));
assert(validTicket("a".repeat(43)));assert(!validTicket("a".repeat(43)+"\n"));
const p={worker_id:"browser-gateway",project_id:"A",task_id:"T",attempt_id:"X",generation:1,fencing_token:1,instructions:"Тест",instructions_hash:await sha256("Тест"),acceptance_spec_hash:"b".repeat(64)};
const row={...p,request_id:"R",chat_url:url,delivery_state:"READY",payload_digest:await sha256(canonical(p))};
const res={request_id:"R",payload_digest:row.payload_digest,payload:p,delivery_state:"RESERVED",manual_send_required:true};
assert.equal(validateScope(row,url),row);
assert.throws(()=>validateScope(row,url+"-other"));
assert((await verifyPayload(row,res)).endsWith("Тест"));
for(const tampered of [{...p,generation:2},{...p,instructions:"wrong"},{...p,acceptance_spec_hash:"c".repeat(64)}]){
 await assert.rejects(verifyPayload(row,{...res,payload:tampered}));
}
assert.throws(()=>canonical({x:1.2}));
"""
        subprocess.run(["node","--input-type=module","-e",program],cwd=ROOT,check=True,capture_output=True,text=True)
