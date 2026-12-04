"""Activate the verified local environment and keep its predecessor by atomic exchange."""
import argparse
import ctypes
from datetime import datetime,timezone
import fcntl
from hashlib import sha256
import json,os,subprocess
from pathlib import Path
from fms.orchestration.state import atomic_json
p=Path(__file__).resolve().parent;root=p.parents[1]
def read(path):return json.loads(path.read_bytes())
def require(ok,why):
    if not ok:raise ValueError(why)
def exchange(a,b):
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.renameat2(-100,os.fsencode(a),-100,os.fsencode(b),2):
        raise OSError(ctypes.get_errno(),'could not exchange environments')
    for folder in {a.parent,b.parent}:
        fd=os.open(folder,os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
def probe(executable,version):
    environment={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','VIRTUAL_ENV')}
    output=subprocess.check_output([executable,'-I','-c',
        'import json, fms, sys, ortools; from fms.orchestration.snapshot import build_snapshot; print(json.dumps(dict(code=build_snapshot(),module=fms.__file__,prefix=sys.prefix,ortools=ortools.__version__)))'],
        cwd=p,env=environment,text=True)
    result=json.loads(output);require(result['code']==version and result['ortools']=='9.15.6755','installed release identity mismatch')
    return result
def main():
    a=argparse.ArgumentParser();a.add_argument('label');a.add_argument('gate',type=Path);a.add_argument('gate_sha256');args=a.parse_args()
    version=read(p/'builds'/args.label/'freeze.json')['snapshot']
    wheel=read(p/'builds'/args.label/'wheel.json');gate=read(args.gate)
    require(sha256(args.gate.read_bytes()).hexdigest()==args.gate_sha256 and gate['candidate']==version,'release gate mismatch')
    evaluation=p/('global_eval_'+args.label)
    require(read(evaluation/'artifacts/global/final_verdict.json')==dict(schema_version='1',completed=True,snapshot=version,unmet=[]),'global acceptance incomplete')
    home=root/'.venv';approved=root/'.venv-review'
    require(approved.is_dir() and approved.samefile(evaluation/'.venv-review'),'promoted environment missing')
    keep=p/'environments';keep.mkdir(mode=0o700,exist_ok=True)
    baseline=keep/'baseline.json';original=keep/'original-venv'
    require(baseline.is_file(),'baseline environment identity missing')
    initial=read(baseline)
    with (keep/'activate.lock').open('a+') as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        probe(approved/'bin/python',version)
        already=home.is_symlink() and home.samefile(approved)
        if not already:
            require(not home.is_symlink() and home.stat().st_ino==initial['inode'] and home.stat().st_dev==initial['device'],'ordinary environment changed')
            if not original.is_symlink():
                require(not original.exists(),'backup location occupied')
                original.symlink_to(approved)
            require(original.samefile(approved),'activation marker differs')
            exchange(home,original)
        try:
            require(not original.is_symlink() and original.stat().st_ino==initial['inode'],'predecessor not preserved')
            actual=probe(home/'bin/python',version)
        except Exception:
            if not already:exchange(home,original)
            raise
        report=dict(verified_at=datetime.now(timezone.utc).isoformat(),verified=True,release_sha256=wheel['sha256'],snapshot=version,
                    entry=str(home/'bin/fms'),previous=str(original.relative_to(p)),previous_inode=original.stat().st_ino,installed=actual)
        atomic_json(keep/'active.json',report)
        print(json.dumps(report))
if __name__=='__main__':main()
