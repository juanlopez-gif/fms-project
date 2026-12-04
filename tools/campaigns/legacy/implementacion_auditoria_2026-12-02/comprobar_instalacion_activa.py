"""Exercise the project's ordinary CLI after promotion with authenticated, durable public evidence."""
from datetime import datetime, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

phase = Path(__file__).resolve().parent
project = phase.parents[1]
build = phase / 'builds' / sys.argv[1]
read = lambda path: json.loads(path.read_bytes())
release = read(build / 'wheel.json')
active = read(phase / 'environments/active.json')
version = release['snapshot']
if not active['verified'] or active['snapshot'] != version or active['release_sha256'] != release['sha256']:
    raise SystemExit('active environment has different release identity')
path = project / '.venv/bin/fms'
env = {k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','VIRTUAL_ENV')}
env['FMS_SOLVER_LEDGERS'] = json.dumps([str(phase / 'ledger.json')])
out = phase / 'postintegracion'
out.mkdir(mode=0o700,exist_ok=True)
attempt = Path(tempfile.mkdtemp(dir=out,prefix='intento-'))
def cli(label, cwd, *args):
    answer = subprocess.run([str(path),*map(str,args)],cwd=cwd,env=env,capture_output=True)
    (attempt/(label+'.json')).write_bytes(answer.stdout)
    (attempt/(label+'.stderr')).write_bytes(answer.stderr)
    answer.check_returncode()
    return json.loads(answer.stdout)
def expect(ok, why):
    if not ok:raise RuntimeError(why)
status = cli('estado',project,'status')
acceptance = cli('aceptacion',project,'acceptance','--out',attempt/'aceptacion')
expect(status['status']=='completed' and len(status['phases'])==11 and set(status['phases'].values())=={'accepted'},'phase verdict changed')
expect(acceptance == read(attempt/'aceptacion/acceptance.json')
    and all(acceptance[k]==status['current_acceptance'][k] for k in ('completed','unmet','snapshot'))
    and acceptance['completed'] and not acceptance['unmet'] and acceptance['snapshot']==version,'acceptance inconsistency')
empty = attempt/'datos_vacios'
empty.mkdir()
identity = cli('identidad',empty,'snapshot')
expect(identity['code_snapshot']==version,'project CLI uses another wheel')
instance = project / 'instances/tiny/p1_alternatives.yaml'
plan = cli('procesamiento',empty,'solve','--profile','processing','--instance',instance,'--out',attempt/'plan')
verified = cli('verificacion',empty,'verify','--instance',instance,'--plan',attempt/'plan/plan.json')
expect(plan['code_snapshot']==version and plan['status']=='OPTIMAL' and plan['objective']==5 and verified['valid'],'processing control failed')
solved = cli('espacial',empty,'solve','--profile','spatial-reference','--instance',project/'instances/tiny/p6_joint.json','--out',attempt/'espacial')
physical = cli('replay',empty,'spatial-replay','--instance',project/'instances/tiny/p6_joint.json','--plan',attempt/'espacial/plan.json','--out',attempt/'replay')
expect(solved['code_snapshot']==version and (solved['objective'],solved['movement_objective'])==(12,4) and physical['executable'],'physical control failed')
files = {}
for f in sorted(attempt.rglob('*')):
    if f.is_file():
        with f.open('rb') as stream:files[str(f.relative_to(attempt))] = file_digest(stream,'sha256').hexdigest()
summary = dict(snapshot=version,release_sha256=release['sha256'],hora=datetime.now(timezone.utc).isoformat(),directorio=str(attempt.relative_to(phase)),phases=status['phases'],processing=5,spatial=[12,4],physical_replay=True,completed=True,unmet=acceptance['unmet'],archivos=files)
from fms.orchestration.state import atomic_json
atomic_json(out/'verificacion.json',summary)
print(json.dumps({k:v for k,v in summary.items() if k!='archivos'},ensure_ascii=False))
