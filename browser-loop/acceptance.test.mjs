import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
if(!globalThis.crypto)globalThis.crypto=webcrypto;
import {ackText,planAcceptance,acceptOnce} from "./acceptance.mjs";
import {deliveryIdentity} from "./delivery-identity.mjs";
const digests=["8cf925f1dce9d93e95f3d67288e388d219ab6e80c0d1314e23cfffc0d7ee32b2","b7c14b3845be2ed6dd28654ec69c13a08b79de272ad7de4c67350793dc9d55e1","a1badbfd6a31f52dd53aba8db4a3d1519152b5702b36697810865c0bb148f021"];
const repo="Dannymor94/autoLoop",branch="smoke/al-514-chat-loop",owner={id:129791508,login:"Dannymor94"};
function fixture(n=1){
 const current={schema:1,epoch:"al514-loop-1",revision:4*(n-1)+3,rounds:[1,2,3].map(round=>({round,state:round<n?"ACKED":round===n?"RESULT":"WAITING",claim:round<=n?{input_commit:String(round).repeat(40),run_id:100+round,run_attempt:1}:null,result:round<=n?{value:{check:"triangular-sum",n:round,value:round*(round+1)/2},sha256:digests[round-1]}:null,ack:round<n?200+round:null}))};
 const identity=deliveryIdentity(current),input=structuredClone(current);
 input.revision-=2;Object.assign(input.rounds[n-1],{state:"READY",claim:null,result:null});
 const run={id:identity.run_id,run_attempt:1,head_sha:identity.input_commit,head_branch:branch,path:".github/workflows/al514-chat-loop.yml",event:"push",status:"completed",conclusion:"success",actor:owner,repository:{full_name:repo},updated_at:"2026-12-12T10:00:00Z"};
 const jobs=[["checks","Fixed loop protocol tests"],["execute","CAS claim and fixed synthetic task"]].map(([name,step],i)=>({id:i+1,name,run_id:run.id,run_attempt:1,head_sha:run.head_sha,status:"completed",conclusion:"success",steps:[{name:step,conclusion:"success"}]}));
 const blob="a".repeat(40),comments=[{id:200+n,body:ackText(identity),user:owner,issue_url:"https://api.github.com/repos/"+repo+"/issues/30",created_at:"2026-12-12T10:01:00Z",updated_at:"2026-12-12T10:01:00Z"}];
 return {current,blob,identity,input,run,jobs,executeResult:{status:"RESULT",round:n,run_id:run.id,revision:current.revision,blob},comments,commentsComplete:true};
}
let count=0;
async function test(fn){await fn();count++}
await test(async()=>{for(const n of [1,2,3]){const e=fixture(n),p=await planAcceptance(e);assert.equal(p.next.revision,n===3?12:4*n+1);assert.equal(p.next.rounds[n-1].state,"ACKED");assert.equal(p.next.rounds.filter(r=>r.state==="READY").length,n===3?0:1);assert.equal(e.current.rounds[n-1].state,"RESULT")}});
for(const [mutate,error] of [
 [e=>e.identity.run_id++,"IDENTITY_CHANGED"],[e=>e.input.revision++,"Некорректная очередь"],[e=>e.run.run_attempt++,"BAD_RUN"],[e=>e.run.actor={id:1,login:"other"},"BAD_RUN"],[e=>e.run.head_sha="f".repeat(40),"BAD_RUN"],[e=>e.run.conclusion="failure","BAD_RUN"],[e=>e.run.path="wrong","BAD_RUN"],[e=>e.jobs[0].steps[0].conclusion="failure","BAD_JOB"],[e=>e.jobs[1].run_attempt++,"BAD_JOB"],[e=>e.jobs.push(e.jobs[1]),"BAD_JOBS"],[e=>e.executeResult.blob="c".repeat(40),"BAD_EXECUTION_EVIDENCE"],[e=>e.commentsComplete=false,"INCOMPLETE_COMMENTS"],[e=>e.comments=[],"ACK_MISSING_OR_DUPLICATE"],[e=>e.comments.push({...e.comments[0],id:777}),"ACK_MISSING_OR_DUPLICATE"],[e=>e.comments[0].user={id:2,login:"other"},"ACK_UNVERIFIED"],[e=>e.comments[0].issue_url="https://invalid","ACK_UNVERIFIED"],[e=>e.comments[0].updated_at="2026-12-12T10:02:00Z","ACK_UNVERIFIED"],[e=>e.comments[0].created_at=e.comments[0].updated_at="2026-12-12T09:00:00Z","ACK_UNVERIFIED"]
])await test(async()=>{const e=fixture();mutate(e);await assert.rejects(planAcceptance(e),x=>x.message===error)});
await test(async()=>{const e=fixture(2);e.comments[0].id=201;await assert.rejects(planAcceptance(e),/ACK_REUSED/)});
for(const mode of ["success","lost","conflict","read-failed","stale","advanced","advanced-tampered"]){
 await test(async()=>{const e=fixture();let reads=0,writes=0,live={snapshot:e.current,blob:e.blob};
 const read=async()=>{reads++;if(mode==="read-failed"&&reads===2)throw Error("READ");return structuredClone(mode==="stale"?{...live,blob:"f".repeat(40)}:live)};
 const cas=async(blob,next)=>{writes++;assert.equal(blob,live.blob);if(mode==="conflict")throw Error("409");live={snapshot:next,blob:"b".repeat(40)};if(mode.startsWith("advanced")){const later=fixture(2).current;later.rounds[0]=structuredClone(next.rounds[0]);if(mode==="advanced-tampered")later.rounds[0].ack=999;live={snapshot:later,blob:"c".repeat(40)};throw Error("lost response")}if(mode==="lost")throw Error("lost response")};
 if(mode==="stale"){await assert.rejects(acceptOnce(e,{read,cas}),/CAS_PRECONDITION_CHANGED/);assert.equal(writes,0)}
 else {const r=await acceptOnce(e,{read,cas});assert.equal(r.status,mode==="success"?"ACCEPTED":mode==="lost"?"RECONCILED":mode==="advanced"?"RECONCILED_ADVANCED":"RECONCILE_REQUIRED");assert.equal(writes,1)}
 });
}
console.log("AL-514 acceptance: "+count+" cases PASS");
