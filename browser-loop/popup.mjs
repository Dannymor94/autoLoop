import {route,ready,message,validate} from "./core.mjs";
const $=id=>document.getElementById(id);let busy=false,observation=null;
const status=s=>$("status").textContent=s;
async function tab(){const [t]=await chrome.tabs.query({active:true,currentWindow:true});if(!t||!Number.isInteger(t.id))throw Error("Нет активной вкладки");return {id:t.id,url:route(t.url)}}
async function draw(){const s=await chrome.storage.local.get(["route","receipts"]);let match=false;try{match=!!s.route&&(await tab()).url===s.route}catch{}const q=observation?.snapshot,r=ready(q);
 $("route").textContent=s.route?(match?"Чат совпадает":"Открыт другой чат"):"Чат не привязан";
 $("progress").textContent=q?"Раунды: "+q.rounds.filter(x=>x.state==="ACKED").length+"/3 · rev "+q.revision:"Нет данных";
 $("bind").disabled=busy||!!s.route;$("refresh").disabled=busy;$("copy").disabled=busy||!match||!!observation?.error||!r||!!s.receipts?.[r.round];
}
async function refresh(){observation=await chrome.runtime.sendMessage({type:"AL514_REFRESH",force:true});const r=ready(observation?.snapshot);status(observation?.error|| (r?"Результат раунда "+r.round+" готов":observation?.snapshot?.revision===12?"Три раунда завершены":"Ожидаем GitHub Actions"));await draw()}
async function action(fn){if(busy)return;busy=true;await draw();try{await fn()}catch(e){status(String(e.message||e))}finally{busy=false;await draw()}}
$("refresh").addEventListener("click",()=>action(refresh));
$("bind").addEventListener("click",()=>action(async()=>{const t=await tab();if(!confirm("Привязать этот тестовый чат autoLoop?"))return;await navigator.locks.request("al514",async()=>{if((await chrome.storage.local.get("route")).route)throw Error("Уже привязан");const a=await tab();if(a.id!==t.id||a.url!==t.url)throw Error("Чат изменился");await chrome.storage.local.set({route:t.url})});await refresh()}));
$("copy").addEventListener("click",()=>action(()=>navigator.locks.request("al514",async()=>{const t=await tab();const old=observation?.snapshot;await refresh();if(observation?.error||!observation?.snapshot||Date.now()-observation.checkedAt>15000)throw Error("Свежая проверка не подтверждена");const q=await validate(observation.snapshot,old);const r=ready(q);const s=await chrome.storage.local.get(["route","receipts"]);const a=await tab();if(!r||s.route!==t.url||a.id!==t.id||a.url!==t.url||s.receipts?.[r.round])throw Error("Маршрут или команда изменились; повтор запрещён");await chrome.storage.local.set({receipts:{...(s.receipts||{}),[r.round]:{state:"RESERVED",run:r.claim.run_id}}});const b=await tab();if(b.id!==t.id||b.url!==t.url)throw Error("Чат изменился после резервирования; нужна сверка");await navigator.clipboard.writeText(message(r));status("Скопировано. Вставьте в этот чат и отправьте вручную.")})));
void action(refresh);
