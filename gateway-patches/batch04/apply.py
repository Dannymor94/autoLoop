"""Final UI/report/STOP hardening for exact BATCH-03 source. Internal only."""
from pathlib import Path
import hashlib, shutil, sys
src,out=map(lambda s:Path(s).resolve(),sys.argv[1:])
def blob(p):
 b=p.read_bytes();return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
BEFORE={'worker.mjs':'18fd0877a8f62fdb3dd8be6c05e14f15fd353892','popup.html':'cd2d8f5f2a63a08aafcd78052a37a3983d7ebeae','popup.mjs':'3ce49a8d23dce529549097c1e0ff2459d2faf950','tests/restart-worker.test.mjs':'30b857b9f50b4f3adca043703342966a8330e461','gateway-reference/batch-view.mjs':'d29e6d56f0e590009fcca25998f9b7158d84599c'}
for rel,h in BEFORE.items():
 if blob(src/rel)!=h:raise ValueError('bad input '+rel)
if out.exists() or out.is_relative_to(src):raise ValueError('unsafe output')
shutil.copytree(src,out,ignore=shutil.ignore_patterns('_audit_headful.py'))
def edit(rel,pairs):
 p=out/rel;s=p.read_text()
 for a,b in pairs:
  if s.count(a)!=1:raise ValueError('anchor not unique: '+rel+' '+a)
  s=s.replace(a,b)
 p.write_text(s)
edit('worker.mjs',[
 ("async function bind(alias,sameRoute=false){if(!ALIASES.includes(alias))throw Error('ALIAS_INVALID');", "async function bind(alias,sameRoute=false){if(!ALIASES.includes(alias))throw Error('ALIAS_INVALID');if(stopping||(await config()).paused)throw Error('STOPPED');"),
 ("stage='DOCUMENT_PROBE';const out=", "if(stopping||(await config()).paused)throw Error('STOPPED');stage='DOCUMENT_PROBE';const out="),
 ("documentId:out[0].documentId,url};if(sameRoute)","documentId:out[0].documentId,url};if(stopping||(await config()).paused)throw Error('STOPPED');if(sameRoute)"),
])
edit('gateway-reference/batch-view.mjs',[
 ("disabled,paused,state:paused?", "disabled,paused,centralStopped:!!q?.stopped,centralPaused:!!p?.paused,localPaused:config.paused,state:paused?"),
])
edit('popup.html',[
 ('<div id="queueProjects"></div>','<div id="queueProjects"></div><button id="exportBatch" disabled>Скачать общий отчёт по проектам</button>'),
 ('<button id="bindMain" disabled>','<button id="toggleMain" hidden disabled>Приостановить локально</button><button id="bindMain" disabled>'),
 ('<p id="handoffHint"','<button id="copyHandoff" hidden disabled>Скопировать сообщение</button><p id="handoffHint"'),
])
edit('popup.mjs',[
 ("node.textContent=`${p.alias} · ${p.state} · ACK ${p.acked}/${p.total} · ${p.bound?'привязка сохранена':'нет привязки'}`;", "node.textContent=`${p.alias} · ${p.state} · ACK ${p.acked}/${p.total} · ${p.bound?'привязка сохранена':'нет привязки'}${p.disabled?' · локальная пауза':''}${p.centralPaused?' · центральная пауза':''}${p.centralStopped?' · центральный STOP':''}`;"),
 ("const bound=!!h?.bound;", "$('exportBatch').disabled=busy||!m;$('toggleMain').hidden=source!=='ALBATCH';$('toggleMain').disabled=busy||!h||!!state?.config?.paused;$('toggleMain').textContent=h?.disabled?'Возобновить локально':'Приостановить локально';\n const bound=!!h?.bound;"),
 ("$('handoffText').hidden=!prepared;", "$('copyHandoff').hidden=!prepared;$('copyHandoff').disabled=busy||!eligible||!prepared||!$('handoffConsent').checked;$('handoffText').hidden=!prepared;"),
 ("$('bindMain').onclick=", "$('toggleMain').onclick=()=>request('TOGGLE',{alias:$('handoffProject').value});\n$('copyHandoff').onclick=async()=>{drawMonitor();if($('copyHandoff').disabled||!prepared)return;try{await navigator.clipboard.writeText(prepared.text);msg='Скопировано. Доставка не подтверждена; отправь самостоятельно в тот же тестовый чат.';}catch{msg='Копирование недоступно. Скопируй видимый текст вручную.';}draw();};\n$('bindMain').onclick="),
 ("$('exportPollHistory').onclick=", "$('exportBatch').onclick=()=>{const m=state?.monitor;if(!m)return;download({id:'batch-summary-'+Date.now(),version:VERSION,scope:m.scope,revision:m.revision,checkedAt:m.checkedAt,fresh:m.fresh,enabled:m.enabled,paused:m.paused,error:m.error,nextAt:m.nextAt,projects:(m.projects||[]).map(p=>({alias:p.alias,state:p.state,acked:p.acked,total:p.total,bound:p.bound,disabled:p.disabled,centralPaused:p.centralPaused,centralStopped:p.centralStopped,reserved:p.reserved,identity:p.identity??null})),entries:m.history||[],diagnostics:Object.fromEntries(Object.entries(state?.report?.results||{}).map(([k,v])=>[k,v.status]))});};\n$('exportPollHistory').onclick="),
])
edit('tests/restart-worker.test.mjs',[
 ("await req('STOP');assert.equal((await bind()).error,'STOPPED');", "await req('STOP');const probesBeforeStop=probes;assert.equal((await req('BIND',{alias:'autoLoop',consent:true})).error,'STOPPED');assert.equal(probes,probesBeforeStop);assert.equal((await bind()).error,'STOPPED');"),
])
AFTER={'worker.mjs': 'ab373a68066973093db474825bddd32646acd51c', 'popup.html': 'd6cf9886944ce45d4dd47fcfb3b70b380199b525', 'popup.mjs': '84d14d079384ac80f20d4b201b602dca914c9417', 'tests/restart-worker.test.mjs': 'a9f734d2ca640928827ac276946b96a28c9299b9', 'gateway-reference/batch-view.mjs': '64f64e0c7ce74d1aeaecb70ee680e2589c763b0b'}
for rel,h in AFTER.items():
 if blob(out/rel)!=h:raise ValueError('bad output '+rel)
print(out)
