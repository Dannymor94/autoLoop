import {chatRoute,register,validate,message,authorize} from "./core.mjs";
const $ = id => document.getElementById(id);
const SOURCE = "https://raw.githubusercontent.com/Dannymor94/autoLoop/smoke/al-502-browser-gateway/browser-gateway/command.json";
const COMMAND_ID = "SMOKE-WEB-003";
let busy = false;
let command = null;
const status = (s,error=false) => { $("status").textContent=s; $("status").dataset.error=String(error); };
async function activeUrl(){
  const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
  if (!tab?.url) throw Error("Откройте чат и снова нажмите значок расширения");
  return tab.url;
}
async function state(){
  const s = await chrome.storage.local.get(["routes","receipts"]);
  return {routes:s.routes || {}, receipts:s.receipts || {}};
}
async function locked(fn){
  if (!navigator.locks) throw Error("Нет безопасной блокировки");
  return navigator.locks.request("autoloop-smoke",fn);
}
function disable(){
  for(const id of ["bind","open","fetch","copy"]) $(id).disabled=true;
}
async function render(){
  disable();
  const {routes,receipts}=await state();
  const alias=$("alias").value;
  const route=Object.hasOwn(routes,alias)?routes[alias]:null;
  let url=null;
  try{url=await activeUrl()}catch{}
  let exact=false;
  try{exact=!!route&&chatRoute(url).url===route.url}catch{}
  $("routeState").textContent="Маршрут: "+(!route?"не привязан":exact?"совпадает с текущим чатом":"привязан, открыт другой чат");
  const reserved=Object.hasOwn(receipts,COMMAND_ID);
  const receipt=reserved?receipts[COMMAND_ID]:null;
  $("receiptState").textContent=COMMAND_ID+": "+(!reserved?"не копировалась":receipt?.state==="COPIED_NOT_SENT"?"скопирована — повтор запрещён":"зарезервирована — повтор запрещён");
  $("bind").disabled=busy||!!route||!$("confirm").checked;
  $("open").disabled=busy||!route;
  $("fetch").disabled=busy;
  let allowed=false;
  try{if(command&&alias===command.project_id){authorize(command,routes,url,receipts);allowed=true}}catch{}
  $("copy").disabled=busy||!allowed;
}
function action(id,fn){
  $(id).addEventListener("click", async () => {
    if (busy||$(id).disabled) return;
    busy=true;disable();
    try{await fn();}catch(e){status(String(e.message||e),true);}
    finally{busy=false;try{await render()}catch(e){disable();status(String(e.message||e),true)}}
  });
}
action("bind",()=>locked(async()=>{
  const {routes}=await state();
  const next=register(routes,$("alias").value,await activeUrl(),$("confirm").checked);
  await chrome.storage.local.set({routes:next});
  $("confirm").checked=false;
  status("Маршрут сохранён только на этом устройстве.");
}));
action("open",async()=>{
  const {routes}=await state();
  const r=routes[$("alias").value];
  if(!r) throw Error("Сначала привяжите чат");
  const url=chatRoute(r.url).url;
  try{if(chatRoute(await activeUrl()).url===url){status("Нужный чат уже открыт.");return}}catch{}
  await chrome.tabs.create({url});
});
action("fetch",async()=>{
  command=null;$("preview").value="";
  const response=await fetch(SOURCE,{cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(10000)});
  if(!response.ok) throw Error("GitHub: HTTP "+response.status);
  const raw=await response.text();
  if(raw.length>4096) throw Error("Команда слишком большая");
  command=validate(JSON.parse(raw));
  $("preview").value=message(command);
  const {routes,receipts}=await state();
  try{
    if($("alias").value!==command.project_id)throw Error("Выберите проект autoLoop");
    authorize(command,routes,await activeUrl(),receipts);
    status("Команда получена. Можно скопировать.");
  }catch(e){status(String(e.message||e),true)}
});
action("copy",()=>locked(async()=>{
  const {routes,receipts}=await state();
  const c=validate(command);
  if($("alias").value!==c.project_id)throw Error("Выберите проект autoLoop");
  const text=authorize(c,routes,await activeUrl(),receipts);
  receipts[c.command_id]={state:"COPY_RESERVED",at:new Date().toISOString()};
  await chrome.storage.local.set({receipts});
  if (chatRoute(await activeUrl()).url !== routes[c.project_id].url)
    throw Error("Вкладка изменилась: копирование отменено; требуется сверка");
  await navigator.clipboard.writeText(text);
  receipts[c.command_id].state="COPIED_NOT_SENT";
  await chrome.storage.local.set({receipts});
  status("Скопировано. Вставьте в чат и отправьте вручную. Это не ACK.");
}));
for(const id of ["alias","confirm"]) $(id).addEventListener("change",()=>{if(!busy)render().catch(e=>{disable();status(String(e.message||e),true)})});
chrome.storage.onChanged.addListener((_changes,area)=>{if(area==="local"&&!busy)render().catch(e=>{disable();status(String(e.message||e),true)})});
render().then(()=>status("Локальное состояние проверено.")).catch(e=>{disable();status(String(e.message||e),true)});
