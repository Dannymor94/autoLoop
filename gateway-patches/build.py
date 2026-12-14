"""Rebuild one internal Gateway candidate from the immutable baseline ZIP.
No network, no deployment, no browser/queue writes. Python 3.10+ and Node 22.
Usage: python3 gateway-patches/build.py BASELINE.zip NEW_OUTPUT_DIR
"""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parent
BASELINE='3c06525552a77938e967b5ec7028362b8bbe649a2c254d7833a0159b7ee89642'


def main():
    if len(sys.argv)!=3: raise ValueError('usage: build.py BASELINE.zip NEW_OUTPUT_DIR')
    archive,out=map(lambda s:Path(s).resolve(),sys.argv[1:])
    if out.exists():raise ValueError('output already exists')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=BASELINE:raise ValueError('wrong baseline SHA256')
    if not shutil.which('node'):raise ValueError('Node 22 required')
    if not subprocess.check_output(['node','--version'],text=True).strip().startswith('v22.'):
        raise ValueError('Node 22 required')
    with tempfile.TemporaryDirectory(prefix='al514-build-') as name:
        tmp=Path(name)
        for args in [
            [ROOT/'batch01/apply.py',archive,tmp/'b01'],
            [ROOT/'batch02/apply.py',tmp/'b01',tmp/'b02',ROOT.parent/'coordinator/cloud-batch.mjs'],
            [ROOT/'batch03/apply.py',tmp/'b02',tmp/'b03'],
            [ROOT/'batch04/apply.py',tmp/'b03',tmp/'b04'],
            [ROOT/'batch05/apply.py',tmp/'b04',tmp/'b05'],
            [ROOT/'batch06/apply.py',tmp/'b05',tmp/'b06'],
            [ROOT/'batch07/apply.py',tmp/'b06',tmp/'b07'],
        ]:
            subprocess.run([sys.executable,*map(str,args)],check=True)
        tree=tmp/'b07'
        files=sorted(tree.glob('tests/*.test.mjs'))
        if not files:raise ValueError('missing tests')
        result=subprocess.run(['node','--test',*map(str,files)],cwd=tree,check=True,capture_output=True,text=True)
        out.mkdir(parents=True,exist_ok=False)
        (out/'TEST-RESULTS.txt').write_text(result.stdout)
        # Exclude old baseline diagnostic logs; keep source/docs and tests in internal ZIP.
        excluded={'TEST-RESULTS.txt','BROWSER-STATUS.txt'}
        dest=out/'Gateway-internal-candidate.zip'
        with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for f in sorted(tree.rglob('*')):
                if not f.is_file() or f.name in excluded or '__pycache__' in f.parts:continue
                info=zipfile.ZipInfo(f.relative_to(tree).as_posix(),(2026,1,1,0,0,0))
                info.compress_type=zipfile.ZIP_DEFLATED
                info.external_attr=0o100644<<16
                z.writestr(info,f.read_bytes(),compresslevel=9)
        with zipfile.ZipFile(dest) as z:
            if z.testzip() is not None:raise ValueError('ZIP_INVALID')
        digest=hashlib.sha256(dest.read_bytes()).hexdigest()
        (out/'SHA256SUMS').write_text(f'{digest}  {dest.name}\n')
        print(result.stdout.splitlines()[-8:])
        print(digest,dest.name)


if __name__=='__main__':main()
