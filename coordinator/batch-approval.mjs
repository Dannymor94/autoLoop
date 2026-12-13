// Protected review is independent of the owner-origin push and callback.
import {hash} from './cloud-batch.mjs';
const req=(ok,code)=>{if(!ok)throw Error(code)};
const OWNER=129791508,ENV='al514-accept';
const pos=n=>Number.isSafeInteger(n)&&n>0;
const hex=s=>typeof s==='string'&&/^[a-f0-9]{40}$/.test(s);
export async function verifyAcceptanceApproval({reader,runId,commit,identity,environmentId}){
 req(pos(runId)&&hex(commit)&&pos(environmentId),'APPROVAL_CONFIGURATION_REQUIRED');
 req(typeof reader?.approvals==='function','APPROVAL_READER_REQUIRED');
 const reviews=await reader.approvals(runId);
 req(Array.isArray(reviews)&&reviews.length<=100,'APPROVAL_HISTORY_INVALID');
 const matching=reviews.filter(r=>Array.isArray(r?.environments)&&r.environments.some(e=>e.id===environmentId||e.name===ENV));
 req(matching.length===1,'APPROVAL_REQUIRED_OR_AMBIGUOUS');
 const r=matching[0],envs=r.environments;
 req(r.state==='approved'&&r.user?.id===OWNER&&r.user?.login==='Dannymor94'&&r.user?.type==='User','APPROVAL_UNVERIFIED');
 req(envs.length===1&&envs[0].id===environmentId&&envs[0].name===ENV&&envs[0].url==='https://api.github.com/repos/Dannymor94/autoLoop/environments/'+ENV,'APPROVAL_ENVIRONMENT_CHANGED');
 // First-attempt exact run and command already verified by orchestrator. No mutable
 // issue comment, preview or callback may substitute this provider review record.
 // Deployment credential isolation and external branch protection are still mandatory.
 return hash({run_id:runId,commit,identity,environment_id:environmentId,reviewer_id:OWNER,state:'approved'});
}
