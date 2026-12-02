import {chatRoute,register} from "./core.mjs";
import {fetchQueue,ready,commandText} from "./queue.mjs";
const $=id=>document.getElementById(id);
let busy=false, queue=null, renderVersion=0;
const status=(s,error=false)=>{$("status").textContent=s;$("status").dataset.error=String(error)};
async function activeUrl(){
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!tab?.url)throw Error("Откройте рабочий чат");
 return tab.url;
}
async function state(){
 const s=await chrome.storage.local.get(["routes","receipts"]);
 return {routes:s.routes||{},receipts:s.receipts||{}};
}
async function locked(fn){
 if(!navigator.locks)throw Error("Нет безопасной блокировки");
 return navigator.locks.request("autoloop-smoke",fn);
}
function disable(){for(const id of ["bind","open","fetch","copy"])$(id).disabled=true}
function authorize(c,routes,url,receipts,alias){
 if(!c||alias!==c.project_id)throw Error("Нет команды для выбранного проекта");
 const route=Object.hasOwn(routes,alias)?routes[alias]:null;
 if(!route||route.generation!==c.session_generation||chatRoute(url).url!==route.url)
   throw Error("Неверный чат или поколение сессии");
 if(Object.hasOwn(receipts,c.command_id))throw Error("Команда уже зарезервирована; повтор запрещён");
 return commandText(c);
}
async function render(){
 const version=++renderVersion;disable();
 const {routes,receipts}=await state();
 let url=null;try{url=await activeUrl()}catch{}
 if(version!==renderVersion)return;
 const alias=$("alias").value,route=Object.hasOwn(routes,alias)?routes[alias]:null;
 let exact=false;try{exact=!!route&&chatRoute(url).url===route.url}catch{}
 $("routeState").textContent="Маршрут: "+(!route?"не привязан":exact?"совпадает с текущим чатом":"привязан, открыт другой чат");
 const c=queue?ready(queue):null;
 const next=queue?.commands.find(x=>x.state!=="ACKED");
 $("queueState").textContent=queue?"ACK "+queue.commands.filter(x=>x.state==="ACKED").length+"/5 · ревизия "+queue.revision:"Очередь: UNKNOWN";
 $("receiptState").textContent=!queue?"Команда: неизвестно":!next?"Все 5 ACK получены":next.command_id+": "+(!c?next.state:Object.hasOwn(receipts,c.command_id)?"локально зарезервирована — повтор запрещён":"READY");
 $("preview").value=c?commandText(c):"";
 $("bind").disabled=busy||!!route||!$("confirm").checked;
 $("open").disabled=busy||!route;
 $("fetch").disabled=busy;
 let allowed=false;try{authorize(c,routes,url,receipts,alias);allowed=true}catch{}
 $("copy").disabled=busy||!allowed;
}
async function safeRender(){try{await render()}catch(e){disable();status(String(e.message||e),true)}}
function action(id,fn){
 $(id).addEventListener("click",async()=>{
   if(busy||$(id).disabled)return;
   busy=true;++renderVersion;disable();
   try{await fn()}catch(e){status(String(e.message||e),true)}
   finally{busy=false;await safeRender()}
 });
}
async function refresh(){
 queue=null;const fresh=await fetchQueue();queue=fresh;
 const c=ready(queue);
 if(!c){status("Нет готовой команды. Ожидается сверка или очередь завершена.");return}
 const {routes,receipts}=await state();
 try{authorize(c,routes,await activeUrl(),receipts,$("alias").value);status("Новая команда. Проверьте текст перед отправкой.")}
 catch(e){status(String(e.message||e),true)}
}
action("bind",()=>locked(async()=>{
 const {routes}=await state();
 const next=register(routes,$("alias").value,await activeUrl(),$("confirm").checked);
 await chrome.storage.local.set({routes:next});$("confirm").checked=false;
 status("Маршрут сохранён локально.");
}));
action("open",async()=>{
 const {routes}=await state();const r=routes[$("alias").value];
 if(!r)throw Error("Сначала привяжите чат");
 const url=chatRoute(r.url).url;
 try{if(chatRoute(await activeUrl()).url===url){status("Нужный чат уже открыт.");return}}catch{}
 await chrome.tabs.create({url});
});
action("fetch",refresh);
action("copy",()=>locked(async()=>{
 const previous=queue?ready(queue):null;
 const revision=queue?.revision;
 queue=null;queue=await fetchQueue();
 const c=ready(queue);
 if(!previous||!c||c.command_id!==previous.command_id||queue.revision!==revision)
   throw Error("Очередь изменилась. Проверьте новую команду.");
 const {routes,receipts}=await state();
 const text=authorize(c,routes,await activeUrl(),receipts,$("alias").value);
 receipts[c.command_id]={state:"COPY_RESERVED",at:new Date().toISOString()};
 await chrome.storage.local.set({receipts});
 if(chatRoute(await activeUrl()).url!==routes[c.project_id].url)
   throw Error("Вкладка изменилась: копирование отменено; требуется сверка");
 await navigator.clipboard.writeText(text);
 receipts[c.command_id].state="COPIED_NOT_SENT";
 await chrome.storage.local.set({receipts});
 status("Скопировано. Вставьте в чат и отправьте вручную. Это не ACK.");
}));
for(const id of ["alias","confirm"])$(id).addEventListener("change",()=>{if(!busy)void safeRender()});
chrome.storage.onChanged.addListener((_c,area)=>{if(area==="local"&&!busy)void safeRender()});
busy=true;disable();
refresh().catch(e=>status(String(e.message||e),true)).finally(async()=>{busy=false;await safeRender()});
