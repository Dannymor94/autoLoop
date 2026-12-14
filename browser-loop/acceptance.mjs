// AL-514 synthetic acceptance candidate. No network, tokens, comment creation or execution.
import {validate} from "./core.mjs";
import {deliveryIdentity,matchesIdentity} from "./delivery-identity.mjs";
const OWNER=129791508, REPO="Dannymor94/autoLoop", BRANCH="smoke/al-514-chat-loop";
const WORKFLOW=".github/workflows/al514-chat-loop.yml";
const ISSUE="https://api.github.com/repos/"+REPO+"/issues/30";
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b); // normalized JSON inputs, conservative on key ordering
const require=(ok,code)=>{if(!ok)throw Error(code)};
const sha=s=>typeof s==="string"&&/^[a-f0-9]{40}$/.test(s);
const positive=n=>Number.isSafeInteger(n)&&n>0;
export function ackText(i){
 return "AL-514 OWNER DELIVERY ACK "+[i.repository,i.branch,i.path,i.epoch,i.revision,i.round,i.input_commit,i.run_id,i.run_attempt,i.result_sha256].join(" ");
}
// Inputs must come from an independent trusted GitHub reader, never the callback message.
// Adapter must exhaust comments pagination, fetch exact run attempt, exact input commit and logs,
// normalize the execute result from the designated successful job; missing evidence fails closed.
export async function planAcceptance({current,blob,identity,input,run,jobs,executeResult,comments,commentsComplete}){
 await validate(current);require(sha(blob),"BAD_BLOB");
 const actual=deliveryIdentity(current);require(matchesIdentity(identity,actual),"IDENTITY_CHANGED");
 const i=actual,n=i.round,r=current.rounds[n-1];
 await validate(input);require(input.revision===i.revision-2&&input.rounds[n-1].state==="READY","BAD_INPUT");
 require(input.rounds.every((x,j)=>j===n-1||eq(x,current.rounds[j])),"INPUT_HISTORY_CHANGED");
 require(run?.id===i.run_id&&run.run_attempt===i.run_attempt&&run.head_sha===i.input_commit&&run.head_branch===BRANCH&&run.path===WORKFLOW&&run.event==="push"&&run.status==="completed"&&run.conclusion==="success"&&run.actor?.id===OWNER&&run.actor?.login==="Dannymor94"&&run.repository?.full_name===REPO,"BAD_RUN");
 require(Array.isArray(jobs)&&jobs.length===2&&new Set(jobs.map(j=>j.id)).size===2,"BAD_JOBS");
 for(const [name,step] of [["checks","Fixed loop protocol tests"],["execute","CAS claim and fixed synthetic task"]]){
  const list=jobs.filter(j=>j.name===name);require(list.length===1,"BAD_JOB");
  const j=list[0];require(j.run_id===i.run_id&&j.run_attempt===i.run_attempt&&j.head_sha===i.input_commit&&j.status==="completed"&&j.conclusion==="success"&&Array.isArray(j.steps)&&j.steps.filter(s=>s.name===step&&s.conclusion==="success").length===1,"BAD_JOB");
 }
 require(executeResult?.status==="RESULT"&&executeResult.round===n&&executeResult.run_id===i.run_id&&executeResult.revision===i.revision&&executeResult.blob===blob,"BAD_EXECUTION_EVIDENCE");
 require(commentsComplete===true&&Array.isArray(comments),"INCOMPLETE_COMMENTS");
 const matching=comments.filter(c=>c.body===ackText(i));
 require(matching.length===1,"ACK_MISSING_OR_DUPLICATE");
 const c=matching[0];require(positive(c.id)&&c.user?.id===OWNER&&c.user?.login==="Dannymor94"&&c.issue_url===ISSUE&&typeof c.created_at==="string"&&c.created_at===c.updated_at&&Number.isFinite(Date.parse(c.created_at))&&Number.isFinite(Date.parse(run.updated_at))&&Date.parse(c.created_at)>=Date.parse(run.updated_at),"ACK_UNVERIFIED");
 require(!current.rounds.some(x=>x.ack===c.id),"ACK_REUSED");
 const next=structuredClone(current);
 next.rounds[n-1].state="ACKED";next.rounds[n-1].ack=c.id;next.revision++;
 if(n<3){require(next.rounds[n].state==="WAITING","BAD_NEXT");next.rounds[n].state="READY";next.revision++;}
 await validate(next,current);
 return {expectedBlob:blob,before:structuredClone(current),next,identity:actual};
}
// Only a trusted adapter may call this, with atomic blob-SHA CAS on fixed branch/path.
// Exactly one write attempt. No ACK comment creation, no execution, no automatic retry.
export async function acceptOnce(evidence,{read,cas}){
 const plan=await planAcceptance(evidence);
 const before=await read();
 require(before?.blob===plan.expectedBlob&&eq(before.snapshot,plan.before),"CAS_PRECONDITION_CHANGED");
 let writeError=false;
 try{await cas(plan.expectedBlob,structuredClone(plan.next));}catch{writeError=true;}
 try{
  const after=await read();
  if(sha(after?.blob)&&after.blob!==plan.expectedBlob){
   if(eq(after.snapshot,plan.next))return {status:writeError?"RECONCILED":"ACCEPTED",revision:plan.next.revision};
   // A successful acceptance may already have triggered the next run. Require a
   // valid monotonic extension with the exact accepted receipt preserved.
   await validate(after.snapshot,plan.next);
   if(after.snapshot.revision>plan.next.revision)return {status:"RECONCILED_ADVANCED",revision:after.snapshot.revision};
  }
 }catch{}
 return {status:"RECONCILE_REQUIRED",revision:null};
}
