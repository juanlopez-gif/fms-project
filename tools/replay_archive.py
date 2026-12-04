"""Recheck portable archived instances and cutoff plans against independent physical records."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import build_snapshot
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest


def physical(bundle):
    plan, trace = bundle['plan'], bundle['trace']
    return dict(actions=digest(plan['actions']), trajectories=digest(plan['trajectories']),
                custody=digest([dict(pieces=row.get('pieces'), buffers=row.get('buffers'),
                                     vehicles=row.get('vehicles'), machines=row.get('machines'),
                                     active=row.get('active'), time=row.get('time',row.get('tick')))
                                for row in trace['snapshots']]),
                events=digest(trace['events']), states=digest(trace['snapshots']),
                objective=plan['objective'], movement=plan['movement_objective'],
                executable=bundle['report']['executable'], last_status=trace['status'])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    args=parser.parse_args()
    data=json.loads((args.archive/'index.json').read_bytes())
    results={}
    for case in data['cases']:
        instance_path=args.archive/case['instance']
        plan_path=args.archive/case['plan']
        for f,key in ((instance_path,'instance_sha256'),(plan_path,'plan_sha256')):
            if sha256(f.read_bytes()).hexdigest()!=case[key]:
                raise ValueError(f'archive digest differs in {case["id"]}: {key}')
        instance=load_instance(instance_path)
        plan=SpatialSolution.model_validate_json(plan_path.read_bytes())
        replay=verify_bundle(instance,plan,code_snapshot=case['historical_snapshot'])
        observed=physical(replay)
        if observed!=case['physical'] or not observed['executable']:
            raise ValueError(f'physical regression on {case["id"]}: '+str([k for k in observed if observed[k]!=case['physical'][k]]))
        results[case['id']]=dict(**observed,identical_trace=digest(replay['trace'])==case['trace'],
                                identical_report=digest(replay['report'])==case['report'])
    if len(results)!=14:
        raise ValueError('expected fourteen distinct historical cases')
    print(json.dumps(dict(schema_version=1,build_snapshot=build_snapshot(),cases=results),sort_keys=True,indent=2))

if __name__=='__main__':
    main()
