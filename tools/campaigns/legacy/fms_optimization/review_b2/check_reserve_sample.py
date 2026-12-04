"""Audit the live reserve sample and a reproducible cold no-plan control."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from check_candidate import SNAPSHOT, OUT, PHASE, TREE, closest, independent_path, segment
from fms.domain.schemas import load_instance
from fms.routing.parallel_collision_cache import CollisionCache
from fms.simulation.spacetime_replay import verify_bundle

CAMPAIGN = PHASE/'evidence/holdout_final_v1'
SEALED = PHASE/'holdout_primary'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def action_digest(plan):
    compact = json.dumps({'actions':plan['actions'],'trajectory':plan['trajectories']}, sort_keys=True, separators=(',',':'))
    return sha256(compact.encode()).hexdigest()


def inspect_row(campaign, manifest, case, profile):
    ident = f'{manifest["experiment"]}_{case["case"]}_{profile}'
    path = campaign/ident
    receipt_path = PHASE/'receipts'/f'{ident}.json'
    if not receipt_path.exists():
        return dict(case=case['case'], profile=profile,
                    state='execution_started' if (path/'configuration.json').exists() else 'pending')
    receipt = read(receipt_path)
    assert receipt['source_snapshot'] == receipt['snapshot_after'] == SNAPSHOT
    assert receipt['cwd'] == str(TREE)
    assert sha(PHASE/receipt['log']) == receipt['log_sha256']
    assert receipt['argv'][1:9] == [str(PHASE/'run_case.py'), '--instance', case['path'], '--profile', profile,
                                    '--seconds', str(case['seconds']), '--iterations']
    result_path = path/'result.json'
    if not result_path.exists():
        return dict(case=case['case'], profile=profile, state='infrastructure_failure',
                    process_status=receipt['status'], exit_code=receipt['exit_code'],
                    durable_checkpoints=len(list((path/'incumbents').glob('*.json'))))
    data = read(result_path)
    assert receipt['status'] == 'finished' and receipt['exit_code'] == (0 if data['executable'] else 4)
    assert data['source_snapshot'] == SNAPSHOT and data['instance_sha256'] == case['instance_sha256']
    assert data['profile'] == profile and data['instrument_sha256'] == manifest['runner_sha256']
    assert data['stop_reason'] and data['start']=='cold' and data['seed_file_sha256'] is None
    assert data['solver_config'] == {'max_time_seconds':30.0,'random_seed':0,'workers':1}
    assert data['max_iterations'] == case['iterations'] and data['operator_wall_seconds'] == case['seconds']
    history = read(path/'progress.json') if (path/'progress.json').exists() else []
    scores = [(event['objective'], event['movement']) for event in history]
    times = [event['elapsed_seconds'] for event in history]
    assert times == sorted(times) and all(prev > following for prev, following in zip(scores, scores[1:]))
    indices = [index for index,tick in enumerate(times) if tick <= case['seconds']]
    index = indices[-1] if indices else None
    assert data['last_validated_by_cutoff'] == (history[index] if index is not None else None)
    assert data['first_solution_seconds'] == (times[0] if times else None)
    assert all(tick <= data['planning_wall_seconds'] for tick in times)
    instance = load_instance(case['path'])
    final_score = None
    if data['executable']:
        assert sha(path/'bundle.json') == data['bundle_sha256']
        bundle, plan = read(path/'bundle.json'), read(path/'plan.json')
        assert bundle['plan'] == plan and bundle['trace']['status'] == 'COMPLETED' and bundle['report']['executable']
        assert data['loaded_movement'] + data['empty_movement'] == plan['movement_objective']
        final_score = [data['objective'], data['movement']]
        assert scores and tuple(final_score) == scores[-1]
    elif history:
        raise AssertionError((ident, 'reported no plan despite retaining a validated incumbent in the search'))
    evidence = dict(case=case['case'], profile=profile, state='evaluated', result_sha256=sha(result_path),
                    final=final_score, events=len(times), late_events=len(times)-len(indices), status=data['status'],
                    first_solution_seconds=data['first_solution_seconds'], cutoff=None,
                    ledger_cp=receipt['solver_after']['measured_seconds']-receipt['solver_before']['measured_seconds'])
    if index is not None:
        cutoff_path = path/'incumbents'/f'{index+1:03d}.json'
        cutoff = read(cutoff_path)
        assert action_digest(cutoff) == history[index]['action_trajectory_hash']
        assert verify_bundle(instance,cutoff,code_snapshot=SNAPSHOT)['report']['executable']
        independent = independent_path(instance,cutoff)
        assert (independent['objective'], sum(independent['movement'].values())) == scores[index]
        evidence.update(cutoff=list(scores[index]), cutoff_sha256=sha(cutoff_path), cutoff_time=times[index])
    return evidence


def no_plan_control(case):
    with TemporaryDirectory(dir=OUT, prefix='cold_negative_') as tmp:
        destination = Path(tmp)/'result'
        run = subprocess.run([sys.executable,str(PHASE/'run_case.py'),'--instance',case['path'],
                              '--profile','portfolio','--seconds','0','--iterations','12','--out',str(destination)],
                             cwd=TREE, capture_output=True, text=True, check=False)
        assert run.returncode==4, (run.returncode, run.stderr)
        result = read(destination/'result.json')
        assert result['status']=='UNKNOWN' and not result['executable']
        assert result['last_validated_by_cutoff'] is result['first_solution_seconds'] is result['objective'] is None
        assert not (destination/'incumbents').exists() and not (destination/'bundle.json').exists()
        return dict(exit_code=run.returncode, result=result, sample='cold zero budget on a sealed case')


def cache_controls():
    engine = CollisionCache(max_entries=8)
    left_shape = [segment('left','EMPTY_MOVE',0,2,[0.,0.],[2.,0.]),
                  segment('left','WAIT',2,4,[2.,0.],[2.,0.])]
    right_shape = [segment('right','EMPTY_MOVE',0,2,[2.,-.25],[2.,.25]),
                   segment('right','WAIT',2,3,[2.,.25],[2.,.25])]

    def translated(group, offset):
        return [dict(row,start=row['start']+offset,end=row['end']+offset) for row in group]

    outputs = []
    for a_shift,b_shift,limits in ((0,0,(-5,7)), (15,4,(0,15)), (15,4,(12,14)),
                                   (1.5,-.5,(-4,10)), (2**50+1,2**50+1,(-4,4))):
        a, b = translated(left_shape,a_shift), translated(right_shape,b_shift)
        for clearance in (.125,.25,.5):
            lower, upper = limits
            expected = {shift for shift in range(lower,upper+1) for left in a for right in translated(b,shift)
                        if (result:=closest(left,right)) is not None and result[0] <= clearance**2}
            found = engine.forbidden_differences(SimpleNamespace(segments=a),SimpleNamespace(segments=b),clearance,lower,upper,float('inf'))
            assert found == expected, (a_shift,b_shift,limits,clearance,expected,found)
            outputs.append(dict(a_shift=a_shift,b_shift=b_shift,limits=limits,clearance=clearance,blocked=sorted(found)))
    statistics = engine.statistics()
    assert statistics['legacy_pairs'] > 0 and statistics['segment_pairs']['hits'] > 0
    return dict(cases=outputs, cache=statistics)


def main():
    manifest = read(CAMPAIGN/'campaign.json')
    seal = read(SEALED/'manifest.json')
    assert manifest['snapshot'] == seal['source_snapshot'] == SNAPSHOT
    assert manifest['protocol']=='reserve' and manifest['tree']==str(TREE)
    assert manifest['runner_sha256'] == sha(PHASE/'run_case.py')
    by_case = {row['case']:row for row in seal['cases']}
    assert len(manifest['campaigns'])==6 and len(by_case)==6
    for case in manifest['campaigns']:
        actual = by_case.pop(case['case'])
        assert actual == {key:case[key] for key in actual}
        assert sha(Path(case['path'])) == case['instance_sha256']
        assert case['condition']=='cold' and case['seconds']==90 and case['iterations']==12
        assert case['profiles']==['parallel','missions','portfolio']
    assert not by_case
    observations = [inspect_row(CAMPAIGN,manifest,case,profile)
                    for case in manifest['campaigns'] for profile in case['profiles']]
    assert any(row['state']=='evaluated' and row['cutoff'] for row in observations)
    negative = no_plan_control(manifest['campaigns'][0])
    cache = cache_controls()
    evidence = dict(manifest_sha256=sha(CAMPAIGN/'campaign.json'), holdout_sha256=sha(SEALED/'manifest.json'),
                    completed=sum(row['state']=='evaluated' for row in observations),
                    completed_pairs=sum(all(row['state']=='evaluated' for row in observations if row['case']==case['case'])
                                        for case in manifest['campaigns']),
                    observations=observations, negative=negative, collision_cache=cache)
    (OUT/'reserve_sample.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps({key:evidence[key] for key in ('manifest_sha256','completed','completed_pairs')}))


if __name__ == '__main__':
    main()
