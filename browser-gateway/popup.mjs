import {chatRoute,register} from "./core.mjs";
import {IDS,ready,commandText} from "./queue.mjs";
import {KEY} from "./polling.mjs";
import {view,recoverReceipt} from "./view.mjs";
const $=id=>document.getElementById(id);
let busy=false,observation=null,version=0,actionError="";
async function activeUrl(){
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!tab?.url)throw Error("Откройте рабочий чат");
 return tab.url;
}
async function state(){
 const s=await chrome.storage.local.get(["routes","receipts","recoveryHistory"]);
 return {routes:s.routes||{},receipts:s.receipts||{},recoveryHistory:s.recoveryHistory||[]};
}
function locked(fn){
 if(!navigator.locks)throw Error("Нет безопасной блокировки");
 return navigator.locks.request("autoloop-smoke",fn);
}
function disable(){for(const id of ["bind","open","fetch","copy","recover"])$(id).disabled=true}
function matches(url,route){try{return !!route&&chatRoute(url).url===route.url}catch{return false}}
function currentQueue(){
 if(!observation?.snapshot||observation.error)throw Error("Нет подтверждённого состояния GitHub");
 return observation.snapshot;
}
function authorized(q,s,url,expected){
 const c=ready(q),route=s.routes.autoLoop;
 if(!c||c.command_id!==expected||c.project_id!=="autoLoop"||!route||route.generation!==c.session_generation||!matches(url,route))throw Error("Команда или рабочий чат изменились");
 return c;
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
 const route=s.routes.autoLoop,exact=matches(url,route)&&route.generation===1;
 const q=observation?.snapshot,c=q?.commands.find(x=>x.state!=="ACKED"),receipt=c?s.receipts[c.command_id]:null;
 const v=view(observation,exact,!!route,receipt);
 const done=q?.commands.filter(x=>x.state==="ACKED").length;
 $("routeState").textContent=!route?"Не подключён":exact?"Чат подключён":"Другой чат";
 $("routeState").dataset.match=String(exact);
 $("queueState").textContent=q?done+"/"+IDS.length+(observation.error?" · ранее":""):"—/"+IDS.length;
 $("progress").max=IDS.length;$("progress").value=done||0;
 $("receiptState").textContent=c?.command_id||"Тестовая очередь";
 $("taskTitle").textContent=v.title;
 $("status").textContent=actionError||v.hint;
 $("copy").hidden=v.kind!=="ready";
 $("copy").disabled=busy||v.kind!=="ready";
 $("open").hidden=v.kind!=="wrong";
 $("open").disabled=busy||v.kind!=="wrong";
 $("recoverPanel").hidden=v.kind!=="recover";
 $("recover").disabled=busy||v.kind!=="recover"||!$("recoverConfirm").checked;
 $("previewPanel").hidden=!c||c.state!=="READY"||!!observation?.error||!exact;
 $("preview").value=$("previewPanel").hidden?"":commandText(c);
 $("bind").disabled=busy||!!route||!$("confirm").checked;
 if(v.kind==="bind")$("settings").open=true;
 $("fetch").disabled=busy;
 $("connection").textContent=observation?.error?"GitHub · нет связи":observation?.checkedAt?"GitHub · "+new Date(observation.checkedAt).toLocaleTimeString("ru-RU",{hour:"2-digit",minute:"2-digit"}):"GitHub · неизвестно";
 $("diagnostics").textContent=(q?"Ревизия "+q.revision:"Нет снимка")+" · "+(c?.state||"—")+(receipt?" · "+receipt.state:"")+(observation?.error?" · "+observation.error+" · повтор после "+new Date(observation.nextAt).toLocaleTimeString("ru-RU"):"");
}
async function safeRender(){try{await render()}catch(e){disable();$("status").textContent=String(e.message||e)}}
function action(id,fn){
 $(id).addEventListener("click",async()=>{
  if(busy||$(id).disabled)return;
  busy=true;++version;disable();actionError="";
  try{await fn()}catch(e){actionError=String(e.message||e)}
  finally{busy=false;await safeRender()}
 });
}
action("bind",()=>locked(async()=>{
 const s=await state();
 await chrome.storage.local.set({routes:register(s.routes,"autoLoop",await activeUrl(),$("confirm").checked)});
 $("confirm").checked=false;$("settings").open=false;
}));
action("open",async()=>{
 const route=(await state()).routes.autoLoop;if(!route)throw Error("Нет привязанного чата");
 const url=chatRoute(route.url).url;
 const tabs=await chrome.tabs.query({});
 const found=tabs.find(t=>t.url&&matches(t.url,route));
 if(found){await chrome.tabs.update(found.id,{active:true});if(found.windowId!=null)await chrome.windows.update(found.windowId,{focused:true});}
 else await chrome.tabs.create({url});
});
action("fetch",()=>refresh(true));
action("copy",()=>locked(async()=>{
 const before=currentQueue(),expected=ready(before)?.command_id;
 await refresh(true);
 const q=currentQueue();
 if(q.revision!==before.revision)throw Error("Очередь обновилась. Проверьте новую команду.");
 const s=await state(),c=authorized(q,s,await activeUrl(),expected);
 if(Object.hasOwn(s.receipts,c.command_id))throw Error("Команда уже зарезервирована");
 s.receipts[c.command_id]={state:"COPY_RESERVED",at:new Date().toISOString()};
 await chrome.storage.local.set({receipts:s.receipts});
 if(!matches(await activeUrl(),s.routes.autoLoop))throw Error("Вкладка изменилась. Требуется сверка.");
 await navigator.clipboard.writeText(commandText(c));
 s.receipts[c.command_id].state="COPIED_NOT_SENT";
 await chrome.storage.local.set({receipts:s.receipts});
}));
action("recover",()=>locked(async()=>{
 const expected=ready(currentQueue())?.command_id;
 const confirmed=$("recoverConfirm").checked;
 await refresh(true);const q=currentQueue(),s=await state(),c=authorized(q,s,await activeUrl(),expected);
 const audit=recoverReceipt(q,c,s.receipts[c.command_id],confirmed);
 const history=[...s.recoveryHistory,{...audit,command_id:c.command_id,at:new Date().toISOString(),revision:q.revision}];
 delete s.receipts[c.command_id];
 await chrome.storage.local.set({receipts:s.receipts,recoveryHistory:history});
 $("recoverConfirm").checked=false;
 actionError="Резервирование снято по вашему подтверждению. Проверьте команду перед новым копированием.";
}));
for(const id of ["confirm","recoverConfirm"])$(id).addEventListener("change",()=>{if(!busy)void safeRender()});
chrome.storage.onChanged.addListener((changes,area)=>{
 if(area!=="local"||busy)return;
 if(changes[KEY])observation=changes[KEY].newValue||null;
 void safeRender();
});
busy=true;disable();
refresh(true).catch(e=>{actionError=String(e.message||e)}).finally(async()=>{busy=false;await safeRender()});
