import {fetchQueue,ready} from "./core.mjs";
const KEY="al514Observation",ALARM="al514-poll";let pending=null;
async function badge(o){const {receipts={}}=await chrome.storage.local.get("receipts");const r=ready(o?.snapshot);await chrome.action.setBadgeText({text:o?.error?"?":r&&!receipts[r.round]?"1":""})}
function refresh(force=false){if(pending)return pending;pending=(async()=>{const old=(await chrome.storage.local.get(KEY))[KEY]||{};if(Date.now()<(old.nextAt||0)&&(old.error||!force)){await badge(old);return old}let o;try{o={snapshot:await fetchQueue(old.snapshot),checkedAt:Date.now(),error:null,failures:0,nextAt:Date.now()+180000}}catch(e){const failures=(old.failures||0)+1;o={...old,error:String(e.message||e),failures,nextAt:Math.max(Date.now()+Math.min(3600000,180000*2**Math.min(5,failures-1)),e.retryAt||0)}}await chrome.storage.local.set({[KEY]:o});await badge(o);return o})().finally(()=>{pending=null});return pending}
async function start(){if(!await chrome.alarms.get(ALARM))await chrome.alarms.create(ALARM,{periodInMinutes:3});await refresh()}
chrome.runtime.onInstalled.addListener(()=>void start().catch(()=>{}));chrome.runtime.onStartup.addListener(()=>void start().catch(()=>{}));chrome.alarms.onAlarm.addListener(a=>{if(a.name===ALARM)void refresh().catch(()=>{})});
chrome.runtime.onMessage.addListener((m,s,respond)=>{if(s.id!==chrome.runtime.id||m?.type!=="AL514_REFRESH")return;refresh(m.force===true).then(o=>respond(o),()=>respond({error:"Ошибка обновления"}));return true});
chrome.storage.onChanged.addListener((changes,area)=>{if(area==="local"&&changes.receipts)void chrome.storage.local.get(KEY).then(o=>badge(o[KEY])).catch(()=>{})});
void start().catch(()=>{});
