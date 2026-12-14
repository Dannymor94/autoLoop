// Independent read-only evidence verifier for a single pre-reserved synthetic task.
// reader must fetch exact provider objects with byte-verified file/blob content.
// No execution, acknowledgement, branch mutation or retry.
import {validatePair} from './readonly-dispatch.mjs';
import {fixture,hash,EPOCH} from './cloud-batch.mjs';
const REPO='Dannymor94/autoLoop',BRANCH='smoke/al-514-batch-2',PATH='.github/workflows/al514-readonly-worker.yml',OWNER=129791508;
export const WORKER_PINS=Object.freeze([PATH,'coordinator/readonly-worker.mjs','coordinator/readonly-dispatch.mjs','coordinator/cloud-batch.mjs']);
const req=(ok,code)=>{if(!ok)throw Error(code)};
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
const positive=n=>Number.isSafeInteger(n)&&n>0;
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export async function verifyDispatch({reader,approvedCommit,claimCommit,current,runId}){
 req(hex(approvedCommit,40)&&hex(claimCommit,40)&&positive(runId),'BAD_SCOPE');
 await validatePair(current);const ticket=current.journal.records.at(-1);
 req(ticket?.state==='RESERVED','NO_RESERVATION');
 const c=await reader.commit(claimCommit);
 req(c?.sha===claimCommit&&Array.isArray(c.parents)&&c.parents.length===1&&c.parents[0].sha===ticket.base_commit&&c.message==='AL514 READONLY DISPATCH '+ticket.id,'BAD_CLAIM_COMMIT');
 for(const path of WORKER_PINS){
  const [a,b]=await Promise.all([reader.file(path,approvedCommit),reader.file(path,claimCommit)]);
  req(hex(a?.sha,40)&&a.sha===b?.sha,'UNTRUSTED_SOURCE');
 }
 async function pairAt(commit){
  const [q,j]=await Promise.all([reader.file('cloud-batch.json',commit),reader.file('dispatch-journal.json',commit)]);
  req(hex(q?.sha,40)&&hex(j?.sha,40)&&typeof q.content==='string'&&q.content.length<=36000&&typeof j.content==='string'&&j.content.length<=36000,'BAD_INPUT');
  return validatePair({ledger:JSON.parse(q.content),journal:JSON.parse(j.content)});
 }
 const input=await pairAt(claimCommit),before=await pairAt(ticket.base_commit);
 await validatePair(input,before);await validatePair(current,input);
 req(eq(input.journal.records.at(-1),ticket)&&eq(input.ledger,before.ledger)&&input.journal.revision===before.journal.revision+1&&input.journal.records.length===before.journal.records.length+1&&input.journal.records.at(-1).state==='RESERVED','BAD_CLAIM_INPUT');
 req(!before.ledger.stopped&&!before.ledger.projects.find(p=>p.id===ticket.project).paused,'STOPPED_AT_RESERVATION');
 const listed=await reader.runs(claimCommit);
 req(listed?.total_count===1&&Array.isArray(listed.workflow_runs)&&listed.workflow_runs.length===1&&listed.workflow_runs[0].id===runId,'AMBIGUOUS_RUN');
 const run=await reader.run(runId,1);
 req(run?.id===runId&&run.run_attempt===1&&run.head_sha===claimCommit&&run.head_branch===BRANCH&&run.path===PATH&&run.actor?.id===OWNER&&run.triggering_actor?.id===OWNER&&run.repository?.full_name===REPO&&run.head_repository?.full_name===REPO&&run.event==='push'&&run.status==='completed'&&run.conclusion==='success','BAD_RUN');
 const jobs=await reader.jobs(runId,1);
 req(jobs?.total_count===1&&Array.isArray(jobs.jobs)&&jobs.jobs.length===1,'BAD_JOBS');
 const job=jobs.jobs[0],steps=job.steps?.filter(s=>s.name==='Fixed read-only result');
 req(positive(job.id)&&job.name==='readonly-worker'&&job.run_id===runId&&job.run_attempt===1&&job.head_sha===claimCommit&&job.status==='completed'&&job.conclusion==='success'&&steps?.length===1&&steps[0].status==='completed'&&steps[0].conclusion==='success','BAD_JOB');
 const start=Date.parse(steps[0].started_at),end=Date.parse(steps[0].completed_at),log=await reader.log(job.id);
 req(typeof log==='string'&&log.length<=2000000&&Number.isFinite(start)&&Number.isFinite(end)&&start<=end,'BAD_LOG');
 const lines=log.split(/\r?\n/),hits=lines.filter(l=>l.includes(' AL514_DISPATCH_RESULT '));
 const starts=lines.map((l,i)=>l.endsWith(' ##[group]GITHUB_TOKEN Permissions')?i:-1).filter(i=>i>=0);
 req(starts.length===1,'BAD_LOG_SCOPE');
 const endGroup=lines.findIndex((l,i)=>i>starts[0]&&l.endsWith(' ##[endgroup]'));
 req(endGroup>starts[0],'BAD_LOG_SCOPE');
 const permissions=lines.slice(starts[0]+1,endGroup).map(l=>l.replace(/^\S+ /,''));
 req(hits.length===1&&permissions.filter(l=>l==='Contents: read').length===1&&permissions.every(l=>/^[A-Za-z]+: read$/.test(l))&&new Set(permissions).size===permissions.length,'BAD_LOG_SCOPE');
 const m=hits[0].match(/^(\S+) AL514_DISPATCH_RESULT (.+)$/);req(m&&Date.parse(m[1])>=start&&Date.parse(m[1])<end+1000,'RESULT_OUTSIDE_STEP');
 const result=fixture(ticket.project,ticket.round),sha256=await hash(result);
 const expected={epoch:EPOCH,ticket_id:ticket.id,base_commit:ticket.base_commit,project:ticket.project,round:ticket.round,input_commit:claimCommit,run_id:runId,run_attempt:1,result,sha256};
 const actual=JSON.parse(m[2]);req(eq(actual,expected),'BAD_RESULT');
 return {...expected,job_id:job.id};
}
