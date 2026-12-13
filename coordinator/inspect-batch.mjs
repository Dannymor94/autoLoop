// Explicit read-only diagnostics for the proposed synthetic epoch. No writes or execution.
import {inspectBatch} from './batch-orchestrator.mjs';
import {createBatchStore} from './batch-store.mjs';
import {createEvidenceReader} from './batch-github-reader.mjs';
try{
 const token=process.env.GITHUB_TOKEN,approvedCommit=process.env.AL514_APPROVED_COMMIT;
 if(!/^[a-f0-9]{40}$/.test(approvedCommit||''))throw Error('APPROVED_COMMIT_REQUIRED');
 const report=await inspectBatch({reader:createEvidenceReader({token}),store:createBatchStore({token}),approvedCommit});
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error('AL514_DIAGNOSTIC '+(/^[A-Z0-9_]+$/.test(e?.message||'')?e.message:'EVIDENCE_UNAVAILABLE'));process.exitCode=1;}
