import {fetchQueue,validateQueue,ready} from "./queue.mjs";
export const KEY="queueObservationAL508";
const PERIOD=180000,MAX_BACKOFF=3600000;
export function validateObservation(old,q){
  validateQueue(q);
  if(old?.snapshot){
    validateQueue(old.snapshot);
    if(q.revision<old.snapshot.revision)throw Error("Откат ревизии очереди");
    // All validated fields have fixed semantics; ignore object-key order.
    const normalize=x=>JSON.stringify([x.schema,x.revision,x.commands.map(c=>[c.command_id,c.project_id,c.session_generation,c.depends_on,c.state,c.claim_id,c.evidence_comment_id])]);
    if(q.revision===old.snapshot.revision&&normalize(q)!==normalize(old.snapshot))throw Error("Конфликт ревизии");
    for(let i=0;i<q.commands.length;i++){
      const a=old.snapshot.commands[i],b=q.commands[i];
      if(a.state==="ACKED"&&(b.state!=="ACKED"||a.claim_id!==b.claim_id||a.evidence_comment_id!==b.evidence_comment_id))throw Error("Изменение подтверждённой команды");
      if(["CLAIMED","UNKNOWN"].includes(a.state)&&(a.claim_id!==b.claim_id||!["CLAIMED","UNKNOWN","ACKED"].includes(b.state)||a.state==="UNKNOWN"&&b.state==="CLAIMED"))throw Error("Отмена центрального резервирования");
    }
  }
  return q;
}
export function delayFor(error,failures,now){
  const fallback=Math.min(MAX_BACKOFF,PERIOD*2**Math.min(5,Math.max(0,failures-1)));
  return Math.max(fallback,Number.isFinite(error?.retryAt)?error.retryAt-now:0);
}
export function badgeFor(observation,receipts={}){
  if(!observation?.snapshot||observation.error)return {text:"?",title:"autoLoop: статус GitHub неизвестен"};
  const c=ready(observation.snapshot);
  if(!c)return {text:"",title:"autoLoop: нет готовых команд"};
  if(Object.hasOwn(receipts,c.command_id))return {text:"",title:"autoLoop: ожидается ACK или сверка"};
  return {text:"1",title:"autoLoop: новая команда"};
}
export function createPoller({read,write,fetcher=fetchQueue,now=Date.now,onUpdate=async()=>{},key=KEY,validate=validateObservation}){
  let pending=null,pendingForce=false;
  async function run(force){
    const old=(await read(key))[key]||null;
    const t=now();
    if(old&&((old.error&&t<old.nextAt)||(!force&&t<old.nextAt))){
      await onUpdate(old);return old;
    }
    let next;
    try{
      const snapshot=validate(old,await fetcher());
      next={snapshot,checkedAt:now(),error:null,failures:0,nextAt:now()+PERIOD};
    }catch(e){
      const failures=(old?.failures||0)+1;
      next={snapshot:old?.snapshot||null,checkedAt:old?.checkedAt||null,error:String(e.message||e),failures,nextAt:now()+delayFor(e,failures,now())};
    }
    await write({[key]:next});await onUpdate(next);return next;
  }
  return {refresh(force=false){
    if(pending){
      // A force request must not be satisfied by an earlier cache-only request.
      if(force&&!pendingForce)return pending.then(()=>this.refresh(true));
      return pending;
    }
    pendingForce=force;
    pending=run(force).finally(()=>{pending=null;pendingForce=false});
    return pending;
  }};
}
