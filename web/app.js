"use strict";

// All credentials are delivered through an HttpOnly SameSite cookie.
// CSRF stays in JS memory only, never in localStorage/sessionStorage.
let csrf = null, devicePilot = false;
const pendingStops = new Set();
const $ = (id) => document.getElementById(id);

function notice(message) { $("notice").textContent = message; }

async function api(path, { method = "GET", body = null } = {}) {
  const headers = { "Accept": "application/json" };
  if (body !== null) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrf) headers["X-CSRF-Token"] = csrf;
  const response = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === null ? undefined : JSON.stringify(body)
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    if (response.status === 401) { csrf = null; showAuthenticated(false); }
    throw new Error(error.error || error.detail || `HTTP ${response.status}`);
  }
  return response.json();
}

function showAuthenticated(authorized) {
  $("login").hidden = authorized;
  $("dashboard").hidden = !authorized;
  $("connection").textContent = authorized ? "Подключено" : "Вход не выполнен";
  $("connection").classList.toggle("ok", authorized);
  if (!authorized) { clearGateway(); $("gateway-panel").hidden = true; $("gateway-commands").replaceChildren(); $("gateway-route").replaceChildren(); $("gateway-project").replaceChildren(); $("gateway-url").value = ""; $("gateway-checkpoint").value = ""; $("tasks").replaceChildren(); }
}

function button(label, action, className = "") {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = label;
  element.className = className;
  element.addEventListener("click", action);
  return element;
}

async function mutate(task, command) {
  const idempotency_key = crypto.randomUUID();
  try {
    if (command === "stop") pendingStops.add(task.task_id);
    const result = await api(`/api/tasks/${encodeURIComponent(task.task_id)}/${command}`, { method: "POST", body: { idempotency_key } });
    if (command === "stop") notice(`${task.task_id}: ${result.status}; ожидаем подтверждение остановки.`);
    else notice(`${task.task_id}: ${result.state}; можно запускать новую попытку.`);
    await refresh();
  } catch (error) {
    if (command === "stop") pendingStops.delete(task.task_id);
    notice(`Команда ${command} не подтверждена: ${error.message}`);
  }
}

function renderTask(task) {
  const article = document.createElement("article");
  article.className = "task";
  const name = document.createElement("h3");
  name.textContent = task.task_id;
  article.append(name);
  const details = document.createElement("div");
  details.className = "meta";
  details.textContent = `Проект: ${task.project_id} · Статус: ${task.state} · Версия: ${task.version} · Исправления: ${task.repair_count}${task.reason ? ` · Причина: ${task.reason}` : ""}`;
  article.append(details);
  const controls = document.createElement("div");
  controls.className = "buttons";
  if (task.state === "RUNNING") {
    const stop = button(pendingStops.has(task.task_id) ? "Ожидание Stop…" : "Остановить", () => mutate(task, "stop"), "warning");
    stop.disabled = pendingStops.has(task.task_id);
    controls.append(stop);
  } else {
    pendingStops.delete(task.task_id);
  }
  if (task.state === "BLOCKED" && task.reason === "OWNER_STOP") {
    controls.append(button("Возобновить", () => mutate(task, "resume"), "primary"));
  }
  controls.append(button("События", async () => {
    try {
      const events = await api(`/api/tasks/${encodeURIComponent(task.task_id)}/events`);
      const recent = events.slice(-4).map((event) => `${event.event} → ${event.to}`).join("; ");
      notice(recent || "События пока отсутствуют");
    } catch (error) { notice(error.message); }
  }));
  article.append(controls);
  return article;
}

async function refresh() {
  let tasks;
  try { tasks = await api("/api/tasks"); } catch (error) { clearGateway(); $("gateway-panel").hidden=true; throw error; }
  const target = $("tasks");
  target.replaceChildren(...tasks.map(renderTask));
  await refreshGateway(tasks);
  if (tasks.length === 0) notice("Задач пока нет. Создание выполняется через диспетчер API.");
}

async function restore() {
  try {
    const session = await api("/api/session");
    csrf = session.csrf_token;
    devicePilot = session.device_pilot === true;
    showAuthenticated(true);
    await refresh();
  } catch (_error) {
    csrf = null;
    showAuthenticated(false);
  }
}

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/login", { method: "POST", body: { password: $("password").value } });
    $("password").value = "";
    await restore();
    notice("Вход выполнен.");
  } catch (error) { notice(`Вход не выполнен: ${error.message}`); }
});
$("logout").addEventListener("click", async () => {
  try { await api("/api/logout", { method: "POST" }); } finally { csrf = null; showAuthenticated(false); notice("Вы вышли."); }
});
$("refresh").addEventListener("click", () => refresh().catch((error) => notice(error.message)));
setInterval(() => { if (csrf) refresh().catch((error) => notice(error.message)); }, 5000);
let gatewayRoutes = [], gatewayRows = [], gatewayTasks = [], gatewayBusy = false, gatewayEpoch = 0, gatewayReadEpoch = 0, visibleReceipt = null, visibleCheckpoint = null, ticketPreview = null;
function clearGateway() {
  gatewayEpoch++;
  visibleReceipt = null;
  visibleCheckpoint = null;
  ticketPreview = null;
  $("gateway-ticket-panel").hidden = true;
  $("gateway-payload").value = "";
  $("gateway-payload").hidden = true;
  $("gateway-clear").hidden = true;
}
function identity(row) {
  return {project_id:row.project_id,attempt_id:row.attempt_id,fencing_token:row.fencing_token,
          payload_digest:row.payload_digest,generation:row.generation,confirmed:true};
}
function selectedRoute() { return gatewayRoutes.find(r=>r.project_id===$("gateway-project").value); }
function renderGateway() {
  const project = $("gateway-project").value, route = selectedRoute();
  const link = document.createElement("a");
  if (route) {
    link.href = route.chat_url; link.target = "_blank"; link.rel = "noopener noreferrer";
    link.textContent = "Открыть чат · поколение "+route.generation;
  } else link.textContent = "Чат не привязан";
  $("gateway-route").replaceChildren(link);
  if(route && !route.handoff_confirmed){
    const note=document.createElement("p");note.textContent="Перенос контекста не подтверждён. Новые задачи заблокированы.";
    const show=button("Показать checkpoint",()=>gatewayAction(async()=>{
      clearGateway();const epoch=gatewayEpoch,key=csrf;
      const data=await api("/api/gateway/routes/"+encodeURIComponent(project)+"/checkpoint?generation="+route.generation);
      if(epoch!==gatewayEpoch||csrf!==key||$("gateway-project").value!==project)return;
      if(data.generation!==route.generation||data.project_id!==project||data.checkpoint_hash!==route.checkpoint_hash)throw new Error("Checkpoint не совпал");
      visibleCheckpoint={project,generation:route.generation,digest:route.checkpoint_hash};
      $("gateway-payload").value=JSON.stringify(data,null,2);$("gateway-payload").hidden=false;$("gateway-clear").hidden=false;
      notice("Перенесите checkpoint в новый чат вручную. После подтверждения можно продолжать работу.");
    }));
    const done=button("Подтвердить перенос",()=>gatewayAction(async()=>{
      if(!confirm("Подтверждаете, что checkpoint перенесён именно в новый чат?"))return;
      await api("/api/gateway/routes/"+encodeURIComponent(project)+"/handoff",{method:"POST",body:{generation:route.generation,checkpoint_hash:route.checkpoint_hash,confirmed:true}});
      clearGateway();notice("Перенос подтверждён.");
    }));
    show.disabled=done.disabled=gatewayBusy;$("gateway-route").append(note,show,done);
  }
  $("gateway-claim").disabled = gatewayBusy || !route || !route.handoff_confirmed || !gatewayTasks.some(t=>t.project_id===project && t.state==="READY");
  $("gateway-bind").disabled = gatewayBusy || !project;
  $("gateway-commands").replaceChildren(...gatewayRows.filter(r=>r.project_id===project).map(row=>{
    const item=document.createElement("article"); item.className="task";
    const title=document.createElement("p");title.textContent=row.task_id+" · доставка: "+row.delivery_state;
    item.append(title);
    if(row.delivery_state==="READY"){
      const b=button("Резервировать и показать текст",()=>gatewayAction(async()=>{
        if(!confirm("Резервировать команду для "+row.project_id+" / поколение "+row.generation+"? Повторная выдача запрещена."))return;
        clearGateway();
        const epoch=gatewayEpoch, key=csrf;
        const result=await api("/api/gateway/commands/"+encodeURIComponent(row.request_id)+"/reserve",{method:"POST",body:identity(row)});
        if(epoch!==gatewayEpoch || csrf!==key || $("gateway-project").value!==row.project_id)return;
        if(result.request_id!==row.request_id||result.payload_digest!==row.payload_digest||result.payload?.generation!==row.generation||
           result.payload?.project_id!==row.project_id||result.payload?.attempt_id!==row.attempt_id||result.payload?.fencing_token!==row.fencing_token)
          throw new Error("Идентичность ответа не совпала; нужна сверка");
        const bytes=new TextEncoder().encode(result.payload.instructions);
        const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
        if(epoch!==gatewayEpoch||csrf!==key||$("gateway-project").value!==row.project_id)return;
        if(digest!==result.payload.instructions_hash)throw new Error("Хеш текста не совпал");
        visibleReceipt=row.request_id;
        $("gateway-payload").value="AUTOLOOP HANDOFF · "+row.project_id+" · generation "+row.generation+"\nrequest_id: "+row.request_id+"\nattempt_id: "+row.attempt_id+"\nfencing_token: "+row.fencing_token+"\n\n"+result.payload.instructions;
        $("gateway-payload").hidden=false; $("gateway-clear").hidden=false;
        notice("Скопируйте текст вручную в указанный чат. После отправки подтвердите доставку. Не отправляйте дважды.");
      })); b.disabled=gatewayBusy;item.append(b);
    }
    if(row.delivery_state==="RECONCILE_REQUIRED"){
      const b=button("Подтвердить уже выполненную доставку",()=>gatewayAction(async()=>{
        if(!confirm("Подтверждаете, что именно эта команда уже доставлена в правильный чат? Это не завершение задачи."))return;
        await api("/api/gateway/commands/"+encodeURIComponent(row.request_id)+"/ack",{method:"POST",body:identity(row)});
        clearGateway();notice("Подтверждение доставки записано.");
      }));b.disabled=gatewayBusy;item.append(b);
    }
    if(devicePilot && ["READY","RECONCILE_REQUIRED"].includes(row.delivery_state)){
      const ticket=button("Создать билет Chrome (5 мин)",()=>gatewayAction(async()=>{
        if(!confirm("Выдать одноразовый доступ к команде "+row.task_id+" для Chrome?"))return;
        clearGateway();const epoch=gatewayEpoch,key=csrf;
        const result=await api("/api/gateway/device-ticket",{method:"POST",body:{request_id:row.request_id,confirmed:true}});
        if(epoch!==gatewayEpoch||csrf!==key||$("gateway-project").value!==row.project_id)return;
        if(result.request_id!==row.request_id||typeof result.ticket!=="string")throw new Error("Билет не подтверждён");
        ticketPreview={token:result.ticket,request_id:row.request_id,project:row.project_id,expires:Date.now()+Math.min(result.expires_in_seconds,300)*1000};
        $("gateway-ticket-panel").hidden=false;$("gateway-clear").hidden=false;
        notice("Скопируйте билет в отдельное расширение autoLoop Private. Не отправляйте его в чат.");
      }));ticket.disabled=gatewayBusy;item.append(ticket);
    }
    return item;
  }));
}
async function refreshGateway(tasks){
  if(gatewayBusy || !csrf)return;
  const key=csrf, epoch=++gatewayReadEpoch;
  try{
    const [routes,rows]=await Promise.all([api("/api/gateway/routes"),api("/api/gateway/commands")]);
    if(!csrf || csrf!==key || epoch!==gatewayReadEpoch || gatewayBusy)return;
    gatewayRoutes=routes;gatewayRows=rows;gatewayTasks=tasks;
    const select=$("gateway-project"),previous=select.value;
    const projects=[...new Set([...tasks.map(t=>t.project_id),...routes.map(r=>r.project_id)])].sort();
    select.replaceChildren(...projects.map(p=>{const o=document.createElement("option");o.value=p;o.textContent=p;return o;}));
    if(projects.includes(previous))select.value=previous;
    if(visibleCheckpoint&&!routes.some(r=>r.project_id===select.value&&r.project_id===visibleCheckpoint.project&&r.generation===visibleCheckpoint.generation&&r.checkpoint_hash===visibleCheckpoint.digest&&!r.handoff_confirmed))clearGateway();
    if(ticketPreview&&(Date.now()>=ticketPreview.expires||!rows.some(r=>r.request_id===ticketPreview.request_id&&r.project_id===select.value&&["READY","RECONCILE_REQUIRED"].includes(r.delivery_state))))clearGateway();
    if(visibleReceipt&&!rows.some(r=>r.request_id===visibleReceipt&&r.project_id===select.value&&r.delivery_state==="RECONCILE_REQUIRED"))clearGateway();
    $("gateway-panel").hidden=false;renderGateway();
  }catch(error){if(epoch!==gatewayReadEpoch)return;clearGateway();gatewayRoutes=[];gatewayRows=[];gatewayTasks=[];$("gateway-panel").hidden=true;}
}
async function gatewayAction(fn){
  if(gatewayBusy||!csrf)return;gatewayReadEpoch++;gatewayBusy=true;renderGateway();
  try{await fn();}catch(error){clearGateway();notice("Операция не подтверждена: "+error.message+"; проверьте состояние, не повторяйте отправку.");}
  finally{gatewayBusy=false;if(csrf)await refresh().catch(error=>{clearGateway();notice(error.message);});}
}
$("gateway-project").addEventListener("change",()=>{clearGateway();renderGateway();});
$("gateway-clear").addEventListener("click",clearGateway);
$("gateway-ticket-copy").addEventListener("click",async()=>{
  const preview=ticketPreview;
  if(!csrf||!preview||Date.now()>=preview.expires||$("gateway-project").value!==preview.project){clearGateway();return;}
  try{await navigator.clipboard.writeText(preview.token);clearGateway();notice("Билет скопирован. Вставьте только в autoLoop Private, не в чат.");}
  catch(error){clearGateway();notice("Не удалось скопировать билет. Выдайте новый через панель.");}
});
$("gateway-bind").addEventListener("click",()=>gatewayAction(async()=>{
  const project=$("gateway-project").value,route=selectedRoute(),chat_url=$("gateway-url").value.trim(),reason=$("gateway-reason").value;
  if(!confirm("Подтверждаете точный чат для "+project+"?"))return;
  await api("/api/gateway/routes/"+encodeURIComponent(project),{method:"POST",body:{expected_generation:route?.generation??0,chat_url,reason,checkpoint_hash:$("gateway-checkpoint").value.trim()||null,confirmed:true}});
  clearGateway();$("gateway-url").value="";$("gateway-checkpoint").value="";notice("Привязка сохранена.");
}));
$("gateway-claim").addEventListener("click",()=>gatewayAction(async()=>{
  const route=selectedRoute();if(!route||!confirm("Выделить одну готовую задачу проекта "+route.project_id+"?"))return;
  await api("/api/gateway/projects/"+encodeURIComponent(route.project_id)+"/claim",{method:"POST",body:{generation:route.generation,idempotency_key:crypto.randomUUID(),confirmed:true}});
  notice("Запрос выделения задачи обработан. Проверьте очередь.");
}));
window.addEventListener("pagehide",clearGateway);
restore();
