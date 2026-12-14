function requireTrue(ok,code){if(!ok)throw new Error(code);}

function exactKeys(v,keys){return v!==null&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).sort().join(",")===keys;}

function positive(n){return Number.isSafeInteger(n)&&n>0;}

function deliveryIdentity(q){
  // Caller must already have passed the existing async core.validate(q, old).
  requireTrue(q?.schema===1&&q.epoch==="al514-loop-1"&&Array.isArray(q.rounds)&&q.rounds.length===3&&positive(q.revision),"BAD_SNAPSHOT");
  const results=q.rounds.filter(r=>r.state==="RESULT");
  requireTrue(results.length===1,"NO_UNIQUE_RESULT");
  const r=results[0],n=r.round,c=r.claim,d=r.result;
  requireTrue(positive(n)&&n<=3&&q.rounds[n-1]===r&&q.revision===4*(n-1)+3&&q.rounds.every((x,i)=>x.round===i+1&&x.state===(i<n-1?"ACKED":i===n-1?"RESULT":"WAITING")),"BAD_ROUND");
  requireTrue(exactKeys(c,"input_commit,run_attempt,run_id")&&/^[a-f0-9]{40}$/.test(c.input_commit)&&positive(c.run_id)&&positive(c.run_attempt)&&/^[a-f0-9]{64}$/.test(d?.sha256),"BAD_IDENTITY");
  return {repository:"Dannymor94/autoLoop",branch:"smoke/al-514-chat-loop",path:"loop-state.json",epoch:q.epoch,revision:q.revision,round:n,input_commit:c.input_commit,run_id:c.run_id,run_attempt:c.run_attempt,result_sha256:d.sha256};
}

function matchesIdentity(a,b){
  const k="branch,epoch,input_commit,path,repository,result_sha256,revision,round,run_attempt,run_id";
  return exactKeys(a,k)&&exactKeys(b,k)&&Object.keys(a).every(x=>a[x]===b[x]);
}

function callbackText(i){
  // Only from a fresh validated snapshot. No private routes or untrusted payload text.
  return `AUTOLOOP AL-514 CALLBACK epoch=${i.epoch} revision=${i.revision} round=${i.round} input=${i.input_commit} run=${i.run_id} attempt=${i.run_attempt} digest=${i.result_sha256}. Verify ${i.repository} ${i.branch}:${i.path}, Issue #30 and exact Actions evidence independently. Reconcile only; do not execute twice, write an unproven ACK, advance without valid central CAS, or merge.`;
}

function prepareHandoff({preview,snapshot,checkedAt,now,stopped,enabled,routeMatches,documentMatches,receiptExists,error}){
  // routeMatches/documentMatches are supplied by local trusted checks, not by the public queue.
  requireTrue(stopped===false&&enabled===true,"STOPPED");
  requireTrue(!error&&Number.isSafeInteger(now)&&Number.isSafeInteger(checkedAt)&&checkedAt<=now&&now-checkedAt<=15000,"STALE_OBSERVATION");
  requireTrue(routeMatches===true&&documentMatches===true,"ROUTE_CHANGED");
  requireTrue(receiptExists===false,"RECONCILE_REQUIRED");
  const identity=deliveryIdentity(snapshot);
  requireTrue(matchesIdentity(preview,identity),"IDENTITY_CHANGED");
  return {identity,text:callbackText(identity),state:"PREPARED_NOT_SENT"};
}

export { deliveryIdentity, matchesIdentity, prepareHandoff };
