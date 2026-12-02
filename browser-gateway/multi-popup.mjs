import {chatRoute} from "./core.mjs";
import {PROJECTS,KEY,stream,readyFor,commandText,routeMatches,bindRoute,authorize} from "./multi.mjs";
import {view,recoverReceipt} from "./view.mjs";
const $=id=>document.getElementById(id);
let busy=false,observation=null,version=0,actionError="",selected="autoLoop";
const LOCAL="gatewayRegistryV030";
function disable(){for(const id of ["alias","bind","open","fetch","copy","recover","confirm","recoverConfirm"])$(id).disabled=true}
async function activeUrl(){
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!tab?.url)throw Error("Откройте рабочий чат");
 return tab.url;
}
function locked(fn){
 if(!navigator.locks)throw Error("Нет безопасной блокировки");
 return navigator.locks.request("autoloop-smoke",fn);
}
function validateRegistry(r){
 if(!r||r.version!==1||typeof r.installation!=="string"||!PROJECTS.includes(r.selected)||!r.routes||typeof r.routes!=="object"||Array.isArray(r.routes))throw Error("Реестр повреждён; требуется сверка");
 const urls=new Set();
 for(const [p,route] of Object.entries(r.routes)){
  if(!PROJECTS.includes(p)||!routeMatches(route,route?.url)||urls.has(route.url))throw Error("Маршрут повреждён; требуется сверка");
  urls.add(route.url);
 }
 return r;
}
async function registry(){
 const s=await chrome.storage.local.get([LOCAL,"routes"]);
 if(Object.hasOwn(s,LOCAL))return validateRegistry(s[LOCAL]);
 // Migrate only known, valid routes; never silently replace an existing registry.
 const routes={};
 for(const p of PROJECTS)if(Object.hasOwn(s.routes||{},p))routes[p]=s.routes[p];
 const r=validateRegistry({version:1,installation:crypto.randomUUID(),selected:"autoLoop",routes});
 await saveRegistry(r);
 return r;
}
async function saveRegistry(r){
 validateRegistry(r);
 await chrome.storage.local.set({[LOCAL]:r});
 const saved=(await chrome.storage.local.get(LOCAL))[LOCAL];
 if(JSON.stringify(saved)!==JSON.stringify(r))throw Error("Не удалось подтвердить сохранение маршрута");
}
async function state(){
 const s=await chrome.storage.local.get([LOCAL,"receipts","recoveryHistory"]);
 return {registry:validateRegistry(s[LOCAL]),receipts:s.receipts||{},recoveryHistory:s.recoveryHistory||[]};
}
function currentQueue(){
 if(!observation?.snapshot||observation.error)throw Error("Нет подтверждённого состояния GitHub");
 return observation.snapshot;
}
async function refresh(force=false){
 observation=null;
 const r=await chrome.runtime.sendMessage({type:"QUEUE_REFRESH",force});
 if(!r?.observation||r.error)throw Error(r?.error||"Нет ответа от фонового процесса");
 observation=r.observation;
}
async function render(){
 const token=++version;disable();
 const s=await state();
 let url=null;try{url=await activeUrl()}catch{}
 if(token!==version)return;
 selected=s.registry.selected;
 $("alias").value=selected;
 const route=s.registry.routes[selected],exact=routeMatches(route,url);
 const q=observation?.snapshot?stream(observation.snapshot,selected):null;
 const c=q?.commands.find(x=>x.state!=="ACKED"),receipt=c?s.receipts[c.command_id]:null;
 const v=view(observation?{...observation,snapshot:q}:null,exact,!!route,receipt);
 const done=q?.commands.filter(x=>x.state==="ACKED").length;
 $("routeState").textContent=!route?"Не подключён":exact?"Чат подключён":"Другой чат";
 $("routeState").dataset.match=String(exact);
 $("queueState").textContent=q?done+"/2"+(observation.error?" · ранее":""):"—/2";
 $("progress").max=2;$("progress").value=done||0;
 $("receiptState").textContent=c?.command_id||"Тестовая очередь";
 $("taskTitle").textContent=v.title;$("status").textContent=actionError||v.hint;
 $("copy").hidden=v.kind!=="ready";$("copy").disabled=busy||v.kind!=="ready";
 $("open").hidden=!route||exact;$("open").disabled=busy||!route||exact;
 $("recoverPanel").hidden=v.kind!=="recover";
 $("recover").disabled=busy||v.kind!=="recover"||!$("recoverConfirm").checked;
 $("previewPanel").hidden=!c||c.state!=="READY"||!!observation?.error||!exact;
 $("preview").value=$("previewPanel").hidden?"":commandText(c);
 $("bind").disabled=busy||!!route||!$("confirm").checked;
 if(v.kind==="bind")$("settings").open=true;
 $("alias").disabled=busy;$("confirm").disabled=busy||!!route;$("recoverConfirm").disabled=busy;
 $("fetch").disabled=busy;
 $("connection").textContent=observation?.error?"GitHub · нет связи":observation?.checkedAt?"GitHub · "+new Date(observation.checkedAt).toLocaleTimeString("ru-RU",{hour:"2-digit",minute:"2-digit"}):"GitHub · неизвестно";
 $("diagnostics").textContent="Установка "+s.registry.installation.slice(0,8)+" · ID "+chrome.runtime.id+" · маршруты "+Object.keys(s.registry.routes).length+"/3 · "+(q?"ревизия "+q.revision:"нет снимка")+" · "+(c?.state||"—")+(receipt?" · "+receipt.state:"")+(observation?.error?" · "+observation.error:"");
}
async function safeRender(){try{await render()}catch(e){disable();$("status").textContent=String(e.message||e)}}
function action(id,fn){
 $(id).addEventListener("click",async()=>{
  if(busy||$(id).disabled)return;
  const p=selected;busy=true;++version;disable();actionError="";
  try{await fn(p)}catch(e){actionError=String(e.message||e)}
  finally{busy=false;await safeRender()}
 });
}
function sameSelection(s,p){if(s.registry.selected!==p)throw Error("Выбран другой проект; повторите проверку")}
action("bind",p=>locked(async()=>{
 const s=await state();sameSelection(s,p);
 await saveRegistry({...s.registry,routes:bindRoute(s.registry.routes,p,await activeUrl(),$("confirm").checked)});
 $("confirm").checked=false;$("settings").open=false;
}));
action("open",async p=>{
 const s=await state();sameSelection(s,p);
 const route=s.registry.routes[p];if(!route)throw Error("Нет привязанного чата");
 const url=chatRoute(route.url).url;
 const tabs=await chrome.tabs.query({});
 const found=tabs.find(t=>t.url&&routeMatches(route,t.url));
 if(found){await chrome.tabs.update(found.id,{active:true});if(found.windowId!=null)await chrome.windows.update(found.windowId,{focused:true})}
 else await chrome.tabs.create({url});
});
action("fetch",()=>refresh(true));
action("copy",p=>locked(async()=>{
 const before=currentQueue(),expected=readyFor(before,p)?.command_id;
 await refresh(true);const q=currentQueue();
 if(q.revision!==before.revision)throw Error("Очередь обновилась. Проверьте новую команду.");
 const s=await state();sameSelection(s,p);
 const c=authorize(q,p,s.registry.routes,await activeUrl(),expected);
 if(Object.hasOwn(s.receipts,c.command_id))throw Error("Команда уже зарезервирована");
 s.receipts[c.command_id]={state:"COPY_RESERVED",at:new Date().toISOString()};
 await chrome.storage.local.set({receipts:s.receipts});
 if(!routeMatches(s.registry.routes[p],await activeUrl(),c.session_generation))throw Error("Вкладка изменилась. Требуется сверка.");
 await navigator.clipboard.writeText(commandText(c));
 s.receipts[c.command_id].state="COPIED_NOT_SENT";
 await chrome.storage.local.set({receipts:s.receipts});
}));
action("recover",p=>locked(async()=>{
 const expected=readyFor(currentQueue(),p)?.command_id,confirmed=$("recoverConfirm").checked;
 await refresh(true);const q=currentQueue(),s=await state();sameSelection(s,p);
 const c=authorize(q,p,s.registry.routes,await activeUrl(),expected);
 const audit=recoverReceipt(stream(q,p),c,s.receipts[c.command_id],confirmed);
 delete s.receipts[c.command_id];
 await chrome.storage.local.set({receipts:s.receipts,recoveryHistory:[...s.recoveryHistory,{...audit,command_id:c.command_id,at:new Date().toISOString(),revision:q.revision}]});
 $("recoverConfirm").checked=false;actionError="Резервирование снято по вашему подтверждению.";
}));
$("alias").addEventListener("change",async()=>{
 if(busy)return;
 const target=$("alias").value;busy=true;++version;disable();actionError="";
 $("confirm").checked=false;$("recoverConfirm").checked=false;
 try{await locked(async()=>{const s=await state();await saveRegistry({...s.registry,selected:target})})}
 catch(e){actionError=String(e.message||e)}
 finally{busy=false;await safeRender()}
});
for(const id of ["confirm","recoverConfirm"])$(id).addEventListener("change",()=>{if(!busy)void safeRender()});
chrome.storage.onChanged.addListener((changes,area)=>{
 if(area!=="local"||busy)return;
 if(changes[KEY])observation=changes[KEY].newValue||null;
 void safeRender();
});
busy=true;disable();
locked(registry).then(()=>refresh(true)).catch(e=>{actionError=String(e.message||e)}).finally(async()=>{busy=false;await safeRender()});
