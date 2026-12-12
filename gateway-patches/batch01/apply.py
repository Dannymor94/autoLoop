"""Reproduce the internal BATCH-01 candidate from the exact v0.5.0 ZIP. Not a release."""
import hashlib
from pathlib import Path
import shutil
import sys
import zipfile

BASE = '3c06525552a77938e967b5ec7028362b8bbe649a2c254d7833a0159b7ee89642'
ROOT = Path(__file__).resolve().parent


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def edit(path, old_sha, new_sha, replacements):
    data = path.read_bytes()
    if blob(data) != old_sha:
        raise ValueError(f'wrong input: {path.name}')
    s = data.decode('utf-8')
    for old, new in replacements:
        if s.count(old) != 1:
            raise ValueError(f'anchor not unique: {path.name}')
        s = s.replace(old, new)
    data = s.encode('utf-8')
    if blob(data) != new_sha:
        raise ValueError(f'wrong output: {path.name}')
    path.write_bytes(data)


def apply(archive, out):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != BASE:
        raise ValueError('baseline SHA256 mismatch')
    if out.exists():
        raise ValueError('output directory must not exist')
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            target = (out / name).resolve()
            if not target.is_relative_to(out.resolve()):
                raise ValueError('unsafe archive path')
        z.extractall(out)
    # The archive has an explicit package folder; locate one exact manifest.
    candidates = list(out.rglob('manifest.json'))
    if len(candidates) != 1:
        raise ValueError('ambiguous extension root')
    p = candidates[0].parent
    edit(p/'worker.mjs','302dc78162fb9f4e53adbe10bff559912e385bd1','7ce69620c09ec47f4cae2334aa50ee916140da11',[
        ("import {prepareHandoff} from './gateway-reference/delivery-identity.mjs';", "import {prepareHandoff} from './gateway-reference/delivery-identity.mjs';\nimport {reconcilePreview,previewReservation} from './handoff-recovery.mjs';"),
        ('async function prepareCallback(m){','async function prepareCallback(m,restore=false){'),
        ('const handoff=prepareHandoff({preview:m.identity', 'const prior=receipts[String(m.identity?.round)];\n if(restore)reconcilePreview({receipt:prior,identity:m.identity,binding:b,confirmedNotSent:m.confirmedNotSent});\n const handoff=prepareHandoff({preview:m.identity'),
        ('receiptExists:Object.hasOwn(receipts,String(m.identity?.round))','receiptExists:!restore&&Object.hasOwn(receipts,String(m.identity?.round))'),
        ("await set(RECEIPTS514,{...receipts,[String(handoff.identity.round)]:{identity:handoff.identity,state:'PREPARED_NOT_SENT',at:Date.now()}});", 'if(!restore)await set(RECEIPTS514,{...receipts,[String(handoff.identity.round)]:previewReservation(handoff.identity,b,Date.now())});'),
        ("else if(m.type==='PREPARE_CALLBACK'){const handoff=await prepareCallback(m);", "else if(['PREPARE_CALLBACK','RESTORE_CALLBACK'].includes(m.type)){const handoff=await prepareCallback(m,m.type==='RESTORE_CALLBACK');"),
    ])
    edit(p/'popup.mjs','24a9a1545e3552b517926f8657260eb43f7418d4','c712e79518071b2c2068e9db0ae03168bd977a8f',[
        ("m.reserved?'Результат уже зарезервирован. Нужна сверка; повтор не разрешён.'", "m.reserved?'Есть резерв. Если сообщение уже отправлено или ты не уверен — нужна сверка.'"),
        ("$('handoffText').hidden=!prepared;", "$('restore').hidden=!m?.reserved||!!prepared;$('restore').disabled=busy||!eligible||!m?.reserved||!m.projects?.[0]?.bound||!$('handoffConsent').checked;\n $('handoffText').hidden=!prepared;"),
        ("$('monitorOn').onclick", "$('restore').onclick=()=>{if(confirm('Подтверждаешь, что сообщение этого раунда точно НЕ отправлено? Если не уверен — нажми Отмена.'))void request('RESTORE_CALLBACK',{consent:$('handoffConsent').checked,confirmedNotSent:true,identity:state?.monitor?.identity});};\n$('monitorOn').onclick"),
    ])
    edit(p/'popup.html','cd2bbf35e439b62110b9adb0ccc4787d1450fe7d','1ce9463ed53f8d2aebd9a00355158c1af028bc18',[
        ('<textarea id="handoffText"','<button id="restore" hidden disabled>Восстановить неотправленное сообщение</button><textarea id="handoffText"'),
    ])
    a="assert.equal((await prepare()).error,'RECONCILE_REQUIRED');"
    b=a+"const receipt=clone(db[RECEIPTS514]);const restore=(extra={})=>req('RESTORE_CALLBACK',{consent:true,confirmedNotSent:true,identity,...extra});assert.equal((await restore({confirmedNotSent:false})).error,'OWNER_CONFIRMATION_REQUIRED');activeId=2;assert.equal((await restore()).error,'TAB_CHANGED');activeId=1;doc='wrong';assert.equal((await restore()).error,'DOCUMENT_CHANGED');doc='doc1';assert.equal((await restore({identity:{...identity,run_attempt:2}})).error,'RECONCILE_REQUIRED');const recovered=await restore();assert.ok(recovered.ok,JSON.stringify(recovered));assert.deepEqual(recovered.handoff,result.handoff);assert.deepEqual(db[RECEIPTS514],receipt);"
    edit(p/'tests/al514-integration.test.mjs','7a632e0842f06362b62ea2d16d98c78738e60c9b','8b0141beb695bf07947951394d6acb9bbe0297d7',[(a,b)])
    for rel, sha in [('handoff-recovery.mjs','4af753a943475cf395d7452270647efd58d73450'),('tests/handoff-recovery.test.mjs','262d288f0f3c1cf65ef364d8c8dd20a4b55f34e0')]:
        if blob((ROOT/rel).read_bytes()) != sha or (p/rel).exists():
            raise ValueError(f'patch source mismatch: {rel}')
        shutil.copyfile(ROOT/rel,p/rel)
    print(p)


if __name__ == '__main__':
    apply(Path(sys.argv[1]),Path(sys.argv[2]))
