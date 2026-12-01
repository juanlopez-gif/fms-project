"""Independent composition of spatial-profile timing and continuous geometry.

No constructor or router is imported. A supplied trace is checked for links but
is not itself proof that the event engine ran; the replay wrapper supplies that
separate evidence before marking a bundle executable.
"""
import hashlib
import json
from fms.validation.fleet import verify as verify_timing
from fms.validation.spatial import verify as verify_geometry


def raw(value):
    return value.model_dump() if hasattr(value,'model_dump') else value


def digest(value):
    return hashlib.sha256(json.dumps(raw(value),sort_keys=True,separators=(',',':')).encode()).hexdigest()


def trajectory_export(instance,plan,*,trace=None,code_snapshot=None):
    plan=raw(plan)
    result=dict(segments=plan.get('trajectories',[]),horizon=instance.horizon,
        instance_hash=instance.content_hash(),code_snapshot=code_snapshot or plan.get('code_snapshot','unversioned'),plan_hash=digest(plan))
    if trace is not None:result['trace_hash']=digest(trace)
    return result


def verify(instance,plan,trajectories=None,*,trace=None):
    plan=raw(plan)
    if not isinstance(plan,dict):
        errors=[dict(code='SOLUTION_SCHEMA',detail='spatial plan must be an object',action_id='input',resource_id='plan',timestamp=0)]
        return dict(valid=False,executable=False,scope='FLEET_SPATIAL',geometry_validated=False,diagnostics=errors,violations=errors)
    temporal=verify_timing(instance,plan,spatial=True)
    diagnostics=list(temporal['violations'])
    if not temporal['valid']:
        return dict(valid=False,executable=False,scope='FLEET_SPATIAL',geometry_validated=False,diagnostics=diagnostics,violations=diagnostics,temporal_report=temporal)
    trajectories=raw(trajectories) if trajectories is not None else trajectory_export(instance,plan,trace=trace)
    if trajectories.get('segments')!=plan.get('trajectories'):
        diagnostics.append(dict(code='TRAJECTORY_LINK',detail='provided trajectories differ from exported plan',action_id='plan',resource_id='trajectories',timestamp=0))
    geometric=verify_geometry(instance,trajectories,plan=plan,trace=trace)
    diagnostics.extend(geometric['diagnostics'])
    if geometric['valid']:
        motion=sum(s['end']-s['start'] for s in trajectories['segments'] if s['type'] in {'MOVE','EMPTY_MOVE','TURN'})
        if abs(motion-plan['movement_objective'])>1e-8:
            diagnostics.append(dict(code='MOVEMENT_OBJECTIVE',detail=f'actual movement/turn ticks {motion} differ from reported {plan["movement_objective"]}; WAIT and SERVICE excluded',action_id='plan',resource_id='objective',timestamp=instance.horizon))
    return dict(valid=not diagnostics,executable=False,scope='FLEET_SPATIAL',geometry_validated=geometric['valid'],diagnostics=diagnostics,violations=diagnostics,temporal_report=temporal,spatial_report=geometric)
