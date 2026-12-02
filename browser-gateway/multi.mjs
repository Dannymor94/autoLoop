// Fixed synthetic pilot registry; no arbitrary repository, URL or prompt input.
import {chatRoute} from "./core.mjs";
export const PROJECTS=Object.freeze(["autoLoop","demo-A","demo-B"]);
export const EPOCH="al504-smoke-1";
export const KEY="queueObservationAL504";
export const SOURCE="https://api.github.com/repos/Dannymor94/autoLoop/contents/queue.json?ref=smoke/al-504-queue";
const FIELDS="claim_id,command_id,depends_on,evidence_comment_id,project_id,session_generation,state";
function require(ok,msg="Некорректная очередь"){if(!ok)throw Error(msg)}
export function validateMulti(q){
 require(q&&Object.keys(q).sort().join()==="commands,epoch,revision,schema"&&q.schema===2&&q.epoch===EPOCH&&Number.isSafeInteger(q.revision)&&q.revision>=0&&q.revision<=100&&Array.isArray(q.commands)&&q.commands.length===6);
 const claims=new Set(),acks=new Set();
 for(let p=0;p<3;p++){
  let previousAck=true;
  for(let n=1;n<=2;n++){
   const c=q.commands[p*2+n-1],id="SMOKE-MP-"+(p+1)+"-"+n;
   require(c&&Object.keys(c).sort().join()===FIELDS&&c.command_id===id&&c.project_id===PROJECTS[p]&&c.session_generation===1&&c.depends_on===(n===1?null:"SMOKE-MP-"+(p+1)+"-1"));
   require((previousAck?["READY","CLAIMED","UNKNOWN","ACKED"]:["WAITING"]).includes(c.state));
   if(["CLAIMED","UNKNOWN","ACKED"].includes(c.state)){
    require(typeof c.claim_id==="string"&&/^[a-z0-9-]{16,64}$/.test(c.claim_id)&&!claims.has(c.claim_id));claims.add(c.claim_id);
   }else require(c.claim_id===null);
   if(c.state==="ACKED"){require(Number.isSafeInteger(c.evidence_comment_id)&&c.evidence_comment_id>0&&!acks.has(c.evidence_comment_id));acks.add(c.evidence_comment_id)}else require(c.evidence_comment_id===null);
   previousAck=c.state==="ACKED";
  }
 }
 return q;
}
export function stream(q,project){require(PROJECTS.includes(project));validateMulti(q);return {...q,commands:q.commands.filter(c=>c.project_id===project)}}
export function readyFor(q,project){return stream(q,project).commands.find(c=>c.state==="READY")||null}
export function validateObservation(old,q){
 validateMulti(q);
 if(old?.snapshot){
  const before=validateMulti(old.snapshot);
  require(q.revision>=before.revision,"Откат ревизии");
  const normalize=x=>JSON.stringify(x.commands.map(c=>[c.command_id,c.state,c.claim_id,c.evidence_comment_id]));
  require(q.revision!==before.revision||normalize(q)===normalize(before),"Конфликт ревизии");
  before.commands.forEach((a,i)=>{
   const b=q.commands[i];
   if(a.state==="ACKED")require(b.state==="ACKED"&&a.claim_id===b.claim_id&&a.evidence_comment_id===b.evidence_comment_id,"Изменение ACK");
   if(["CLAIMED","UNKNOWN"].includes(a.state))require(a.claim_id===b.claim_id&&["CLAIMED","UNKNOWN","ACKED"].includes(b.state)&&!(a.state==="UNKNOWN"&&b.state==="CLAIMED"),"Отмена claim");
  });
 }
 return q;
}
export function commandText(c){
 require(c&&PROJECTS.includes(c.project_id)&&c.command_id.match(/^SMOKE-MP-[1-3]-[12]$/)&&c.command_id.startsWith("SMOKE-MP-"+(PROJECTS.indexOf(c.project_id)+1)+"-")&&c.state==="READY"&&c.session_generation===1);
 return "AUTOLOOP "+c.command_id+": тест AL-504, проект "+c.project_id+". Прочитай очередь queue.json ветки smoke/al-504-queue репозитория Dannymor94/autoLoop и Issue #15. Проверь проект и идентификатор команды. Выполни центральный claim с CAS до любых действий; не исполняй повторно. Только тестовый ACK в Issue #15, сверка ACK и продвижение только этой очереди проекта. Не выполняй merge.";
}
export function routeMatches(route,url,generation=1){try{return !!route&&route.generation===generation&&chatRoute(url).url===route.url}catch{return false}}
export function bindRoute(routes,project,url,confirmed){
 require(PROJECTS.includes(project)&&confirmed,"Подтвердите выбранный проект");
 const canonical=chatRoute(url);
 require(!Object.hasOwn(routes,project),"Маршрут уже привязан; смена сессии отдельно");
 require(!Object.values(routes).some(r=>r?.url===canonical.url),"Этот чат уже привязан к другому проекту");
 return {...routes,[project]:{...canonical,generation:1}};
}
export function authorize(q,project,routes,url,expected){
 const c=readyFor(q,project);
 require(c&&c.command_id===expected&&routeMatches(routes[project],url,c.session_generation),"Команда или маршрут изменились");
 return c;
}
export function badgeFor(o,receipts={}){
 if(!o?.snapshot||o.error)return {text:"?",title:"autoLoop: очередь неизвестна"};
 const count=validateMulti(o.snapshot).commands.filter(c=>c.state==="READY"&&!Object.hasOwn(receipts,c.command_id)).length;
 return {text:count?String(count):"",title:count?"autoLoop: готово команд "+count:"autoLoop: нет новых команд"};
}
export async function fetchMulti(fetcher=fetch){
 const r=await fetcher(SOURCE,{cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(12000),headers:{Accept:"application/vnd.github+json"}});
 if(!r.ok){
  const e=Error("GitHub: HTTP "+r.status);
  if(r.status===403||r.status===429){
   const retry=r.headers?.get("retry-after"),reset=r.headers?.get("x-ratelimit-reset");
   const times=[retry?( /^\d+$/.test(retry)?Date.now()+Number(retry)*1000:Date.parse(retry)):NaN,r.headers?.get("x-ratelimit-remaining")==="0"&&reset?Number(reset)*1000:NaN].filter(Number.isFinite);
   if(times.length)e.retryAt=Math.max(...times);
  }throw e;
 }
 const x=await r.json();require(x.encoding==="base64"&&typeof x.content==="string"&&x.content.length<=24000&&/^[a-f0-9]{40}$/.test(x.sha||""));
 return validateMulti(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Uint8Array.from(atob(x.content.replace(/\s/g,"")),c=>c.charCodeAt(0)))));
}
