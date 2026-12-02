// Public, synthetic, read-only transport. No credentials, no arbitrary prompts.
export const SOURCE="https://api.github.com/repos/Dannymor94/autoLoop/contents/queue.json?ref=smoke/al-503-queue";
export const IDS=Array.from({length:5},(_,i)=>"SMOKE-DYN-"+String(i+1).padStart(3,"0"));
const FIELDS=["claim_id","command_id","depends_on","evidence_comment_id","project_id","session_generation","state"];
const fail=()=>{throw Error("Некорректная очередь GitHub")};
export function validateQueue(q){
  if(!q||Object.keys(q).sort().join()!=="commands,revision,schema"||q.schema!==1||
     !Number.isSafeInteger(q.revision)||q.revision<0||q.revision>100||
     !Array.isArray(q.commands)||q.commands.length!==5)fail();
  let prior=true;const claims=new Set(),evidence=new Set();
  for(let i=0;i<5;i++){
    const c=q.commands[i];
    if(!c||Object.keys(c).sort().join()!==FIELDS.join()||c.command_id!==IDS[i]||c.project_id!=="autoLoop"||
       c.session_generation!==1||c.depends_on!==(i?IDS[i-1]:null)||
       !(prior?["READY","CLAIMED","ACKED","UNKNOWN"]:["WAITING"]).includes(c.state))fail();
    if(["CLAIMED","ACKED","UNKNOWN"].includes(c.state)){
      if(typeof c.claim_id!=="string"||! /^[a-z0-9-]{16,64}$/.test(c.claim_id)||claims.has(c.claim_id))fail();
      claims.add(c.claim_id);
    }else if(c.claim_id!==null)fail();
    if(c.state==="ACKED"){
      if(!Number.isSafeInteger(c.evidence_comment_id)||c.evidence_comment_id<=0||evidence.has(c.evidence_comment_id))fail();
      evidence.add(c.evidence_comment_id);
    }else if(c.evidence_comment_id!==null)fail();
    prior=c.state==="ACKED";
  }
  return q;
}
export async function fetchQueue(fetcher=fetch){
  const r=await fetcher(SOURCE,{cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(12000),headers:{Accept:"application/vnd.github+json"}});
  if(!r.ok){
    const e=Error("GitHub: HTTP "+r.status);
    if(r.status===429||r.status===403){
      const retry=r.headers?.get("retry-after"),reset=r.headers?.get("x-ratelimit-reset");
      const retryAt=retry?( /^\d+$/.test(retry)?Date.now()+Number(retry)*1000:Date.parse(retry)):NaN;
      const resetAt=r.headers?.get("x-ratelimit-remaining")==="0"&&reset?Number(reset)*1000:NaN;
      const times=[retryAt,resetAt].filter(Number.isFinite);
      if(times.length)e.retryAt=Math.max(...times);
    }
    throw e;
  }
  const x=await r.json();
  if(x.encoding!=="base64"||typeof x.content!=="string"||x.content.length>24000||! /^[a-f0-9]{40}$/.test(x.sha||""))fail();
  return validateQueue(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Uint8Array.from(atob(x.content.replace(/\s/g,"")),c=>c.charCodeAt(0)))));
}
export function ready(q){return validateQueue(q).commands.find(c=>c.state==="READY")||null}
export function commandText(c){
  if(!c||!IDS.includes(c.command_id)||c.state!=="READY"||c.project_id!=="autoLoop"||c.session_generation!==1)fail();
  return "AUTOLOOP "+c.command_id+": команда очереди AL-503. Прочитай очередь queue.json ветки smoke/al-503-queue репозитория Dannymor94/autoLoop и Issue #11. Выполни центральный claim с CAS до любых действий; проверь ACK и не исполняй повторно. Только тестовое подтверждение в Issue #11, затем сверка ACK и продвижение очереди. Не выполняй merge.";
}
