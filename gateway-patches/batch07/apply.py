"""BATCH-07: order-insensitive JSON history checks in browser only."""
from pathlib import Path
import hashlib
import shutil
import sys
ROOT=Path(__file__).resolve().parent
src=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve()
def blob(p):
 b=p.read_bytes();return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
before={'gateway-reference/cloud-batch.mjs':'b02974252739efaba68fe0eb230b68684f37cbaa','monitor.mjs':'5104e33c11f563c3b5b39172e047711ac26c9a7d','monitor-ui.mjs':'e6e4fe51f4c3b3f07e86d985c7310823fd44e6a0'}
after={'gateway-reference/cloud-batch.mjs':'b9d7c32d1034417fa465616f734d6ab794e1b8ba','monitor.mjs':'a9453289eae6cbe96dcbef5809ef1e9937778e9f','monitor-ui.mjs':'268adbaa85326cf4e620ee8f2eade283ab9e5b9b','tests/storage-order.test.mjs':'0cc95bcca8ae065915cd9e0c4d1a8ada666c0f8b'}
for rel,h in before.items():
 if blob(src/rel)!=h:raise ValueError('bad input '+rel)
if out.exists() or out.is_relative_to(src) or (src/'tests/storage-order.test.mjs').exists():raise ValueError('bad scope')
shutil.copytree(src,out)
def edit(rel,a,b):
 p=out/rel;s=p.read_text()
 if s.count(a)!=1:raise ValueError('anchor not unique '+rel)
 p.write_text(s.replace(a,b))
edit('gateway-reference/cloud-batch.mjs','const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b); // conservative ordering',"""// JSON object member order has no semantic meaning; Chrome storage can reorder keys.
// Arrays retain their order. Keep the existing hash serialization exactly unchanged.
function eq(a,b){
 if(a===b)return true;
 if(a===null||b===null||typeof a!=='object'||typeof b!=='object')return false;
 if(Array.isArray(a)||Array.isArray(b))return Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>eq(v,b[i]));
 const k=Object.keys(a);return k.length===Object.keys(b).length&&k.every(x=>Object.hasOwn(b,x)&&eq(a[x],b[x]));
}""")
edit('monitor.mjs',"error=meta?.http>=400?'HTTP_'+meta.http:'QUEUE_UNAVAILABLE_OR_INVALID';","error=meta?.http>=400?'HTTP_'+meta.http:source==='ALBATCH'&&meta?.http===200&&['BAD_LEDGER','BAD_PROJECT','BAD_SEQUENCE','BAD_CLAIM','BAD_RESULT','BAD_RECEIPT','UNEXPECTED_CLAIM','UNEXPECTED_RESULT','UNEXPECTED_RECEIPT','HISTORY_CHANGED','CONTROL_ROLLBACK','BAD_REVISION','BAD_BLOB'].includes(e?.message)?'QUEUE_VALIDATION_'+e.message:'QUEUE_UNAVAILABLE_OR_INVALID';")
edit('monitor-ui.mjs',"m.error==='HTTP_429'?'GitHub ограничил запросы (HTTP 429).':m.error?","m.error==='HTTP_429'?'GitHub ограничил запросы (HTTP 429).':m.error?.startsWith('QUEUE_VALIDATION_')?'GitHub ответил, но проверка очереди не пройдена ('+m.error.slice(17)+').':m.error?")
shutil.copyfile(ROOT/'storage-order.test.mjs',out/'tests/storage-order.test.mjs')
for rel,h in after.items():
 if blob(out/rel)!=h:raise ValueError('bad output '+rel)
print(out)
