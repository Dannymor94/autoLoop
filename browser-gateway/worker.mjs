import {fetchQueue,ready} from "./queue.mjs";
const NAME="autoloop-queue-poll";
let busy=false;
async function poll(){
 if(busy)return;busy=true;
 try{
   const q=await fetchQueue();const c=ready(q);
   const {receipts={}}=await chrome.storage.local.get("receipts");
   const waiting=!!c&&!Object.hasOwn(receipts,c.command_id);
   await chrome.action.setBadgeText({text:waiting?"1":""});
   await chrome.action.setTitle({title:waiting?"autoLoop: команда ожидает подтверждения":"autoLoop: "+(c?"команда уже скопирована":"нет готовой команды")});
 }catch{
   await chrome.action.setBadgeText({text:"?"});
   await chrome.action.setTitle({title:"autoLoop: статус GitHub неизвестен"});
 }finally{busy=false}
}
async function start(){
 if(!await chrome.alarms.get(NAME))await chrome.alarms.create(NAME,{periodInMinutes:3});
 await poll();
}
chrome.runtime.onInstalled.addListener(()=>{void start()});
chrome.runtime.onStartup.addListener(()=>{void start()});
chrome.alarms.onAlarm.addListener(a=>{if(a.name===NAME)void poll()});
void start();
