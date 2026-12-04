"""Reproduce the 60-second original-demo comparisons with additional seeds."""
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
    parser.add_argument('--session', required=True)
    parser.add_argument('--prefix', required=True)
    parser.add_argument('--run-id', default='candidate4')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if not args.run_id.isalnum():
        parser.error('run-id must be alphanumeric')
    checkpoint = read(BASE/'checkpoint.json')
    policy = read(BASE/'architecture/experiment_contract.json')['operations']
    python = BASE/checkpoint['installation']/'bin/python'
    driver = ROOT/'.venv-p10-final3/bin/python'
    args.out.mkdir(parents=True,exist_ok=True)
    rows = []
    for path in policy['cases']:
        source = WORK/path
        for seed in policy['replicates_if_seed_or_parallel_randomness_used']:
            for profile in ('serial','parallel'):
                label = f'{source.stem}_{profile}_{seed}'
                if seed==0:
                    case = f'{source.stem}_serial' if profile=='serial' else f'{source.stem}_parallel_60'
                    receipt = BASE/'receipts'/f'{args.run_id}_{case}.json'
                    target = WORK/'artifacts'/args.run_id/case
                else:
                    receipt_name = f'{args.prefix}_{label}'
                    receipt = BASE/'receipts'/f'{receipt_name}.json'
                    target = args.out/label
                    if not receipt.is_file():
                        argv = [str(driver),str(BASE/'run_check.py'),'--session',args.session,
                                '--lane','independent_final_reproduction_and_evaluation',
                                '--receipt',receipt_name,'--timeout','160','--','env','-u','PYTHONPATH',
                                str(python),str(BASE/'run_experiment.py'),'--instance',str(source),
                                '--profile',profile,'--seconds','60','--iterations','6',
                                '--seed',str(seed),'--out',str(target)]
                        with (args.out/(label+'.log')).open('a') as log:
                            subprocess.run(argv,env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'},
                                           stdout=log,stderr=subprocess.STDOUT,check=False)
                proof = read(receipt)
                assert proof['snapshot']==checkpoint['candidate_snapshot']
                assert proof['session_id']==(args.session if seed else '/root')
                result = target/'result.json'
                observed = read(result) if result.is_file() else None
                rows.append(dict(case=source.stem,seed=seed,profile=profile,receipt_id=proof['id'],
                                 command_exit_code=proof['exit_code'],elapsed=proof['runtime'],
                                 solver_usage=proof['solver_usage'],directory=str(target),
                                 result=observed))
                print(label,proof['exit_code'],observed['objective'] if observed else None,flush=True)
                atomic_json(args.out/'same_envelope_results.json',rows)


if __name__=='__main__':
    main()
