// Route continuity after Chrome restart. No browser actions or storage writes here.
const req=(ok,code)=>{if(!ok)throw Error(code)};
const valid=b=>{
 if(!b||typeof b!=='object'||Array.isArray(b)||!Number.isSafeInteger(b.tabId)||b.tabId<0||!Number.isSafeInteger(b.windowId)||b.windowId<0||typeof b.documentId!=='string'||!b.documentId.length||typeof b.url!=='string')return false;
 try{const u=new URL(b.url);return u.origin==='https://chatgpt.com'&&!u.username&&!u.password&&u.href===b.url&&/^(?:\/g\/g-p-[A-Za-z0-9_-]+)?\/c\/[A-Za-z0-9_-]{8,128}\/?$/.test(u.pathname);}catch{return false;}
};
export function verifySavedRoute({previous,target,consent}){
 req(consent===true,'CONSENT_REQUIRED');
 req(valid(previous)&&valid(target),'ROUTE_UNAVAILABLE');
 req(previous.url===target.url,'SAVED_CHAT_CHANGED');
 return true;
}
export function verifyRestoreBinding({previous,target,confirmedSameChat=false}){
 req(valid(previous)&&valid(target),'RECONCILE_REQUIRED');
 if(previous.url!==target.url)throw Error('RECONCILE_REQUIRED');
 if(['tabId','windowId','documentId'].every(k=>previous[k]===target[k]))return true;
 // Only an explicit second attestation can recover a reservation against a new
 // document of the identical chat. Caller independently verifies active document.
 req(confirmedSameChat===true,'REBIND_CONFIRMATION_REQUIRED');
 return true;
}
