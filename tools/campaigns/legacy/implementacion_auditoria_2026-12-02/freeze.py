"""Freeze an exact commit, build its wheel offline and pin the qualification instruments."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json, os, subprocess
from pathlib import Path
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
p=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('label');parser.add_argument('--open',action='store_true')
args=parser.parse_args()
c=p/'candidate';build=p/'builds'/args.label;freeze=build/'freeze.json'
def git(*args):return subprocess.check_output(['git','-C',str(c),*args],text=True).strip()
def sha(f):return sha256(f.read_bytes()).hexdigest()
if args.open:
    if git('status','--porcelain'):
        raise SystemExit('candidate has uncommitted changes')
    commit=git('rev-parse','HEAD');hash_=snapshot(c)
    build.mkdir(parents=True,exist_ok=False)
    (build/'external').mkdir();(build/'dist').mkdir()
    git('worktree','add','--detach',str(build/'source'),commit)
    if snapshot(build/'source')!=hash_:raise SystemExit('frozen tree differs')
    files=['PLAN.json','decisiones_plan.json','planificacion/protocolo_16.json','planificacion/protocolos_27_28.json',
           'phase.py','installed_wheel.sh','evidence/calificacion/paired28.py','evidence/physical/verify_physical.py',
           'evidence/physical/probe.py','evidence/release/historical_archive/index.json','evidence/documentacion/p1/indice.json',
           'evidence/documentacion/p1/comparar.py','browser_check.py','check_readme.py','create_bundle_v3.py','kit_campanas.py','qualification_runs_v2.py','build_light.sh']
    if args.label.startswith('corregida') and int(args.label.removeprefix('corregida')) >= 11:
        files += ['planificacion/decision_grupos_c11.json', 'comprobar_regresiones_c10.py']
    atomic_json(freeze,dict(schema_version=1,created_at=datetime.now(timezone.utc).isoformat(),snapshot=hash_,commit=commit,
        scope='FMS-AUD-RELEASE',inputs={name:sha(p/name) for name in files},source=str((build/'source').relative_to(p))))
    print(json.dumps(dict(candidate=hash_,commit=commit,fixture_count=len(files))))
else:
    record=json.loads(freeze.read_bytes())
    if snapshot(build/'source')!=record['snapshot'] or any(sha(p/name)!=h for name,h in record['inputs'].items()):
        raise ValueError('qualification source or instrument no longer matches')
    wheels=list((build/'dist').glob('*.whl'))
    if len(wheels)!=1:raise ValueError('expected exactly one built wheel')
    py=build/'venv/bin/python'
    probe=subprocess.check_output([str(py),'-I','-m','fms.cli','snapshot'],cwd=build/'external',env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'})
    if json.loads(probe)['code_snapshot']!=record['snapshot']:raise ValueError('compiled wheel disagrees')
    atomic_json(build/'wheel.json',dict(snapshot=record['snapshot'],path=str(wheels[0].relative_to(p)),sha256=sha(wheels[0]),commit=record['commit']))
    print(json.dumps(dict(wheel=sha(wheels[0]),snapshot=record['snapshot'])))
