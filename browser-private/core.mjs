// Pure protocol checks. Never accesses ChatGPT DOM.
const ROUTE=/^https:\/\/chatgpt\.com\/(?:g\/g-p-[a-zA-Z0-9-]+\/)?c\/[a-zA-Z0-9-]{8,128}$/;
const HEX=/^[a-f0-9]{64}$/;
export function validRoute(url){return typeof url==="string"&&url.length<=512&&ROUTE.test(url)&&!/[\r\n]/.test(url)}
export function validTicket(ticket){return typeof ticket==="string"&&/^[A-Za-z0-9_-]{43}$/.test(ticket)&&ticket.length===43}
export function canonical(value){
  if(value===null||typeof value==="string"||typeof value==="boolean"||(typeof value==="number"&&Number.isSafeInteger(value)))return JSON.stringify(value);
  if(Array.isArray(value))return "["+value.map(canonical).join(",")+"]";
  if(value&&typeof value==="object"&&Object.getPrototypeOf(value)===Object.prototype)return "{"+Object.keys(value).sort().map(k=>JSON.stringify(k)+":"+canonical(value[k])).join(",")+"}";
  throw new Error("Неподдерживаемый тип данных");
}
export async function sha256(text){
 const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(text));
 return Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
}
export function validateScope(row,url){
 if(!row||!validRoute(url)||row.chat_url!==url||!["READY","RECONCILE_REQUIRED","ACKED"].includes(row.delivery_state)||
 !["request_id","project_id","task_id","attempt_id"].every(k=>typeof row[k]==="string"&&row[k].length>0&&row[k].length<=120)||
 !Number.isSafeInteger(row.generation)||row.generation<1||!Number.isSafeInteger(row.fencing_token)||row.fencing_token<1||
 typeof row.payload_digest!=="string"||!HEX.test(row.payload_digest))throw new Error("Команда или маршрут не совпали");
 return row;
}
export async function verifyPayload(row,result){
 const p=result?.payload;
 if(result?.request_id!==row.request_id||result?.payload_digest!==row.payload_digest||result?.delivery_state!=="RESERVED"||result?.manual_send_required!==true||
 !p||p.worker_id!=="browser-gateway"||!["project_id","task_id","attempt_id","generation","fencing_token"].every(k=>p[k]===row[k])||
 typeof p.instructions!=="string"||typeof p.instructions_hash!=="string"||!HEX.test(p.instructions_hash)||
 await sha256(p.instructions)!==p.instructions_hash||await sha256(canonical(p))!==row.payload_digest)throw new Error("Проверка содержимого не пройдена");
 return "AUTOLOOP HANDOFF · "+row.project_id+" · generation "+row.generation+"\nrequest_id: "+row.request_id+"\nattempt_id: "+row.attempt_id+"\nfencing_token: "+row.fencing_token+"\n\n"+p.instructions;
}
