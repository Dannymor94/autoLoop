import {chatRoute,commandText,snapshot,json,COMMAND_URL} from "./core.mjs";
const $=id=>document.getElementById(id);
const ROUTE="autoloop.smoke.route.v1", RECEIPT="autoloop.smoke.mobile001.v1";
let command=null;
const notice=s=>{$("notice").textContent=s};
function showRoute(){
  const raw=localStorage.getItem(ROUTE);
  $("open").hidden=true;$("open").removeAttribute("href");
  if(raw){const route=chatRoute(raw);$("route").value=route;$("open").href=route;$("open").hidden=false;}
}
function showReceipt(){const s=localStorage.getItem(RECEIPT);$("receipt").textContent=s?"Копирование зарезервировано: "+s+". Повтор отключён, требуется сверка.":"";$("copy").disabled=!command||!!s||!localStorage.getItem(ROUTE);}
function action(id,fn){$(id).addEventListener("click",async()=>{if($(id).disabled)return;$(id).disabled=true;try{await fn()}catch(e){notice(String(e.message||e))}finally{$(id).disabled=false;if(id==="copy"){try{showReceipt()}catch{$("copy").disabled=true}}}})}
function textStatus(id,value){const el=$(id);el.textContent=value;el.classList.toggle("ok",value==="PASS");el.classList.toggle("warn",value==="UNKNOWN");}
let refreshGeneration=0;
async function refresh(){
  const generation=++refreshGeneration;
  $("fresh").textContent="Получение данных…";
  $("issues").replaceChildren();textStatus("pr","UNKNOWN");textStatus("ci","UNKNOWN");$("ciLink").removeAttribute("href");
  const s=await snapshot();
  if(generation!==refreshGeneration)return;
  for(const i of s.issues){const row=document.createElement("div");row.className="item";const a=document.createElement("a");a.href="https://github.com/Dannymor94/autoLoop/issues/"+i.n;a.target="_blank";a.rel="noopener noreferrer";a.textContent="Issue #"+i.n;const label=document.createElement("span");label.className="tag";label.textContent=i.state==="open"?"OPEN":i.state==="closed"?"CLOSED":"UNKNOWN";row.append(a,label);$("issues").append(row)}
  textStatus("pr",s.pr.state);textStatus("ci",s.pr.ci.label);
  if(s.pr.ci.url)$("ciLink").href=s.pr.ci.url;
  $("fresh").textContent=(s.partial?"Неполные данные · ":"Проверено · ")+new Date(s.at).toLocaleTimeString()+" · нажмите обновить для актуализации";
}
action("refresh",refresh);
action("save",()=>{if(!$("confirm").checked)throw Error("Подтвердите чат");if(localStorage.getItem(RECEIPT))throw Error("Сначала сверка зарезервированной команды");const u=chatRoute($("route").value);localStorage.setItem(ROUTE,u);showRoute();showReceipt();$("confirm").checked=false;notice("Маршрут сохранён локально")});
action("forget",()=>{if(localStorage.getItem(RECEIPT))throw Error("Сначала сверка зарезервированной команды");localStorage.removeItem(ROUTE);$("route").value="";showRoute();showReceipt();notice("Маршрут удалён")});
action("fetch",async()=>{command=null;$("preview").value="";showReceipt();const c=await json(COMMAND_URL);$("preview").value=commandText(c);command=c;showReceipt();notice("Проверьте текст команды")});
action("copy",async()=>{if(!navigator.locks||!navigator.clipboard)throw Error("Нужен HTTPS и поддержка Web Locks/Clipboard");await navigator.locks.request("autoloop-mobile-smoke",async()=>{const r=chatRoute(localStorage.getItem(ROUTE));if($("open").getAttribute("href")!==r)throw Error("Маршрут изменился");if(localStorage.getItem(RECEIPT))throw Error("Повтор заблокирован");const text=commandText(command);localStorage.setItem(RECEIPT,"COPY_RESERVED");await navigator.clipboard.writeText(text);localStorage.setItem(RECEIPT,"COPIED_NOT_SENT");notice("Скопировано. Откройте зарегистрированный чат, вставьте и отправьте вручную.")})});
try{showRoute();showReceipt()}catch(e){notice("Хранилище недоступно: "+e.message)}
refresh().catch(e=>notice(e.message));
