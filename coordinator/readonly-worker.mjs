// Fixed deterministic Actions worker. No token, fetch, shell, or mutation.
import {readFile} from 'node:fs/promises';
import {validatePair} from './readonly-dispatch.mjs';
import {fixture,hash,EPOCH} from './cloud-batch.mjs';
const req=(ok,code)=>{if(!ok)throw Error(code)};
const repo='Dannymor94/autoLoop',ref='refs/heads/smoke/al-514-batch-2',owner=129791508;
export async function workerRecord({event,context,pair}){
 req(context?.repository===repo&&context.ref===ref&&context.eventName==='push'&&context.actor==='Dannymor94'&&context.actorId===owner&&context.attempt===1&&Number.isSafeInteger(context.runId)&&context.runId>0&&/^[a-f0-9]{40}$/.test(context.commit),'BAD_CONTEXT');
 await validatePair(pair);const t=pair.journal.records.at(-1);
 req(t?.state==='RESERVED'&&!pair.ledger.stopped&&!pair.ledger.projects.find(p=>p.id===t.project).paused,'BAD_RESERVATION');
 req(event?.repository?.full_name===repo&&event.sender?.id===owner&&event.ref===ref&&event.after===context.commit&&event.before===t.base_commit&&event.forced===false&&event.deleted===false&&event.head_commit?.message==='AL514 READONLY DISPATCH '+t.id,'BAD_EVENT');
 const result=fixture(t.project,t.round),sha256=await hash(result);
 return {epoch:EPOCH,ticket_id:t.id,base_commit:t.base_commit,project:t.project,round:t.round,input_commit:context.commit,run_id:context.runId,run_attempt:1,result,sha256};
}
if(process.argv[1]&&new URL(import.meta.url).pathname===process.argv[1]){
 try{
  const e=process.env;req(e.GITHUB_ACTIONS==='true','NOT_ACTIONS');
  const context={repository:e.GITHUB_REPOSITORY,ref:e.GITHUB_REF,eventName:e.GITHUB_EVENT_NAME,actor:e.GITHUB_ACTOR,actorId:Number(e.GITHUB_ACTOR_ID),attempt:Number(e.GITHUB_RUN_ATTEMPT),runId:Number(e.GITHUB_RUN_ID),commit:e.GITHUB_SHA};
  const event=JSON.parse(await readFile(e.GITHUB_EVENT_PATH,'utf8'));
  const pair={ledger:JSON.parse(await readFile('cloud-batch.json','utf8')),journal:JSON.parse(await readFile('dispatch-journal.json','utf8'))};
  console.log('AL514_DISPATCH_RESULT '+JSON.stringify(await workerRecord({event,context,pair})));
 }catch(e){console.error('AL514_WORKER_STOP '+(/^[A-Z0-9_]+$/.test(e?.message||'')?e.message:'INVALID_INPUT'));process.exitCode=1;}
}
