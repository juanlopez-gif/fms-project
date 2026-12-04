"""Adapt signed historical cutoffs into a portable test archive using the historical engine."""
from pathlib import Path
from hashlib import sha256
import json,runpy,shutil,sys
from fms.domain.schemas import load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.simulation.spacetime_replay import verify_bundle
from fms.orchestration.state import atomic_json
from fms.validation.spacetime import digest
p=Path(__file__).resolve().parent;root=p.parents[1]; out=p/'evidence/release/historical_archive'
out.mkdir(parents=True,exist_ok=True)
checks=json.loads((root/'artifacts/fms_reliability/final_scores_verified.json').read_bytes())
def physical(bundle):
    plan, trace = bundle['plan'],bundle['trace']
    return dict(actions=digest(plan['actions']), trajectories=digest(plan['trajectories']),
                custody=digest([dict(pieces=row.get('pieces'), buffers=row.get('buffers'),
                                     vehicles=row.get('vehicles'), machines=row.get('machines'),
                                     active=row.get('active'), time=row.get('time',row.get('tick')))
                                for row in trace['snapshots']]),events=digest(trace['events']), states=digest(trace['snapshots']),
                objective=plan['objective'],movement=plan['movement_objective'],executable=bundle['report']['executable'],last_status=trace['status'])
cases=[]
for name,score in checks.items():
    inputs=[Path(score['benchmark_directory'])/'instance.json',Path(score['plan'])]
    if not all(f.resolve().is_relative_to(root/'artifacts/fms_reliability') for f in inputs):
        raise ValueError('untrusted history path')
    relative=[name+'/instance.json',name+'/plan.json']
    (out/name).mkdir(exist_ok=True)
    for f,rel in zip(inputs,relative,strict=True):shutil.copyfile(f,out/rel)
    instance=load_instance(inputs[0]); plan=SpatialSolution.model_validate_json(inputs[1].read_bytes())
    bundle=verify_bundle(instance,plan,code_snapshot=score['source_snapshot'])
    trace,report=digest(bundle['trace']),digest(bundle['report'])
    if (score['replay_trace_hash'],score['replay_report_hash'])!=(trace,report) or not bundle['report']['executable']:
        raise ValueError('failed to reproduce historically signed replay '+name)
    cases.append(dict(id=name,instance=relative[0],plan=relative[1],instance_sha256=sha256(inputs[0].read_bytes()).hexdigest(),
                      plan_sha256=score['plan_sha256'],trace=trace,report=report,historical_snapshot=score['source_snapshot'],physical=physical(bundle)))
atomic_json(out/'index.json',dict(schema_version=1,cases=cases))
print('archived',len(cases))
