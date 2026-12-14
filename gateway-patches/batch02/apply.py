"""Apply BATCH-02 to a verified BATCH-01 directory, for internal regression only."""
from pathlib import Path
import hashlib
import shutil
import sys

ROOT=Path(__file__).resolve().parent
src=Path(sys.argv[1]).resolve();p=Path(sys.argv[2]).resolve();model=Path(sys.argv[3]).resolve()
def blob(f):
 data=f.read_bytes();return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
BEFORE={'handoff-recovery.mjs':'4af753a943475cf395d7452270647efd58d73450','monitor.mjs':'fbb777e860d94c792ea61d6f49fa92f93894170b','network.mjs':'f367d817607d64242c4a8d14eddec33f831c1505','popup.html':'1ce9463ed53f8d2aebd9a00355158c1af028bc18','popup.mjs':'c712e79518071b2c2068e9db0ae03168bd977a8f','tests/monitor.test.mjs':'4808b785d83525818741aa690faa71d04b57ad00','worker.mjs':'7ce69620c09ec47f4cae2334aa50ee916140da11'}
AFTER={'gateway-reference/batch-view.mjs':'d29e6d56f0e590009fcca25998f9b7158d84599c','gateway-reference/cloud-batch.mjs':'b02974252739efaba68fe0eb230b68684f37cbaa','handoff-recovery.mjs':'b35c7de398a25253a4abde573e07c3317782d001','monitor.mjs':'5104e33c11f563c3b5b39172e047711ac26c9a7d','network.mjs':'15fefe2288e4e60caae58efc973e30743d868328','popup.html':'b7f74e8e24568e0e0fa3d1a3e9662e705b328e17','popup.mjs':'637a1d6203e86ba5362bbad7daa12b665208042c','tests/batch-integration.test.mjs':'cba04d9f94a3c363a43f9c52bc54603a75f9f6df','tests/monitor.test.mjs':'cd3ce94adca6641e6ec788b6ee858501b59a4149','tests/network-recovery.test.mjs':'ba422d3057c5e110649ec5f8727031c544619cb2','worker.mjs':'a13cb32a03a9c35dc6a4de8f783745f0b4d4225c'}
for rel,h in BEFORE.items():
 if blob(src/rel)!=h:raise ValueError('bad input '+rel)
if p.exists() or p.is_relative_to(src):raise ValueError('unsafe output')
for source,rel in [(ROOT/'batch-view.mjs','gateway-reference/batch-view.mjs'),(model,'gateway-reference/cloud-batch.mjs'),(ROOT/'network.mjs','network.mjs'),(ROOT/'tests/batch-integration.test.mjs','tests/batch-integration.test.mjs'),(ROOT/'tests/network-recovery.test.mjs','tests/network-recovery.test.mjs')]:
 if blob(source)!=AFTER[rel]:raise ValueError('bad source '+rel)
shutil.copytree(src,p)
for source,rel in [(ROOT/'batch-view.mjs','gateway-reference/batch-view.mjs'),(model,'gateway-reference/cloud-batch.mjs'),(ROOT/'network.mjs','network.mjs'),(ROOT/'tests/batch-integration.test.mjs','tests/batch-integration.test.mjs'),(ROOT/'tests/network-recovery.test.mjs','tests/network-recovery.test.mjs')]:shutil.copyfile(source,p/rel)
def edit(file, pairs):
 f=p/file;s=f.read_text()
 for a,b in pairs:
  if s.count(a)!=1:raise ValueError('anchor not unique: '+file)
  s=s.replace(a,b)
 f.write_text(s)
edit('monitor.mjs',[
("import {githubMeta,networkDeadline} from './network.mjs';", "import {githubMeta,networkDeadline} from './network.mjs';\nimport {fetchBatch,batchProjects} from './gateway-reference/batch-view.mjs';\nimport {validate as validateBatch} from './gateway-reference/cloud-batch.mjs';"),
("export function sourceName(value)","export const OBSBATCH='ap060_batch_observation', HISTORYBATCH='ap060_batch_history', RECEIPTSBATCH='ap060_batch_receipts';\nexport function sourceName(value)"),
("['AL504','AL514'].includes(value)","['AL504','AL514','ALBATCH'].includes(value)"),
("return sourceName(source)==='AL514'?{obs:OBS514,history:HISTORY514}:{obs:OBS,history:POLL_HISTORY};","source=sourceName(source);return source==='ALBATCH'?{obs:OBSBATCH,history:HISTORYBATCH}:source==='AL514'?{obs:OBS514,history:HISTORY514}:{obs:OBS,history:POLL_HISTORY};"),
('else if(o.snapshot.schema!==1','else if(source==="ALBATCH"){if(o.snapshot.schema!==2||o.snapshot.epoch!=="al514-batch-2"||!Array.isArray(o.snapshot.projects)||o.snapshot.projects.length!==3||!Number.isSafeInteger(o.snapshot.revision))throw Error("QUEUE_STATE_INVALID");}else if(o.snapshot.schema!==1'),
('if(source==="AL514"&&prior?.snapshot)await validate514(prior.snapshot);','if(source==="AL514"&&prior?.snapshot)await validate514(prior.snapshot);if(source==="ALBATCH"&&prior?.snapshot)await validateBatch(prior.snapshot);'),
('const q=source==="AL514"?await fetch514(prior?.snapshot??null,read):await fetchMulti(read);','const q=source==="ALBATCH"?await fetchBatch(prior?.snapshot??null,read):source==="AL514"?await fetch514(prior?.snapshot??null,read):await fetchMulti(read);'),
('snapshot=source==="AL514"?q:validateObservation(prior,q);','snapshot=source!=="AL504"?q:validateObservation(prior,q);'),
])
with (p/'monitor.mjs').open('a') as f:f.write('''\nexport async function batchView({observation,registry,config,monitor,net,now,receipts}){
 const c=normalizeConfig(config),on=enabled(monitor),o=checked(observation,'ALBATCH');networkDeadline(net,now,200,undefined);
 if(!checkRegistry(registry))throw Error('REGISTRY_INVALID');
 if(o?.snapshot)await validateBatch(o.snapshot);
 const fresh=on&&!c.paused&&!net?.pending&&!!o?.snapshot&&!o.error&&o.at<=now&&now-o.at<PERIOD;
 const projects=await batchProjects(o?.snapshot,{registry,config:c,fresh,receipts});
 return {source:'ALBATCH',scope:'ALBATCH_READ_ONLY',enabled:on,paused:c.paused,revision:o?.snapshot?.revision??null,checkedAt:o?.at??null,fresh,nextAt:Math.max(o?.next??0,net?.next??0),error:net?.pending?'NETWORK_RECONCILIATION_REQUIRED':o?.error??null,delayReason:net?.pending?'NETWORK_RECONCILIATION_REQUIRED':net?.next>now&&net.next>=(o?.next??0)?'SHARED_NETWORK_DEADLINE':o?.next>now?'POLL_INTERVAL':null,network:o?.meta??null,projects};
}
''')
edit('handoff-recovery.mjs',[("import {matchesIdentity} from './gateway-reference/delivery-identity.mjs';","import {matchesIdentity} from './gateway-reference/delivery-identity.mjs';\nimport {sameBatchIdentity} from './gateway-reference/batch-view.mjs';"),("matchesIdentity(receipt.identity,identity)","(identity?.epoch==='al514-batch-2'?sameBatchIdentity(receipt.identity,identity):matchesIdentity(receipt.identity,identity))")])
edit('worker.mjs',[
('loopView,RECEIPTS514}', 'loopView,RECEIPTS514,RECEIPTSBATCH,batchView}'),
("import {prepareHandoff} from './gateway-reference/delivery-identity.mjs';", "import {prepareHandoff} from './gateway-reference/delivery-identity.mjs';\nimport {prepareBatchHandoff,receiptKey} from './gateway-reference/batch-view.mjs';\nimport {validate as validateBatch} from './gateway-reference/cloud-batch.mjs';"),
("receipts:await get(RECEIPTS514)};return {...(source==='AL514'?await loopView(args):monitorView(args))", "receipts:await get(source==='ALBATCH'?RECEIPTSBATCH:RECEIPTS514)};return {...(source==='ALBATCH'?await batchView(args):source==='AL514'?await loopView(args):monitorView(args))"),
("if(await selectedSource()!=='AL514')throw Error('SOURCE_INVALID');\n const cfg=await config(),reg=await get(REG)||{},b=reg.autoLoop;\n if(!checkRegistry(reg)||!b||cfg.disabled.includes('autoLoop'))", "const source=await selectedSource(),batch=source==='ALBATCH';if(source!=='AL514'&&!batch)throw Error('SOURCE_INVALID');\n const alias=batch?m.identity?.project:'autoLoop',receiptStore=batch?RECEIPTSBATCH:RECEIPTS514;\n const cfg=await config(),reg=await get(REG)||{},b=reg[alias];\n if(!ALIASES.includes(alias)||!checkRegistry(reg)||!b||cfg.disabled.includes(alias))"),
("const o=checked(await get(sourceKeys('AL514').obs),'AL514');if(!o?.snapshot)throw Error('STALE_OBSERVATION');await validate514(o.snapshot);", "const o=checked(await get(sourceKeys(source).obs),source);if(!o?.snapshot)throw Error('STALE_OBSERVATION');await (batch?validateBatch(o.snapshot):validate514(o.snapshot));"),
("const receipts=await get(RECEIPTS514)??{};", "const receipts=await get(receiptStore)??{};"),
("const prior=receipts[String(m.identity?.round)];", "const key=batch?receiptKey(m.identity):String(m.identity?.round),prior=receipts[key];"),
("const handoff=prepareHandoff({preview:m.identity", "const handoff=await (batch?prepareBatchHandoff:prepareHandoff)({config:cfg,preview:m.identity"),
("receiptExists:!restore&&Object.hasOwn(receipts,String(m.identity?.round))", "receiptExists:!restore&&Object.hasOwn(receipts,key)"),
("if(!restore)await set(RECEIPTS514,{...receipts,[String(handoff.identity.round)]:previewReservation(handoff.identity,b,Date.now())});", "if(!restore)await set(receiptStore,{...receipts,[key]:previewReservation(handoff.identity,b,Date.now())});"),
])
edit('popup.html',[("<option value=\"AL514\">AL-514 · 3 раунда</option>","<option value=\"AL514\">AL-514 · 3 раунда</option><option value=\"ALBATCH\">AL-514 · 3 проекта (кандидат)</option>"),('<div id="handoffPanel" hidden>','<div id="handoffPanel" hidden><label id="handoffProjectLabel" hidden>Проект <select id="handoffProject"><option>autoLoop</option><option>demo-A</option><option>demo-B</option></select></label>'),('открыт привязанный тестовый чат autoLoop.','открыт привязанный тестовый чат выбранного проекта.')])
edit('popup.mjs',[
("function drawMonitor(){", "function selectedHandoff(m=state?.monitor){return m?.source==='ALBATCH'?m.projects?.find(p=>p.alias===$('handoffProject').value):{identity:m?.identity,reserved:m?.reserved,bound:m?.projects?.[0]?.bound};}\nfunction drawMonitor(){"),
("$('handoffPanel').hidden=source!=='AL514';\n const eligible=source==='AL514'&&m?.fresh&&m?.identity", "$('handoffPanel').hidden=!['AL514','ALBATCH'].includes(source);$('handoffProjectLabel').hidden=source!=='ALBATCH';$('handoffProject').disabled=busy;\n const h=selectedHandoff(m);\n const eligible=['AL514','ALBATCH'].includes(source)&&m?.fresh&&h?.identity"),
("JSON.stringify(m.identity)","JSON.stringify(h.identity)"),
("m.reserved?'Есть резерв.","h.reserved?'Есть резерв."),
("m.identity.round+' · Actions '+m.identity.run_id", "h.identity.round+' · Actions '+h.identity.run_id"),
("busy||!eligible||m.reserved||!m.projects?.[0]?.bound", "busy||!eligible||h?.reserved||!h?.bound"),
("$('restore').hidden=!m?.reserved||!!prepared;$('restore').disabled=busy||!eligible||!m?.reserved||!m.projects?.[0]?.bound", "$('restore').hidden=!h?.reserved||!!prepared;$('restore').disabled=busy||!eligible||!h?.reserved||!h?.bound"),
("$('handoffConsent').onchange=draw;", "$('handoffProject').onchange=()=>{prepared=null;$('handoffConsent').checked=false;draw();};$('handoffConsent').onchange=draw;"),
("identity:state?.monitor?.identity});\n$('restore')", "identity:selectedHandoff()?.identity});\n$('restore')"),
("confirmedNotSent:true,identity:state?.monitor?.identity", "confirmedNotSent:true,identity:selectedHandoff()?.identity"),
("changes.ap050_al514_receipts)","changes.ap050_al514_receipts||changes.ap060_batch_observation||changes.ap060_batch_history||changes.ap060_batch_receipts)"),
("scope:state?.monitor?.source==='AL514'?'AL514_READ_ONLY':'AL504_READ_ONLY'", "scope:state?.monitor?.scope??'READ_ONLY'"),
])

edit('monitor.mjs',[
("import {githubMeta,networkDeadline} from './network.mjs';","import {githubMeta,networkDeadline,reserveNetwork,dispatchNetwork,releaseBeforeDispatch} from './network.mjs';"),
("let budget={...net,next:nextAllowed(net,t,PERIOD),pending:true};await saveNet(budget);\n if(stopped()){await saveNet({...budget,pending:false});return null;}","let budget=reserveNetwork(net,t,PERIOD);await saveNet(budget);\n if(stopped()){await saveNet(releaseBeforeDispatch(budget));return null;}\n budget=dispatchNetwork(budget,now(),PERIOD);await saveNet(budget);\n if(stopped()){await saveNet(releaseBeforeDispatch(budget));return null;}"),
("if(!committed)await commit({...budget,next:nextAllowed(budget,started??t,PERIOD),pending:false});", "if(!committed)await commit({...releaseBeforeDispatch(budget),next:nextAllowed(budget,started??t,PERIOD)});"),
])
edit('worker.mjs',[
("import {githubMeta,networkDeadline} from './network.mjs';","import {githubMeta,networkDeadline,reserveNetwork,dispatchNetwork,releaseBeforeDispatch,recoverUndispatched} from './network.mjs';"),
("async function github(r){if(stopping)return;const start=Date.now(),net=await get(NET);", "async function reconcileUndispatched(){const n=recoverUndispatched(await get(NET),Date.now());if(n)await set(NET,n);}\nasync function github(r){if(stopping)return;await reconcileUndispatched();const start=Date.now(),net=await get(NET);"),
("await set(NET,{...net,next:nextAllowed(net,start,30000),pending:true});if(stopping){await set(NET,{...await get(NET),pending:false});put(r,'D02','SKIP','STOPPED');await persist(r);return;}let started=Date.now()", "let budget=reserveNetwork(net,start,30000);await set(NET,budget);if(stopping){await set(NET,releaseBeforeDispatch(budget));put(r,'D02','SKIP','STOPPED');await persist(r);return;}budget=dispatchNetwork(budget,Date.now(),30000);await set(NET,budget);if(stopping){await set(NET,releaseBeforeDispatch(budget));put(r,'D02','SKIP','STOPPED');await persist(r);return;}let started=Date.now()"),
("else if(current?.pending||!stopping)await set(NET,{...current,next:nextAllowed(current,Date.now(),30000),pending:false});", "else if(current?.pending)await set(NET,{...releaseBeforeDispatch(current),next:nextAllowed(current,Date.now(),30000)});else if(!stopping)await set(NET,{...current,next:nextAllowed(current,Date.now(),30000),pending:false});"),
("async function monitorAlarm(){\n if(!await monitorActive()", "async function monitorAlarm(){\n await reconcileUndispatched();\n if(!await monitorActive()"),
("if(!await monitorActive())return;\n  if((await get(NET))?.pending)","if(!await monitorActive())return;\n  await reconcileUndispatched();\n  if((await get(NET))?.pending)"),
])
edit('tests/monitor.test.mjs',[("if(writes===2){stopped=true;throw Error('INJECTED_STORAGE_FAILURE');}","if(writes===3){stopped=true;throw Error('INJECTED_STORAGE_FAILURE');}"),("if(!starts.length)t+=2000;","if(!starts.length&&x.phase==='RESERVED')t+=2000;")])
for rel,h in AFTER.items():
 if blob(p/rel)!=h:raise ValueError('bad output '+rel)
print(p)
