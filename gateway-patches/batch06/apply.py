"""BATCH-06: local status/freshness presentation and shared monitor budget.
Patch has exact prior/output Git blob pins and text slice guards. No queue writes.
"""
from pathlib import Path
import hashlib
import json
import shutil
import sys
ROOT=Path(__file__).resolve().parent
src=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
raw=(ROOT/'patch.json').read_bytes()
if blob(raw)!='2f5a5a1208d1722570bce35b9990b122ccf10f58':raise ValueError('bad patch')
patch=json.loads(raw)
expected={'popup.mjs','worker.mjs','monitor-ui.mjs','tests/monitor-ui.test.mjs','tests/worker.test.mjs'}
if set(patch)!=expected or out.exists() or out.is_relative_to(src):raise ValueError('bad scope')
for rel,record in patch.items():
 p=src/rel
 if record['before'] is None:
  if p.exists():raise ValueError('unexpected input '+rel)
 elif blob(p.read_bytes())!=record['before']:raise ValueError('bad input '+rel)
shutil.copytree(src,out)
for rel,record in patch.items():
 p=out/rel;original=p.read_text(encoding='utf-8') if p.exists() else ''
 cursor=0;parts=[]
 for start,end,old,new in record['edits']:
  if not cursor<=start<=end<=len(original) or original[start:end]!=old:raise ValueError('bad edit '+rel)
  parts.extend([original[cursor:start],new]);cursor=end
 parts.append(original[cursor:])
 data=''.join(parts).encode('utf-8')
 if blob(data)!=record['after']:raise ValueError('bad output '+rel)
 p.write_bytes(data)
print(out)
