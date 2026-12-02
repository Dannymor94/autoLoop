"""AL-504 routing and ledger isolation (no network writes)."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import multi_queue as mq


def seed():
    return {"schema":2,"epoch":mq.EPOCH,"revision":0,"commands":[
        {"command_id":f"SMOKE-MP-{p}-{n}","project_id":project,"session_generation":1,
         "depends_on":None if n==1 else f"SMOKE-MP-{p}-1","state":"READY" if n==1 else "WAITING",
         "claim_id":None,"evidence_comment_id":None}
        for p,project in enumerate(mq.PROJECTS,1) for n in (1,2)]}


class MultiQueueTests(unittest.TestCase):
    def test_isolation(self):
        q=seed()
        for p,project in enumerate(mq.PROJECTS,1):
            cid=f"SMOKE-MP-{p}-1"
            q=mq.transition(q,project,cid,"claim",f"claim-multi-test-{p:02}")
        self.assertEqual([x["state"] for x in q["commands"]],["CLAIMED","WAITING"]*3)
        q=mq.transition(q,"demo-A","SMOKE-MP-2-1","ack","claim-multi-test-02",123)
        self.assertEqual([x["state"] for x in q["commands"]],["CLAIMED","WAITING","ACKED","READY","CLAIMED","WAITING"])
        with self.assertRaises(ValueError):mq.transition(q,"autoLoop","SMOKE-MP-2-2","claim","claim-other-00001")
        with self.assertRaises(ValueError):mq.transition(q,"demo-A","SMOKE-MP-2-1","claim","claim-other-00001")
        with self.assertRaises(ValueError):mq.transition(q,"demo-B","SMOKE-MP-3-1","ack","claim-multi-test-03",123)

    def test_cas_and_reread(self):
        q=seed();claim="claim-multi-test-01"
        new=mq.transition(q,"autoLoop","SMOKE-MP-1-1","claim",claim)
        with patch.object(mq,"load",side_effect=[(q,"a"*40),(new,"b"*40)]),patch.object(mq,"request",return_value={}) as req:
            self.assertEqual(mq.execute("fake","autoLoop","SMOKE-MP-1-1","claim",claim),new)
            self.assertEqual(req.call_args.args[2]["sha"],"a"*40)
        with patch.object(mq,"load",return_value=(q,"a"*40)),patch.object(mq,"request",side_effect=RuntimeError("conflict")) as req:
            with self.assertRaises(RuntimeError):mq.execute("fake","autoLoop","SMOKE-MP-1-1","claim",claim)
            req.assert_called_once()

    def test_reconciler_unique_evidence(self):
        q=mq.transition(seed(),"demo-A","SMOKE-MP-2-1","claim","claim-multi-test-02")
        c={"id":123,"user":{"login":mq.OWNER},"issue_url":mq.API+"/issues/15","body":"AUTOLOOP_ACK SMOKE-MP-2-1 claim-multi-test-02"}
        new=mq.transition(q,"demo-A","SMOKE-MP-2-1","ack","claim-multi-test-02",123)
        with patch.object(mq,"load",return_value=(q,"a"*40)),patch.object(mq,"request",return_value=[c]),patch.object(mq,"execute",return_value=new) as ex:
            self.assertEqual(mq.reconcile("fake")[0]["command_id"],"SMOKE-MP-2-1")
            ex.assert_called_once_with("fake","demo-A","SMOKE-MP-2-1","ack","claim-multi-test-02",123)
        with patch.object(mq,"load",return_value=(q,"a"*40)),patch.object(mq,"request",return_value=[c,c]),patch.object(mq,"execute") as ex:
            with self.assertRaises(ValueError):mq.reconcile("fake")
            ex.assert_not_called()

    def test_browser_multi(self):
        code=r"""
import assert from 'node:assert/strict';
import {PROJECTS,EPOCH,validateMulti,readyFor,bindRoute,authorize,badgeFor,validateObservation} from './browser-gateway/multi.mjs';
import {createPoller} from './browser-gateway/polling.mjs';
const seed=()=>({schema:2,epoch:EPOCH,revision:0,commands:PROJECTS.flatMap((p,i)=>[1,2].map(n=>({command_id:'SMOKE-MP-'+(i+1)+'-'+n,project_id:p,session_generation:1,depends_on:n===1?null:'SMOKE-MP-'+(i+1)+'-1',state:n===1?'READY':'WAITING',claim_id:null,evidence_comment_id:null})))});
const q=seed(),a='https://chatgpt.com/c/abcdefgh-1234',b='https://chatgpt.com/c/abcdefgh-5678';
const routes=bindRoute(bindRoute({},'autoLoop',a,true),'demo-A',b,true);
assert.throws(()=>bindRoute(routes,'demo-B',a,true));
assert.throws(()=>bindRoute(routes,'autoLoop',b,true));
assert.equal(readyFor(q,'demo-A').command_id,'SMOKE-MP-2-1');
assert.throws(()=>authorize(q,'demo-A',routes,a,'SMOKE-MP-2-1'));
assert.equal(authorize(q,'demo-A',routes,b,'SMOKE-MP-2-1').project_id,'demo-A');
assert.equal(badgeFor({snapshot:q}).text,'3');
let bad=seed();bad.commands[3].state='READY';assert.throws(()=>validateMulti(bad));
let next=seed();next.revision=2;next.commands[2].state='ACKED';next.commands[2].claim_id='claim-multi-test-02';next.commands[2].evidence_comment_id=123;next.commands[3].state='READY';
assert.equal(readyFor(next,'autoLoop').command_id,'SMOKE-MP-1-1');
assert.equal(readyFor(next,'demo-A').command_id,'SMOKE-MP-2-2');
assert.throws(()=>validateObservation({snapshot:next},q));
let store={},calls=0;
const poll=createPoller({key:'isolated',validate:validateObservation,fetcher:async()=>{calls++;return q},read:async()=>store,write:async v=>{store={...store,...v}}});
await Promise.all([poll.refresh(true),poll.refresh(true)]);
assert.equal(calls,1);assert.equal(store.isolated.snapshot.epoch,EPOCH);
"""
        subprocess.run(["node","--input-type=module","-e",code],cwd=ROOT,check=True,timeout=20)
        for f in ("multi-popup.mjs","multi-worker.mjs"):
            subprocess.run(["node","--check","browser-gateway/"+f],cwd=ROOT,check=True,timeout=20)

    def test_popup_registry_persistence(self):
        code=r"""
import assert from 'node:assert/strict';
import {PROJECTS,EPOCH} from './browser-gateway/multi.mjs';
const a='https://chatgpt.com/c/abcdefgh-1234',b='https://chatgpt.com/c/abcdefgh-5678';
const q={schema:2,epoch:EPOCH,revision:0,commands:PROJECTS.flatMap((p,i)=>[1,2].map(n=>({command_id:'SMOKE-MP-'+(i+1)+'-'+n,project_id:p,session_generation:1,depends_on:n===1?null:'SMOKE-MP-'+(i+1)+'-1',state:n===1?'READY':'WAITING',claim_id:null,evidence_comment_id:null})))};
let store={routes:{autoLoop:{url:a,project:null,generation:1}},receipts:{}},current=a,clipboard='old',els={};
const ids=['alias','bind','open','fetch','copy','recover','recoverConfirm','confirm','settings','routeState','queueState','progress','receiptState','taskTitle','status','recoverPanel','previewPanel','preview','connection','diagnostics'];
function reset(){els=Object.fromEntries(ids.map(id=>[id,{checked:false,disabled:true,hidden:false,dataset:{},textContent:'',value:'',addEventListener(ev,fn){this[ev]=fn}}]))}
globalThis.document={getElementById:id=>els[id]};
globalThis.chrome={runtime:{id:'test-installation',sendMessage:async()=>({observation:{snapshot:q,error:null,checkedAt:1}})},tabs:{query:async()=>[{url:current}]},storage:{local:{get:async()=>structuredClone(store),set:async v=>{store={...store,...structuredClone(v)}}},onChanged:{addListener(){}}}};
Object.defineProperty(globalThis,'navigator',{configurable:true,value:{locks:{request:async(_,fn)=>fn()},clipboard:{writeText:async t=>{clipboard=t}}}});
reset();await import('./browser-gateway/multi-popup.mjs?first');await new Promise(r=>setTimeout(r,0));
assert.equal(els.copy.disabled,false);
const installation=store.gatewayRegistryV030.installation;
assert.equal(store.gatewayRegistryV030.routes.autoLoop.url,a);
els.alias.value='demo-A';await els.alias.change();
assert.equal(els.copy.disabled,true);
assert.equal(els.taskTitle.textContent,'Подключите рабочий чат');
els.confirm.checked=true;els.confirm.change();await new Promise(r=>setTimeout(r,0));
await els.bind.click();assert.equal(store.gatewayRegistryV030.routes['demo-A'],undefined);
current=b;els.confirm.checked=true;els.confirm.change();await new Promise(r=>setTimeout(r,0));
await els.bind.click();assert.equal(store.gatewayRegistryV030.routes['demo-A'].url,b);
reset();await import('./browser-gateway/multi-popup.mjs?reopened');await new Promise(r=>setTimeout(r,0));
assert.equal(store.gatewayRegistryV030.installation,installation);
assert.equal(els.alias.value,'demo-A');assert.equal(els.copy.disabled,false);
current=a;await els.fetch.click();assert.equal(els.copy.disabled,true);
current=b;await els.fetch.click();await els.copy.click();assert.match(clipboard,/SMOKE-MP-2-1/);
assert.equal(store.receipts['SMOKE-MP-2-1'].state,'COPIED_NOT_SENT');
assert.equal(store.receipts['SMOKE-MP-1-1'],undefined);
"""
        subprocess.run(["node","--input-type=module","-e",code],cwd=ROOT,check=True,timeout=20)
