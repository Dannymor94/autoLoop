"""BATCH-05: keep STOP available in compact popup; translate project status. No permissions changes."""
from pathlib import Path
import hashlib
import shutil
import sys
src=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve()
def blob(p):
 b=p.read_bytes();return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
before={'popup.html':'d6cf9886944ce45d4dd47fcfb3b70b380199b525','popup.css':'23f97d5cf29035ed7b9207d034265176e26724d8','popup.mjs':'84d14d079384ac80f20d4b201b602dca914c9417'}
after={'popup.html':'efcbacec00a2dd4cf9e7cb5b24f5646249103fc2','popup.css':'c95b2ce9aadabe9ed5d75a05c05a511b73ae1b42','popup.mjs':'7b2dae465b17ec4eb15b9e27cb2d29ba114294df'}
for p,h in before.items():
 if blob(src/p)!=h:raise ValueError('bad input '+p)
if out.exists() or out.is_relative_to(src):raise ValueError('unsafe output')
shutil.copytree(src,out)
def edit(rel,pairs,append=''):
 p=out/rel;s=p.read_text()
 for a,b in pairs:
  if s.count(a)!=1:raise ValueError('anchor not unique: '+rel)
  s=s.replace(a,b)
 p.write_text(s+append)
edit('popup.html',[('<div class="row"><button id="cancel">STOP · все функции</button><button id="resume">Возобновить</button></div>',''),('</header><section class="panel">','</header><div class="row stop-bar"><button id="cancel">STOP · все функции</button><button id="resume">Возобновить</button></div><section class="panel">')])
edit('popup.css',[],'\n.stop-bar{position:sticky;top:0;z-index:5;padding:6px 0;background:Canvas}.stop-bar #cancel{background:#a71924;color:#fff;border-color:#a71924}.stop-bar #cancel:focus-visible{outline:2px solid #b91c1c;outline-offset:2px}\n')
edit('popup.mjs',[('function drawMonitor(){','const projectStateText=s=>({WAITING:"Ожидание",READY:"Готов к выполнению",CLAIMED:"В работе",RESULT:"Результат готов",ACKED:"Принято",DISABLED:"Отключён",PAUSED:"Приостановлен",UNVERIFIED:"Нет актуальных данных",STOPPED:"Остановлен"}[s]||s);\nfunction drawMonitor(){'),('${p.alias} · ${p.state} · ACK ${p.acked}/${p.total}','${p.alias} · ${projectStateText(p.state)} · принято ${p.acked}/${p.total}')])
for p,h in after.items():
 if blob(out/p)!=h:raise ValueError('bad output '+p)
print(out)
