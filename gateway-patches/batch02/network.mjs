import {nextAllowed,retryDelay} from './checks.mjs';
function uint(headers,key){const x=headers?.get?.(key);return typeof x==='string'&&/^\d{1,15}$/.test(x)&&Number.isSafeInteger(Number(x))?Number(x):null;}
export function githubMeta(headers,status){const remaining=uint(headers,'x-ratelimit-remaining'),limit=uint(headers,'x-ratelimit-limit'),reset=uint(headers,'x-ratelimit-reset');const retry=headers?.get?.('retry-after');const retryAt=typeof retry==='string'&&!/^\d+$/.test(retry)?Date.parse(retry):NaN;const retryAfterSeconds=uint(headers,'retry-after');return {http:status,reason:status===403||status===429?remaining===0?'PRIMARY_LIMIT_INDICATED':retryAfterSeconds!==null||Number.isFinite(retryAt)||status===429?'RATE_LIMIT_SIGNAL':'FORBIDDEN_UNCLASSIFIED':status>=200&&status<300?'HTTP_OK':'HTTP_ERROR',remaining,limit,resetAt:reset===null?null:reset*1000,retryAfterSeconds,retryAfterAt:Number.isFinite(retryAt)?retryAt:null};}
export function networkDeadline(previous,now,status,headers){if(previous?.pending!==undefined&&typeof previous.pending!=='boolean')throw Error('NETWORK_STATE_INVALID');const old=previous?.rateFailures??0;if(!Number.isSafeInteger(old)||old<0)throw Error('NETWORK_STATE_INVALID');const rate=status===403||status===429;const rateFailures=rate?Math.min(16,old+1):status>=200&&status<300?0:old;const floor=rate?Math.min(3600000,60000*2**Math.min(6,rateFailures-1)):30000;return {next:nextAllowed(previous,now,Math.max(floor,retryDelay(headers,now,status))),rateFailures};}
// Reservation phase is durable before dispatch. A crash before dispatch is recoverable;
// a dispatched/legacy pending record may hide server Retry-After and must stay blocked.
export function reserveNetwork(previous,now,delay){
 networkDeadline(previous,now,200,undefined);
 if(previous?.pending)throw Error('NETWORK_RECONCILIATION_REQUIRED');
 return {...previous,next:nextAllowed(previous,now,delay),pending:true,reservationVersion:1,phase:'RESERVED'};
}
export function dispatchNetwork(reserved,now,delay){
 networkDeadline(reserved,now,200,undefined);
 if(reserved?.pending!==true||reserved.reservationVersion!==1||reserved.phase!=='RESERVED')throw Error('NETWORK_RECONCILIATION_REQUIRED');
 return {...reserved,next:nextAllowed(reserved,now,delay),phase:'DISPATCHED'};
}
export function releaseBeforeDispatch(record){
 if(record?.pending!==true||record.reservationVersion!==1||!['RESERVED','DISPATCHED'].includes(record.phase))throw Error('NETWORK_RECONCILIATION_REQUIRED');
 const {phase,reservationVersion,...rest}=record;return {...rest,pending:false};
}
// Caller is a serialized worker operation with no active network dispatch. The persisted
// RESERVED state proves fetch was never invoked. Keep the existing deadline, do not probe.
export function recoverUndispatched(record,now){
 if(record?.pending===true&&record.reservationVersion===1&&record.phase==='RESERVED'){networkDeadline(record,now,200,undefined);return releaseBeforeDispatch(record);}
 return null;
}
