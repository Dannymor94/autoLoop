// Read-only public smoke. Never send local chat routes to GitHub.
export const API = "https://api.github.com/repos/Dannymor94/autoLoop";
export const COMMAND_URL = "https://raw.githubusercontent.com/Dannymor94/autoLoop/smoke/al-505-mobile-dashboard/mobile-dashboard/command.json";
export const COMMAND = Object.freeze({project_id:"autoLoop",task_id:"AL-505A",command_id:"SMOKE-MOBILE-001",session_generation:1,kind:"ack_smoke",issue_number:9});
export function chatRoute(value) {
  const u = new URL(value);
  if(u.origin !== "https://chatgpt.com" || u.username || u.password ||
     !/^(?:\/g\/g-p-[A-Za-z0-9_-]+)?\/c\/[A-Za-z0-9_-]{8,128}\/?$/.test(u.pathname))
    throw Error("Нужна точная ссылка на существующий чат ChatGPT");
  return u.origin+u.pathname.replace(/\/$/,"");
}
export function commandText(c) {
  if(!c || typeof c !== "object" || Object.keys(c).length!==Object.keys(COMMAND).length ||
     !Object.keys(COMMAND).every(k=>Object.hasOwn(c,k)&&c[k]===COMMAND[k]))
    throw Error("Неизвестная команда");
  return "AUTOLOOP SMOKE-MOBILE-001: получено через мобильную панель. Проверь Issue #9 репозитория Dannymor94/autoLoop и запиши ACK SMOKE-MOBILE-001 в Issue #9. Не выполняй merge.";
}
export async function json(url, fetcher=fetch) {
  const r=await fetcher(url,{credentials:"omit",redirect:"error",cache:"no-store",signal:AbortSignal.timeout(12000),headers:{Accept:"application/json"}});
  if(!r.ok) throw Error("HTTP "+r.status);
  return r.json();
}
export function ciState(head, runs) {
  if(!/^[a-f0-9]{40}$/.test(head)||!Array.isArray(runs)) return {label:"UNKNOWN",url:null};
  const r=runs.find(x=>x.head_sha===head && x.event==="pull_request" && x.name==="Contract integrity");
  if(!r || !Number.isSafeInteger(r.id)||r.id<=0) return {label:"UNKNOWN",url:null};
  const label=r.status==="completed"?(r.conclusion==="success"?"PASS":String(r.conclusion||"UNKNOWN").toUpperCase()):String(r.status||"UNKNOWN").toUpperCase();
  return {label,url:"https://github.com/Dannymor94/autoLoop/actions/runs/"+r.id};
}
export async function snapshot(fetcher=fetch) {
  const out=await Promise.allSettled([5,7,9].map(n=>json(API+"/issues/"+n,fetcher)));
  const issues=out.map((r,i)=>({n:[5,7,9][i],state:r.status==="fulfilled"&&["open","closed"].includes(r.value?.state)?r.value.state:"UNKNOWN"}));
  let pr={state:"UNKNOWN",head:null,ci:{label:"UNKNOWN",url:null}};
  try{
    const p=await json(API+"/pulls/8",fetcher);
    if(p.number!==8 || !/^[a-f0-9]{40}$/.test(p.head?.sha)) throw Error("PR identity mismatch");
    pr={state:p.merged?"MERGED":p.state==="open"?(p.draft?"DRAFT":"OPEN"):p.state==="closed"?"CLOSED":"UNKNOWN",head:p.head.sha,ci:{label:"UNKNOWN",url:null}};
    const r=await json(API+"/actions/runs?event=pull_request&head_sha="+p.head.sha+"&per_page=20",fetcher);
    pr.ci=ciState(pr.head,r.workflow_runs);
  }catch{}
  return {issues,pr,partial:issues.some(i=>i.state==="UNKNOWN")||pr.ci.label==="UNKNOWN",at:new Date().toISOString()};
}
