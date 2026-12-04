"""Continue each release benchmark's best cold plan under a separate cap."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from fms.orchestration.state import atomic_json

BASE = Path(__file__).absolute().parent
ROOT = BASE.parents[1]
WORK = BASE/'worktree'


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id',required=True)
    args = parser.parse_args()
    assert args.run_id.isalnum()
    checkpoint = read(BASE/'checkpoint.json')
    gate = read(BASE/f'{args.run_id}_engineering.json')
    assert gate['snapshot']==checkpoint['candidate_snapshot']
    driver = ROOT/'.venv-p10-final3/bin/python'
    child = BASE/checkpoint['installation']/'bin/python'
    out = WORK/'artifacts'/f'warm_{args.run_id}'
    out.mkdir(parents=True,exist_ok=True)
    evidence = []
    for name,preset in gate['best_parallel'].items():
        case = (BASE/preset['published_result']).parent
        label = f'{args.run_id}_warm_{name}'
        target = out/name
        path = BASE/'receipts'/f'{label}.json'
        if not path.exists():
            argv = [str(driver),str(BASE/'run_check.py'),'--session','/root','--lane','quality_and_bounds',
                    '--timeout','180','--receipt',label,'--','env','-u','PYTHONPATH',str(child),
                    str(BASE/'run_warm_continuation.py'),'--instance',str(case/'instance.json'),
                    '--seed-plan',str(case/'plan.json'),'--seconds','120','--iterations','20','--out',str(target)]
            with (out/(name+'.log')).open('a') as log:
                subprocess.run(argv,env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'},
                               stdout=log,stderr=subprocess.STDOUT,check=False)
        rec = read(path)
        assert rec['snapshot']==gate['snapshot'] and rec['session_id']=='/root'
        result = target/'result.json'
        evidence.append(dict(case=name, input_pair=[preset['objective'],preset['movement']],
                             exit_code=rec['exit_code'], receipt=rec['id'], solver_usage=rec['solver_usage'],
                             result=read(result) if result.is_file() else None))
        atomic_json(out/'summary.json',evidence)
        observed = evidence[-1]['result']
        print(name,rec['exit_code'],observed['pair'] if observed else None,flush=True)
        assert rec['exit_code']==0 and observed is not None


if __name__=='__main__':
    main()
