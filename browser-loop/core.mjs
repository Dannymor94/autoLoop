const SOURCE="https://api.github.com/repos/Dannymor94/autoLoop/contents/loop-state.json?ref=smoke/al-514-chat-loop";
const states=["WAITING","READY","CLAIMED","RESULT","ACKED"];
const keys=(o,k)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).sort().join()===k;
function require(ok,msg="Некорректная очередь"){if(!ok)throw Error(msg)}
const positive=x=>Number.isSafeInteger(x)&&x>0;
const sha=x=>typeof x==="string"&&/^[a-f0-9]{40}$/.test(x);
export function route(url){const u=new URL(url);require(u.origin==="https://chatgpt.com"&&!u.username&&!u.password&&/^(?:\/g\/g-p-[A-Za-z0-9_-]+)?\/c\/[A-Za-z0-9_-]{8,128}\/?$/.test(u.pathname),"Откройте рабочий чат ChatGPT");return u.origin+u.pathname.replace(/\/$/,"")}
async function hash(text){return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(text))),b=>b.toString(16).padStart(2,"0")).join("")}
export async function validate(q,old=null){
 require(keys(q,"epoch,revision,rounds,schema")&&q.schema===1&&q.epoch==="al514-loop-1"&&Array.isArray(q.rounds)&&q.rounds.length===3&&Number.isSafeInteger(q.revision));
 let total=0,previous=true;const runs=new Set(),acks=new Set();
 for(let i=0;i<3;i++){const r=q.rounds[i],n=i+1;
 require(keys(r,"ack,claim,result,round,state")&&r.round===n&&states.includes(r.state)&&(previous||r.state==="WAITING"));const level=states.indexOf(r.state);total+=level;
 if(level>=2){const c=r.claim;require(keys(c,"input_commit,run_attempt,run_id")&&sha(c.input_commit)&&positive(c.run_id)&&positive(c.run_attempt)&&!runs.has(c.run_id));runs.add(c.run_id)}else require(r.claim===null);
 if(level>=3){const v=r.result;const value=n*(n+1)/2;require(keys(v,"sha256,value")&&keys(v.value,"check,n,value")&&v.value.check==="triangular-sum"&&v.value.n===n&&v.value.value===value&&v.sha256===await hash(JSON.stringify({check:"triangular-sum",n,value})))}else require(r.result===null);
 if(level===4){require(positive(r.ack)&&!acks.has(r.ack));acks.add(r.ack)}else require(r.ack===null);
 if(old){const a=old.rounds[i],norm=c=>c?JSON.stringify([c.input_commit,c.run_id,c.run_attempt]):null;require(level>=states.indexOf(a.state)&&(!a.claim||norm(a.claim)===norm(r.claim))&&(!a.result||a.result.sha256===r.result?.sha256)&&(!a.ack||a.ack===r.ack),"Откат или изменение истории")}
 previous=r.state==="ACKED";
 }
 require(total===q.revision&&(!old||q.revision>=old.revision));
 return q;
}
export async function fetchQueue(old){const r=await fetch(SOURCE,{cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(12000),headers:{Accept:"application/vnd.github+json"}});if(!r.ok){const e=Error("GitHub HTTP "+r.status);if(r.status===403||r.status===429){const h=r.headers.get("retry-after"),t=h?(/^\d+$/.test(h)?Date.now()+Number(h)*1000:Date.parse(h)):NaN,s=r.headers.get("x-ratelimit-remaining")==="0"?Number(r.headers.get("x-ratelimit-reset"))*1000:NaN; e.retryAt=Math.max(0,...[t,s].filter(Number.isFinite))}throw e}const x=await r.json();require(x.encoding==="base64"&&typeof x.content==="string"&&x.content.length<16000&&sha(x.sha));return validate(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Uint8Array.from(atob(x.content.replace(/\s/g,"")),c=>c.charCodeAt(0)))),old)}
export const ready=q=>q?.rounds.find(r=>r.state==="RESULT")||null;
export function message(r){require(r?.state==="RESULT"&&positive(r.round)&&r.round<=3&&positive(r.claim?.run_id)&&/^[a-f0-9]{64}$/.test(r.result?.sha256||""));return "AUTOLOOP AL-514 ROUND "+r.round+": результат GitHub Actions "+r.claim.run_id+"; digest "+r.result.sha256+". Проверь loop-state.json ветки smoke/al-514-chat-loop репозитория Dannymor94/autoLoop, Issue #30, точный run и результат. Подтверди только этот раунд через CAS и после сверки ACK запусти следующий READY, если он предусмотрен. Не исполняй повторно, не выполняй merge."}
