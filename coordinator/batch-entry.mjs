// Activated only by a reviewed, owner-origin push workflow on the isolated batch branch.
import {readFile} from 'node:fs/promises';
import {runOperation} from './batch-orchestrator.mjs';
import {createBatchStore} from './batch-store.mjs';
import {createEvidenceReader} from './batch-github-reader.mjs';
const e=process.env;
async function main(){
 if(e.AL514_ENABLE!=='EXPLICIT_SYNTHETIC_ONLY'||e.GITHUB_ACTIONS!=='true')throw Error('NOT_ACTIVATED');
 const context={repository:e.GITHUB_REPOSITORY,ref:e.GITHUB_REF,eventName:e.GITHUB_EVENT_NAME,actor:e.GITHUB_ACTOR,actorId:Number(e.GITHUB_ACTOR_ID),triggeringActor:e.GITHUB_TRIGGERING_ACTOR,attempt:Number(e.GITHUB_RUN_ATTEMPT),runId:Number(e.GITHUB_RUN_ID),commit:e.GITHUB_SHA,workflowRef:e.GITHUB_WORKFLOW_REF};
 const event=JSON.parse(await readFile(e.GITHUB_EVENT_PATH,'utf8'));
 const reader=createEvidenceReader({token:e.GITHUB_TOKEN}),store=createBatchStore({token:e.GITHUB_TOKEN,allowWrites:true});
 const outcome=await runOperation({event,context,approvedCommit:e.AL514_APPROVED_COMMIT,acceptEnvironmentId:Number(e.AL514_ACCEPT_ENVIRONMENT_ID),reader,store});
 if(outcome.status==='RESULT')console.log('AL514_RESULT '+JSON.stringify(outcome.record));
 else if(['APPLIED','RECONCILED','RECONCILED_ADVANCED'].includes(outcome.status))console.log('AL514_OPERATION '+JSON.stringify(outcome));
 else throw Error('RECONCILE_REQUIRED');
}
main().catch(e=>{console.error('AL514_STOP '+(/^[A-Z0-9_]+$/.test(e?.message||'')?e.message:'UNEXPECTED_ERROR'));process.exitCode=1;});
