// Read-only AL-514 evidence collector, outside the browser. No live writer.
const PINS=Object.freeze({
  ".github/workflows/al514-chat-loop.yml": "fe9125630a3e06179231137a708cc3f3b3371ae0",
  "scripts/chat_loop.py": "c8b84640e3086ea0e8c08e06cf4bb08cb094e154",
  "scripts/browser_queue.py": "81ea60a6121e63e89760c598befe67a689664c20",
  "tests/test_chat_loop.py": "5e33ba4a967c499bf6e39b8155641fd05052a630"
});

function requireEvidence(ok,code){if(!ok)throw Error(code);}

function parseExecutionLog(log,step){
 const start=Date.parse(step?.started_at),end=Date.parse(step?.completed_at);
 requireEvidence(typeof log==="string"&&log.length<=2000000&&Number.isFinite(start)&&Number.isFinite(end)&&start<=end,"BAD_LOG");
 const lines=log.split(/\r?\n/).map(line=>{const m=line.match(/^(\S+)\s(.*)$/);return m?{at:Date.parse(m[1]),text:m[2]}:null});
 const objects=[];
 for(let i=0;i<lines.length;i++){
  const l=lines[i];if(!l||l.text.trim()!=="{"||l.at<start||l.at>=end+1000)continue;
  const block=lines.slice(i,i+7);
  if(block.length!==7||block.some(x=>!x||!Number.isFinite(x.at)||x.at<start||x.at>=end+1000)||block[6].text.trim()!=="}")continue;
  let obj;try{obj=JSON.parse(block.map(x=>x.text).join("\n"))}catch{continue}
  if(Object.keys(obj).sort().join(",")==="blob,revision,round,run_id,status"&&obj.status==="RESULT")objects.push(obj);
 }
 requireEvidence(objects.length===1,"MISSING_OR_AMBIGUOUS_RESULT_LOG");
 return objects[0];
}

async function collectEvidence(identity,reader){
 // Fixed scope. Independent trusted provider reader only; no write, no credentials in browser.
 const repo="Dannymor94/autoLoop",branch="smoke/al-514-chat-loop",path="loop-state.json";
 const safe=n=>Number.isSafeInteger(n)&&n>0,hex=(s,n)=>typeof s==="string"&&s.length===n&&/^[a-f0-9]+$/.test(s);
 requireEvidence(identity?.repository===repo&&identity.branch===branch&&identity.path===path&&identity.epoch==="al514-loop-1"&&safe(identity.round)&&identity.round<=3&&safe(identity.run_id)&&safe(identity.run_attempt)&&hex(identity.input_commit,40)&&hex(identity.result_sha256,64)&&identity.revision===4*(identity.round-1)+3,"BAD_IDENTITY");
 const {run_id:id,run_attempt:attempt,input_commit:commit}=identity;
 const readSnapshot=async ref=>{const f=await reader.file(path,ref);requireEvidence(hex(f?.sha,40)&&typeof f.content==="string"&&f.content.length<=20000,"BAD_BLOB");return {snapshot:JSON.parse(f.content),blob:f.sha};};
 const current=await readSnapshot(branch),row=current.snapshot.rounds?.[identity.round-1];
 requireEvidence(current.snapshot.epoch===identity.epoch&&current.snapshot.revision===identity.revision&&row?.round===identity.round&&row.state==="RESULT"&&row.claim?.input_commit===commit&&row.claim.run_id===id&&row.claim.run_attempt===attempt&&row.result?.sha256===identity.result_sha256,"IDENTITY_CHANGED");
 for(const [p,sha] of Object.entries(PINS)){const f=await reader.file(p,commit);requireEvidence(f?.sha===sha,"UNTRUSTED_SOURCE");}
 const input=await readSnapshot(commit);
 const run=await reader.json("/actions/runs/"+id+"/attempts/"+attempt);
 requireEvidence(run?.id===id&&run.run_attempt===attempt&&run.head_sha===commit&&run.repository?.full_name===repo&&run.head_branch===branch&&run.path===".github/workflows/al514-chat-loop.yml"&&run.event==="push"&&run.status==="completed"&&run.conclusion==="success"&&run.actor?.id===129791508&&run.actor?.login==="Dannymor94","BAD_RUN");
 const js=await reader.json("/actions/runs/"+id+"/attempts/"+attempt+"/jobs?per_page=100");
 requireEvidence(js?.total_count===2&&Array.isArray(js.jobs)&&js.jobs.length===2&&new Set(js.jobs.map(j=>j.id)).size===2,"BAD_JOBS");
 for(const [name,stepName] of [["checks","Fixed loop protocol tests"],["execute","CAS claim and fixed synthetic task"]]){
  const m=js.jobs.filter(j=>j.name===name);requireEvidence(m.length===1,"BAD_JOB");
  const j=m[0];requireEvidence(safe(j.id)&&j.run_id===id&&j.run_attempt===attempt&&j.head_sha===commit&&j.status==="completed"&&j.conclusion==="success"&&Array.isArray(j.steps)&&j.steps.filter(s=>s.name===stepName&&s.status==="completed"&&s.conclusion==="success").length===1,"BAD_JOB");
 }
 const execute=js.jobs.find(j=>j.name==="execute"),step=execute.steps.find(s=>s.name==="CAS claim and fixed synthetic task");
 const executeResult=parseExecutionLog(await reader.log(execute.id),step);
 requireEvidence(executeResult.round===identity.round&&executeResult.run_id===id&&executeResult.revision===identity.revision&&executeResult.blob===current.blob,"BAD_EXECUTION_EVIDENCE");
 const issue=await reader.json("/issues/30");requireEvidence(issue?.number===30&&Number.isSafeInteger(issue.comments)&&issue.comments>=0&&issue.comments<=1000,"BAD_ISSUE");
 const comments=[],seen=new Set();
 for(let page=1;page<=11;page++){
  const list=await reader.json("/issues/30/comments?per_page=100&page="+page);
  requireEvidence(Array.isArray(list)&&list.length<=100,"BAD_COMMENTS");
  for(const c of list){requireEvidence(safe(c.id)&&!seen.has(c.id),"COMMENT_PAGINATION_CONFLICT");seen.add(c.id);comments.push(c);}
  if(list.length<100)break;
 }
 const issueAfter=await reader.json("/issues/30");
 requireEvidence(issueAfter?.number===30&&issueAfter.comments===issue.comments&&comments.length===issue.comments,"INCOMPLETE_COMMENTS");
 const latest=await readSnapshot(branch);
 requireEvidence(latest.blob===current.blob&&JSON.stringify(latest.snapshot)===JSON.stringify(current.snapshot),"STALE_EVIDENCE");
 // Evidence is not acceptance: planAcceptance must still validate all data. Mutable ACK race
 // remains blocked for live legacy writes; do not treat pagination as an immutable receipt.
 return {identity:structuredClone(identity),current:current.snapshot,blob:current.blob,input:input.snapshot,run,jobs:js.jobs,executeResult,comments,commentsComplete:true};
}

export {parseExecutionLog,collectEvidence};
