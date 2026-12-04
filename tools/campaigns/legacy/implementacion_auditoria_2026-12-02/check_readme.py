"""Execute the operator's example verbatim in an isolated data directory."""
from pathlib import Path
import argparse, hashlib, json, os, shutil, subprocess
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('source',type=Path);parser.add_argument('environment',type=Path);parser.add_argument('work',type=Path)
args=parser.parse_args()
source,environment,work=(p.resolve() for p in (args.source,args.environment,args.work))
readme=(source/'README.md').read_text()
shell=readme.split('### Ejecutar un ejemplo',1)[1].split('```bash\n',1)[1].split('\n```',1)[0]
work.mkdir(parents=True,exist_ok=False)
data=work/'data';data.mkdir()
shutil.copytree(source/'instances',data/'instances')
(data/'.venv').symlink_to(environment,target_is_directory=True)
tmp=work/'outputs';tmp.mkdir()
env=dict(os.environ,TMPDIR=str(tmp),PYTHONDONTWRITEBYTECODE='1');env.pop('PYTHONPATH',None)
with (work/'commands.log').open('xb') as out:
    proc=subprocess.run(['bash','-eu','-o','pipefail','-c',shell],cwd=data,env=env,stdout=out,stderr=subprocess.STDOUT)
if proc.returncode:
    raise SystemExit(proc.returncode)
folder=next(tmp.glob('tmp.*/procesamiento')).parent
def read(path):return json.loads((folder/path).read_bytes())
plan1=read('procesamiento/plan.json'); plan2=read('espacial/plan.json')
one,two=read('control/perturbation_bundle.json'),read('reanudado/perturbation_bundle.json')
if (plan1['objective']!=5 or (plan2['objective'],plan2['movement_objective'])!=(12,4)
        or one['plan']['actions']!=two['plan']['actions'] or one['plan']['trajectories']!=two['plan']['trajectories']):
    raise ValueError('documented usage differed from the expected physical outcome')
print(json.dumps(dict(shell_sha256=hashlib.sha256(shell.encode()).hexdigest(),package_snapshot=plan1['code_snapshot'],
                      processing=5,spatial=[12,4],physical_resume_equal=True,exit_code=proc.returncode),indent=2))
