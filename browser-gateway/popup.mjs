import {chatRoute,register,validate,message,authorize} from "./core.mjs";
const $ = id => document.getElementById(id);
const SOURCE = "https://raw.githubusercontent.com/Dannymor94/autoLoop/smoke/al-502-browser-gateway/browser-gateway/command.json";
let busy = false;
let command = null;
const status = s => $("status").textContent = s;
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
function action(id,fn){
  $(id).addEventListener("click", async () => {
    if (busy) return;
    busy = true;
    try{await fn();}catch(e){status(String(e.message || e));}
    finally{busy = false;}
  });
}
action("bind",()=>locked(async()=>{
  const {routes}=await state();
  const next=register(routes,$("alias").value,await activeUrl(),$("confirm").checked);
  await chrome.storage.local.set({routes:next});
  status("Маршрут сохранён только на этом устройстве.");
}));
action("open",async()=>{
  const {routes}=await state();
  const r=routes[$("alias").value];
  if(!r) throw Error("Сначала привяжите чат");
  await chrome.tabs.create({url:chatRoute(r.url).url});
});
action("fetch",async()=>{
  command=null; $("copy").disabled=true; $("preview").value="";
  const response=await fetch(SOURCE,{cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(10000)});
  if(!response.ok) throw Error("GitHub: HTTP "+response.status);
  const raw=await response.text();
  if(raw.length>4096) throw Error("Команда слишком большая");
  command=validate(JSON.parse(raw));
  $("preview").value=message(command); $("copy").disabled=false;
  status("Команда получена. Проверьте текст и адрес чата.");
});
action("copy",()=>locked(async()=>{
  const {routes,receipts}=await state();
  const c=validate(command);
  const text=authorize(c,routes,await activeUrl(),receipts);
  // Persist before the clipboard side effect. A crash is fail-closed.
  receipts[c.command_id]={state:"COPY_RESERVED",at:new Date().toISOString()};
  await chrome.storage.local.set({receipts});
  if (chatRoute(await activeUrl()).url !== routes[c.project_id].url)
    throw Error("Вкладка изменилась: копирование отменено; требуется сверка");
  await navigator.clipboard.writeText(text);
  receipts[c.command_id].state="COPIED_NOT_SENT";
  await chrome.storage.local.set({receipts});
  $("copy").disabled=true;
  status("Скопировано. Вставьте в поле ввода и отправьте вручную. Это не ACK.");
}));
state().then(({routes,receipts})=>{
  status("Маршрутов: "+Object.keys(routes).length+" · резервов: "+Object.keys(receipts).length);
}).catch(e=>status(String(e)));
