"""Once an independent evaluator has frozen inputs, execute the paired runs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from fms.orchestration.state import atomic_json

BASE = Path(__file__).absolute().parent
ROOT = BASE.parents[1]


def read(path):
    return json.loads(path.read_text())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--session',required=True)
    parser.add_argument('--prefix',required=True)
    args=parser.parse_args()
    inputs=read(args.inputs/'precommit.json')
    checkpoint=read(BASE/'checkpoint.json')
    assert checkpoint['candidate_snapshot']==inputs['snapshot']
    python=BASE/checkpoint['installation']/'bin/python'
    rows=[]
    args.out.mkdir(parents=True,exist_ok=True)
    for case in inputs['cases']:
        source=Path(case['path'])
        assert hashlib.sha256(source.read_bytes()).hexdigest()==case['sha256']
        for profile in inputs['profiles']:
            target=args.out/(case['case']+'_'+profile)
            name=args.prefix+'_'+target.name
            receipt=BASE/'receipts'/f'{name}.json'
            if not receipt.exists():
                argv=[str(ROOT/'.venv-p10-final3/bin/python'),str(BASE/'run_check.py'),
                      '--session',args.session,'--lane','independent_final_reproduction_and_evaluation',
                      '--receipt',name,'--timeout','150','--','env','-u','PYTHONPATH',str(python),
                      str(BASE/'run_experiment.py'),'--instance',str(source),'--profile',profile,
                      '--seconds',str(inputs['planning_wall_seconds_per_method']),
                      '--iterations',str(inputs['max_iterations']),'--solver-seconds',
                      str(inputs['solver_seconds_per_call']),'--out',str(target)]
                with (args.out/(target.name+'_runner.log')).open('a') as stream:
                    subprocess.run(argv,env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'},
                                   stdout=stream,stderr=subprocess.STDOUT,check=False)
            proof=read(receipt)
            assert proof['snapshot']==inputs['snapshot'] and proof['session_id']==args.session
            artifact=target/'result.json'
            rows.append(dict(case=case['case'],profile=profile,receipt_id=proof['id'],
                             exit_code=proof['exit_code'],solver_usage=proof['solver_usage'],
                             result=read(artifact) if artifact.exists() else None))
            atomic_json(args.out/'paired_results.json',rows)
            print(case['case'],profile,proof['exit_code'],
                  rows[-1]['result']['objective'] if rows[-1]['result'] else None,flush=True)


if __name__=='__main__':
    main()
