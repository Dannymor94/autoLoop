import {createPoller} from "./polling.mjs";
import {badgeFor,KEY,fetchMulti,validateObservation} from "./multi.mjs";
const NAME="autoloop-queue-poll";
const read=keys=>chrome.storage.local.get(keys);
const write=value=>chrome.storage.local.set(value);
async function updateBadge(observation){
 const {receipts={}}=await read("receipts");
 const b=badgeFor(observation,receipts);
 await chrome.action.setBadgeText({text:b.text});
 await chrome.action.setTitle({title:b.title});
}
const poller=createPoller({read,write,onUpdate:updateBadge,key:KEY,fetcher:fetchMulti,validate:validateObservation});
async function start(){
 if(!await chrome.alarms.get(NAME))await chrome.alarms.create(NAME,{periodInMinutes:3});
 await poller.refresh();
}
chrome.runtime.onInstalled.addListener(()=>{void start().catch(()=>{})});
chrome.runtime.onStartup.addListener(()=>{void start().catch(()=>{})});
chrome.alarms.onAlarm.addListener(a=>{if(a.name===NAME)void poller.refresh().catch(()=>{})});
chrome.runtime.onMessage.addListener((message,sender,respond)=>{
 if(sender.id!==chrome.runtime.id||message?.type!=="QUEUE_REFRESH")return;
 poller.refresh(message.force===true).then(observation=>respond({observation}),()=>respond({error:"Не удалось проверить очередь"}));
 return true;
});
chrome.storage.onChanged.addListener((changes,area)=>{
 if(area==="local"&&changes.receipts)void read(KEY).then(s=>updateBadge(s[KEY])).catch(()=>{});
});
void start().catch(()=>{});
