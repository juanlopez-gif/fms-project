"""Recheck imported plans against independent circular distances of their raw yaw."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.parallel import solve
from fms.simulation.spacetime_replay import reproduce_executable_bundle, verify_bundle


def read(path):
    return json.loads(path.read_text())


def angular_distance(left, right):
    chord = math.hypot(math.cos(left)-math.cos(right), math.sin(left)-math.sin(right))
    return 2*math.asin(min(1.0, chord/2))


def assess(case, code, instance, plan, start, end, out):
    distance = angular_distance(start,end)
    expected = distance <= 1e-8
    instance_path, plan_path = out/'instance.json', out/'plan.json'
    atomic_json(instance_path,instance.model_dump(mode='json'))
    atomic_json(plan_path,plan)
    cli = subprocess.run([sys.executable,'-m','fms.cli','verify','--instance',str(instance_path),
                          '--plan',str(plan_path)],capture_output=True,text=True,check=False)
    assert cli.returncode==(0 if expected else 4), (case,cli.stdout,cli.stderr)
    cli_report = json.loads(cli.stdout)
    assert cli_report['valid']==expected
    atomic_json(out/'cli_report.json',cli_report)
    bundle = dict(instance=instance.model_dump(mode='json'),**verify_bundle(instance,plan,code_snapshot=code))
    atomic_json(out/'bundle.json',bundle)
    assert bundle['report']['executable']==expected, (case,bundle['report'])
    reproduced = expected and reproduce_executable_bundle(bundle)['report']['executable']
    assert reproduced==expected
    warm_valid = True
    try:
        warm = solve(instance,code_snapshot=code,warm_start=plan,max_seconds=.001,
                     max_iterations=1,neighborhoods=False)
    except ValueError as exc:
        assert 'warm start failed independent replay' in str(exc), (case,str(exc))
        warm_valid = False
    else:
        result = verify_bundle(instance,warm,code_snapshot=code)
        assert result['report']['executable']
        assert warm.metadata['incumbent_history'][0]['stage']=='explicit_warm_start'
        atomic_json(out/'warm_bundle.json',result)
    assert warm_valid==expected, case
    return dict(start_yaw=start,end_yaw=end,independent_distance_radians=distance,
                expected=expected,executable=bundle['report']['executable'],
                cli_exit=cli.returncode,warm_valid=warm_valid,
                diagnostics=bundle['report']['diagnostics'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    code = snapshot(Path.cwd())
    args.out.mkdir(parents=True,exist_ok=False)
    archived = read(args.archive/'holds_results.json')['yaw_probes']
    results = {}
    for name,row in sorted(archived.items()):
        source = args.archive/name
        plan = read(source/'plan.json')
        instance = Instance.model_validate(read(source/'instance.json'))
        data = assess(name,code,instance,plan,row['anchor_yaw'],row['yaw_input'],args.out/name)
        assert data['expected']==row['expected_anchor_valid']
        results[name] = dict(**data,source_sha256=sha256((source/'plan.json').read_bytes()).hexdigest())
    old = args.archive/'idle_normalized'
    for name,start,end in [('equivalent_large',0.0,archived['idle_large_finite_raw']['yaw_input']),
                           ('opposite_finite_limits',1.7e308,-1.7e308)]:
        instance_data = read(old/'instance.json')
        plan = deepcopy(read(old/'plan.json'))
        blocker = next(vehicle for vehicle in instance_data['vehicles'] if vehicle['id']=='blocker')
        blocker['initial_yaw']=start
        instance=Instance.model_validate(instance_data)
        plan['instance_hash']=instance.content_hash()
        segment = next(s for s in plan['trajectories'] if s['vehicle_id']=='blocker')
        segment.update(start_yaw=start,end_yaw=end)
        results[name]=assess(name,code,instance,plan,start,end,args.out/name)
    summary = dict(snapshot=code, mathematical_rule='distance between endpoint unit vectors',cases=results)
    atomic_json(args.out/'summary.json',summary)
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
