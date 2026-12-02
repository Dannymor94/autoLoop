import {validTicket,validRoute,validateScope,verifyPayload} from "./core.mjs";
const $=id=>document.getElementById(id);
let ticket=null,scope=null,bound=null,busy=false;
const notice=text=>$("status").textContent=text;
function render(){
 $("scope").hidden=!scope;
 $("identity").textContent=scope?scope.project_id+" · "+scope.task_id+" · поколение "+scope.generation+" · "+scope.delivery_state:"";
 $("reserve").disabled=busy||!scope||scope.delivery_state!=="READY";
 $("ack").disabled=busy||!scope||scope.delivery_state!=="RECONCILE_REQUIRED";
 $("connect").disabled=busy;$("clear").disabled=busy;$("ticket").disabled=busy;
}
function clear(){
 ticket=null;scope=null;bound=null;$("ticket").value="";render();
}
async function tab(){
 const [active]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!active||!Number.isInteger(active.id)||!validRoute(active.url))throw new Error("Откройте точный чат ChatGPT");
 return {id:active.id,url:active.url};
}
async function sameTab(){
 const observed=await tab();
 if(!bound||observed.id!==bound.id||observed.url!==bound.url)throw new Error("Активный чат изменился");
 return observed;
}
async function call(operation,confirmed=false){
 if(!["status","reserve","ack"].includes(operation)||!validTicket(ticket))throw new Error("Нет действительного билета");
 const observed=await sameTab();
 const response=await fetch("http://127.0.0.1:8765/api/device/"+operation,{
   method:"POST",headers:{"Authorization":"Bearer "+ticket,"Content-Type":"application/json","Accept":"application/json"},
   credentials:"omit",redirect:"error",cache:"no-store",signal:AbortSignal.timeout(10000),
   body:JSON.stringify({chat_url:observed.url,confirmed})
 });
 if(!response.ok)throw new Error("Сервер отклонил запрос (HTTP "+response.status+")");
 return response.json();
}
async function action(fn){
 if(busy)return;busy=true;render();
 try{await fn()}catch(error){clear();notice(error.message+". Если резервирование могло состояться, проверьте состояние в панели; не отправляйте повторно.")}
 finally{busy=false;render()}
}
$("connect").addEventListener("click",()=>action(async()=>{
 const supplied=$("ticket").value.trim();clear();
 if(!validTicket(supplied))throw new Error("Неверный формат билета");
 ticket=supplied;bound=await tab();scope=validateScope(await call("status"),bound.url);await sameTab();
 notice(scope.delivery_state==="RECONCILE_REQUIRED"?"Требуется сверка: повторное копирование запрещено.":"Маршрут и команда подтверждены.");
}));
$("reserve").addEventListener("click",()=>action(async()=>{
 if(!scope||scope.delivery_state!=="READY")return;
 if(!confirm("Резервировать команду для "+scope.project_id+"? Отправка вручную."))return;
 const fresh=validateScope(await call("status"),bound.url);
 if(fresh.request_id!==scope.request_id||fresh.payload_digest!==scope.payload_digest||fresh.delivery_state!=="READY")throw new Error("Команда изменилась");
 const result=await call("reserve",true);
 const message=await verifyPayload(fresh,result);
 await sameTab();
 await navigator.clipboard.writeText(message);
 scope={...fresh,delivery_state:"RECONCILE_REQUIRED"};
 notice("Скопировано. Вставьте в этот чат и отправьте вручную. Затем подтвердите доставку.");
}));
$("ack").addEventListener("click",()=>action(async()=>{
 if(!scope||scope.delivery_state!=="RECONCILE_REQUIRED")return;
 if(!confirm("Вы подтверждаете фактическую доставку именно этой команды в этот чат?"))return;
 const fresh=validateScope(await call("status"),bound.url);
 if(fresh.request_id!==scope.request_id||fresh.payload_digest!==scope.payload_digest||fresh.delivery_state!=="RECONCILE_REQUIRED")throw new Error("Состояние изменилось");
 const result=await call("ack",true);
 if(result?.request_id!==scope.request_id||result?.delivery_state!=="ACKED")throw new Error("ACK не подтверждён");
 clear();notice("Доставка подтверждена сервером. Задача ещё не завершена.");
}));
$("clear").addEventListener("click",()=>{clear();notice("Билет удалён из памяти окна.")});
window.addEventListener("pagehide",clear);
render();
