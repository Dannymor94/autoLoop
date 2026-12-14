"""Apply explicit same-chat restart recovery to exact BATCH-02 source. Internal only."""
from pathlib import Path
import hashlib
import shutil
import sys

ROOT=Path(__file__).resolve().parent
src=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve()
def blob(f):
 data=f.read_bytes();return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
BEFORE={'worker.mjs':'a13cb32a03a9c35dc6a4de8f783745f0b4d4225c','handoff-recovery.mjs':'b35c7de398a25253a4abde573e07c3317782d001','popup.html':'b7f74e8e24568e0e0fa3d1a3e9662e705b328e17','popup.mjs':'637a1d6203e86ba5362bbad7daa12b665208042c','tests/handoff-recovery.test.mjs':'262d288f0f3c1cf65ef364d8c8dd20a4b55f34e0'}
for rel,h in BEFORE.items():
 if blob(src/rel)!=h:raise ValueError('bad input '+rel)
if out.exists() or out.is_relative_to(src):raise ValueError('unsafe output')
shutil.copytree(src,out)
for rel in ['route-recovery.mjs','tests/restart-worker.test.mjs']:
 if (out/rel).exists():raise ValueError('already exists '+rel)
 shutil.copyfile(ROOT/rel,out/rel)
def edit(rel,pairs):
 p=out/rel;s=p.read_text()
 for a,b in pairs:
  if s.count(a)!=1:raise ValueError('anchor not unique: '+rel+' '+a)
  s=s.replace(a,b)
 p.write_text(s)
edit('worker.mjs',[
 ("import {reconcilePreview,previewReservation} from './handoff-recovery.mjs';","import {reconcilePreview,previewReservation} from './handoff-recovery.mjs';\nimport {verifySavedRoute} from './route-recovery.mjs';"),
 ("async function bind(alias){","async function bind(alias,sameRoute=false){"),
 ("stage='DOCUMENT_PROBE';const out=","const saved=await get(REG)||{};if(sameRoute){if(stopping||(await config()).paused)throw Error('STOPPED');verifySavedRoute({previous:saved[alias],target:{tabId:t.id,windowId:t.windowId,documentId:'probe-pending',url},consent:true});}stage='DOCUMENT_PROBE';const out="),
 ("stage='REGISTRY_WRITE';await set(REG,addBinding(await get(REG)||{},alias,{tabId:t.id,windowId:t.windowId,documentId:out[0].documentId,url}));","stage='REGISTRY_WRITE';const reg=await get(REG)||{},target={tabId:t.id,windowId:t.windowId,documentId:out[0].documentId,url};if(sameRoute){if(stopping||(await config()).paused)throw Error('STOPPED');if(JSON.stringify(reg[alias])!==JSON.stringify(saved[alias]))throw Error('SAVED_CHAT_CHANGED');verifySavedRoute({previous:reg[alias],target,consent:true});}await set(REG,addBinding(reg,alias,target));"),
 ("confirmedNotSent:m.confirmedNotSent});","confirmedNotSent:m.confirmedNotSent,confirmedSameChat:m.confirmedSameChat});"),
 ("['BIND','REMOVE','TOGGLE'].includes(m.type)","['BIND','REBIND','REMOVE','TOGGLE'].includes(m.type)"),
 ("if(m.type==='BIND'){if(m.consent!==true)throw Error('CONSENT_REQUIRED');await bind(m.alias);}","if(m.type==='BIND'||m.type==='REBIND'){if(m.consent!==true)throw Error('CONSENT_REQUIRED');await bind(m.alias,m.type==='REBIND');}"),
])
edit('handoff-recovery.mjs',[
 ("import {sameBatchIdentity} from './gateway-reference/batch-view.mjs';","import {sameBatchIdentity} from './gateway-reference/batch-view.mjs';\nimport {verifyRestoreBinding} from './route-recovery.mjs';"),
 ("{receipt,identity,binding,confirmedNotSent}","{receipt,identity,binding,confirmedNotSent,confirmedSameChat=false}"),
 ("require(receipt.binding&&Object.keys(receipt.binding).length===4&&Object.entries(routeIdentity(binding)).every(([k,v])=>receipt.binding[k]===v),'RECONCILE_REQUIRED');","require(receipt.binding&&Object.keys(receipt.binding).length===4,'RECONCILE_REQUIRED');verifyRestoreBinding({previous:receipt.binding,target:routeIdentity(binding),confirmedSameChat});"),
])
edit('tests/handoff-recovery.test.mjs',[("['new document',{binding:{...binding,documentId:'new'}},'RECONCILE_REQUIRED']","['new document',{binding:{...binding,documentId:'new'}},'REBIND_CONFIRMATION_REQUIRED']")])
edit('popup.html',[("<button id=\"prepare\"","<button id=\"bindMain\" disabled>Привязать чат / восстановить привязку</button><button id=\"prepare\"")])
edit('popup.mjs',[
 ("function draw(){$('mainError').hidden=!msg;$('mainError').textContent=msg;","const errorText=s=>({SAVED_CHAT_CHANGED:'Открой тот же сохранённый чат; другой чат не подходит.',TAB_CHANGED:'Вкладка изменилась. Открой сохранённый чат и восстанови привязку.',DOCUMENT_CHANGED:'Документ изменился. Восстанови привязку в том же чате.',TAB_CLOSED:'Старая вкладка закрыта. Открой сохранённый чат и восстанови привязку.',TAB_PERMISSION_UNAVAILABLE:'Открой нужный чат и нажми восстановление привязки.',REBIND_CONFIRMATION_REQUIRED:'Подтверди, что это тот же чат и сообщение не отправлялось.',NETWORK_RECONCILIATION_REQUIRED:'Сетевой запрос мог быть отправлен; повтор заблокирован до сверки.',RECONCILE_REQUIRED:'Нужна сверка сохранённого резерва. Не повторяй отправку.'}[s]||s);\nfunction draw(){$('mainError').hidden=!msg;$('mainError').textContent=errorText(msg);"),
 ("const h=selectedHandoff(m);","const h=selectedHandoff(m);\n const bound=!!h?.bound;$('bindMain').textContent=bound?'Восстановить привязку того же чата':'Привязать тестовый чат';$('bindMain').disabled=busy||!state?.config||state.config.paused||state?.report?.phase==='RUNNING'&&state?.compatibility==='CURRENT'||!$('handoffConsent').checked;"),
 ("$('handoffStatus').textContent=msg||","$('handoffStatus').textContent=errorText(msg)||"),
 ("$('restore').onclick=()=>{if(confirm('Подтверждаешь, что сообщение этого раунда точно НЕ отправлено? Если не уверен — нажми Отмена.'))void request('RESTORE_CALLBACK',{consent:$('handoffConsent').checked,confirmedNotSent:true,identity:selectedHandoff()?.identity});};","$('bindMain').onclick=()=>{const alias=state?.monitor?.source==='ALBATCH'?$('handoffProject').value:'autoLoop';void request(selectedHandoff()?.bound?'REBIND':'BIND',{alias,consent:$('handoffConsent').checked});};\n$('restore').onclick=()=>{if(confirm('Подтверждаешь: открыт тот же сохранённый чат и сообщение этого раунда точно НЕ отправлено? Если не уверен — нажми Отмена.'))void request('RESTORE_CALLBACK',{consent:$('handoffConsent').checked,confirmedNotSent:true,confirmedSameChat:true,identity:selectedHandoff()?.identity});};"),
])
AFTER={"worker.mjs":"18fd0877a8f62fdb3dd8be6c05e14f15fd353892","handoff-recovery.mjs":"46d243c7a50b6c82cbbca167d754388a30d0aecc","popup.html":"cd2d8f5f2a63a08aafcd78052a37a3983d7ebeae","popup.mjs":"3ce49a8d23dce529549097c1e0ff2459d2faf950","tests/handoff-recovery.test.mjs":"38e6ec67174de3ba4fd5687a75d39ec725b6794b","tests/restart-worker.test.mjs":"30b857b9f50b4f3adca043703342966a8330e461","route-recovery.mjs":"0348de8a356b335c4af379e4ce4632fc81450d97"}
for rel,h in AFTER.items():
 if blob(out/rel)!=h:raise ValueError('bad output '+rel)
print(out)
