"""Run the frozen candidate's development cases through an isolated receipt runner."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from fms.orchestration.state import atomic_json

BASE = Path(__file__).absolute().parent
ROOT = BASE.parents[1]
WORK = BASE/'worktree'
AUDIT = ROOT/'artifacts/concurrency_detour_audit/implementer'
RUNNER = BASE/'run_check.py'
EXPERIMENT = BASE/'run_experiment.py'
CHECKPOINT = BASE/'checkpoint.json'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--group',choices=('smoke','operations','reference','layout','suite','terminal'),required=True)
    parser.add_argument('--e1-equivalence',action='store_true',
                        help='compare the C3 joint models and reproduce their archived E1 witness')
    parser.add_argument('--confirmed-seed', action='store_true',
                        help='one C5 confirmation of the selected 8-AMR sensitivity trial')
    args=parser.parse_args()
    if not args.run_id.isalnum():
        parser.error('run-id must be alphanumeric')
    state=json.loads(CHECKPOINT.read_text())
    python=BASE/state['installation']/'bin/python'
    frozen=state['candidate_snapshot']
    target=WORK/'artifacts'/args.run_id
    target.mkdir(parents=True,exist_ok=True)
    runner=ROOT/'.venv-p10-final3/bin/python'
    processes=[]

    def add(case,lane,timeout,argv,allow_failure=False):
        processes.append(dict(case=case,lane=lane,timeout=timeout,argv=[str(x) for x in argv],
                              allow_failure=allow_failure))

    def trial(name,profile,instance,seconds,iterations=6,extra=(),timeout=None):
        timeout=timeout or seconds+100
        add(name,'quality_and_bounds',timeout,[
            EXPERIMENT, '--instance',instance,'--profile',profile,'--seconds',seconds,
            '--iterations',iterations,'--out',target/name,*extra,
        ])

    e1=WORK/'instances/tiny/parallel_two_jobs.json'
    static=WORK/'instances/tiny/parallel_static_blocker.json'
    if args.group=='smoke':
        add('solve_cli','development',100,[
            '-m','fms.cli','solve','--profile','spatial-parallel','--instance',e1,
            '--routing-seconds',15,'--max-iterations',6,'--bound-seconds',5,'--out',target/'solve_cli',
        ])
        add('verify_cli','development',45,[
            '-m','fms.cli','verify','--instance',e1,'--plan',target/'solve_cli/plan.json',
        ])
    if args.group=='operations':
        trial('e1_serial','serial',e1,60)
        trial('e1_parallel','parallel',e1,60,extra=('--bound-seconds',5,'--exact-bound-seconds',5,'--visuals'))
        trial('e1_tight','parallel',WORK/'artifacts/core/e1_h50.json',60,
              extra=('--bound-seconds',5,'--exact-bound-seconds',5))
        for label in ('cell','expanded'):
            path=WORK/f'instances/demo/{label}.yaml'
            trial(label+'_serial','serial',path,60)
            trial(label+'_retiming','retiming',path,60)
            for cap,iterations in [(15,6),(60,6),(180,12)]:
                extra=('--bound-seconds',10,'--exact-bound-seconds',20,'--visuals') if cap==180 else ()
                trial(label+f'_parallel_{cap}','parallel',path,cap,iterations,extra)
        trial('static_parallel','parallel',static,30,extra=('--visuals',))
        trial('static_differential','parallel',AUDIT/'configs/static_differential_v1.json',30,
              extra=('--visuals',))
        trial('shared_finite','parallel',target/'inputs/shared_finite.json',60,
              extra=('--bound-seconds',5,'--exact-bound-seconds',5))
        if args.confirmed_seed:
            trial('expanded_seed31','parallel',WORK/'instances/demo/expanded.yaml',60,
                  extra=('--seed',31,'--bound-seconds',10,'--exact-bound-seconds',20,'--visuals'))
    if args.group=='terminal':
        if any(candidate['status']=='changes_required_antipodal_rendering'
               for candidate in state['prior_candidates']):
            add('c7_antipodal','development',90,[
                BASE/'check_c7_antipodal.py',
                '--archive',WORK/'artifacts/c7_a1/antipodal',
                '--out',target/'c7_antipodal',
            ])
        if any(candidate['status']=='changes_required_rendering_and_collision_coverage'
               for candidate in state['prior_candidates']):
            add('c6_regressions','development',90,[
                BASE/'check_c6_regressions.py',
                '--source-a',WORK/'artifacts/c6_a1',
                '--source-b',WORK/'artifacts/c6_b1',
                '--out',target/'c6_regressions',
            ])
        if any(candidate['status']=='changes_required_yaw_arithmetic' for candidate in state['prior_candidates']):
            add('angular_admission','development',75,[
                BASE/'check_angular_admission.py','--archive',WORK/'artifacts/c5_a1/holds',
                '--out',target/'angular_admission',
            ])
        add('terminal_admission','development',75,[
            BASE/'check_terminal_admission.py','--archive',WORK/'artifacts/c4_b2',
            '--out',target/'terminal_admission',
        ])
        add('archived_seed_replay','quality_and_bounds',75,[
            BASE/'replay_archived_sensitivity.py','--campaign',
            WORK/'artifacts/c4_a2/seed_sensitivity/same_envelope_results.json',
            '--out',target/'archived_seed_replay',
        ])
    if args.group=='reference':
        trial('tiny_joint','joint',WORK/'instances/tiny/p6_joint.json',20,
              extra=('--solver-seconds',20,'--enumerate','--exact-bound-seconds',5))
        trial('static_joint','joint',static,25,extra=('--solver-seconds',20,'--enumerate','--visuals'))
        if args.e1_equivalence:
            add('e1_joint_equivalence','quality_and_bounds',60,[
                BASE/'check_joint_equivalence.py','--case',WORK/'artifacts/candidate3/e1_joint',
                '--old-python',BASE/'.venv-candidate3/bin/python','--out',target/'e1_joint_equivalence',
            ])
        else:
            trial('e1_joint','joint',e1,25,extra=('--solver-seconds',240,'--exact-bound-seconds',10),
                  timeout=550)
    if args.group=='layout':
        for variant in ('uniform','adaptive','local'):
            add('layout_'+variant,'comparisons_and_layout',180,[
                '-m','fms.cli','optimize-layout','--config',WORK/f'experiments/parallel_layout_{variant}.yaml',
                '--out',target/f'layout_{variant}',
            ])
        import yaml
        comparison = yaml.safe_load((WORK/'experiments/parallel_layout_uniform.yaml').read_text())
        comparison['evaluator']['profile'] = 'spatial-decomposed'
        comparison['evaluation_evaluator']['profile'] = 'spatial-decomposed'
        serial_config = target/'inputs/layout_serial.json'
        atomic_json(serial_config, comparison)
        add('layout_serial','comparisons_and_layout',180,[
            '-m','fms.cli','optimize-layout','--config',serial_config,
            '--out',target/'layout_serial',
        ])
        add('layout_exact_tiny','comparisons_and_layout',180,[
            '-m','fms.cli','optimize-layout','--config',WORK/'experiments/layout.yaml',
            '--out',target/'layout_exact_tiny',
        ])
    if args.group=='suite':
        add('tests','development',850,[
            '-m','pytest','-o','pythonpath=','-q','--junitxml',target/'full_suite.xml',
            '--basetemp',target/'pytest_tmp',
        ])

    atomic_json(target/f'{args.group}_commands.json', processes)
    if args.group=='operations':
        original=json.loads(e1.read_text())
        original['instance_id']+='-shared-finite'
        original['jobs'][1]['operations'][0]['alternatives'][0]['machine_id']='M0'
        original['jobs'][1]['operations'][0]['alternatives'][0]['duration']=5.0
        atomic_json(target/'inputs/shared_finite.json', original)
    results=[]
    for info in processes:
        name=args.run_id+'_'+info['case']
        receipt_path=BASE/'receipts'/f'{name}.json'
        if not receipt_path.exists():
            launch = [str(runner),str(RUNNER),'--session','/root','--lane',info['lane'],
                      '--timeout',str(info['timeout']),'--receipt',name,'--',
                      'env','-u','PYTHONPATH',str(python),*info['argv']]
            log=target/f'{info["case"]}_launch.log'
            with log.open('a') as stream:
                subprocess.run(launch,env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'},
                               stdout=stream,stderr=subprocess.STDOUT,check=False)
        if not receipt_path.exists():
            raise RuntimeError(f'No receipt for {name}; inspect launch log')
        receipt=json.loads(receipt_path.read_text())
        if receipt['snapshot'] != frozen or receipt['status']!='finished':
            raise RuntimeError(f'Source or process identity changed in {name}')
        results.append(dict(case=info['case'],receipt=receipt['id'],exit_code=receipt['exit_code'],
                            runtime=receipt['runtime'],solver_usage=receipt['solver_usage']))
        atomic_json(target/f'{args.group}_qualification.json', results)
        print(name,receipt['exit_code'],f'{receipt["runtime"]:.3f} s',flush=True)
        if receipt['exit_code'] != 0 and not info['allow_failure']:
            raise RuntimeError(f'{name} failed; evidence retained')


if __name__=='__main__':
    main()
