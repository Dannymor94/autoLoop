// A reservation is local, not proof of sending or a central acknowledgement.
import {matchesIdentity} from './gateway-reference/delivery-identity.mjs';
const require=(ok,code)=>{if(!ok)throw Error(code)};
function routeIdentity(b){
 require(b&&Number.isSafeInteger(b.tabId)&&Number.isSafeInteger(b.windowId)&&typeof b.documentId==='string'&&b.documentId.length>0&&typeof b.url==='string','ROUTE_UNAVAILABLE');
 return {tabId:b.tabId,windowId:b.windowId,documentId:b.documentId,url:b.url};
}
export function previewReservation(identity,binding,at){
 require(Number.isSafeInteger(at)&&at>=0,'INVALID_TIME');
 return {identity:structuredClone(identity),binding:routeIdentity(binding),state:'PREPARED_NOT_SENT',at};
}
export function reconcilePreview({receipt,identity,binding,confirmedNotSent}){
 require(confirmedNotSent===true,'OWNER_CONFIRMATION_REQUIRED');
 require(receipt?.state==='PREPARED_NOT_SENT'&&Number.isSafeInteger(receipt.at)&&receipt.at>=0&&matchesIdentity(receipt.identity,identity),'RECONCILE_REQUIRED');
 require(receipt.binding&&Object.keys(receipt.binding).length===4&&Object.entries(routeIdentity(binding)).every(([k,v])=>receipt.binding[k]===v),'RECONCILE_REQUIRED');
 // Re-display only the same deterministic preview; no new reserve, no send, no CAS.
 return true;
}
