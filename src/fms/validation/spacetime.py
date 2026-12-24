"""Independent composition of spatial-profile timing and continuous geometry.

No constructor or router is imported. A supplied trace is checked for links but
is not itself proof that the event engine ran; the replay wrapper supplies that
separate evidence before marking a bundle executable.
"""
from collections import defaultdict
import hashlib
import json
from math import dist
from fms.validation.fleet import verify as verify_timing
from fms.validation.spatial import TOL, _angle_delta, _interpolate_angle, _position, verify as verify_geometry


def raw(value):
    return value.model_dump() if hasattr(value,'model_dump') else value


def digest(value):
    return hashlib.sha256(json.dumps(raw(value),sort_keys=True,separators=(',',':')).encode()).hexdigest()


# Wall-clock, CPU and memory telemetry: published in plan.json, never part of
# the plan identity. Budget units, stop reasons, limits and allowances stay
# logical. Removed only as numeric/null leaves (never structured content).
PLAN_TELEMETRY_KEYS = frozenset({
    'runtime', 'build_runtime', 'cp_seconds', 'cpu_seconds', 'process_peak_rss_kib',
    'first_validated_seconds', 'elapsed_seconds', 'wall_seconds', 'wall_runtime_seconds',
    'build_seconds', 'route_seconds', 'router_seconds', 'routing_seconds', 'runtime_seconds',
    'solver_seconds', 'validation_seconds',
})


def _telemetry(key, value):
    return key in PLAN_TELEMETRY_KEYS and (value is None or (isinstance(value, (int, float)) and not isinstance(value, bool)))


def _strip_telemetry(value):
    if isinstance(value, dict):
        return {k: _strip_telemetry(v) for k, v in value.items() if not _telemetry(k, v)}
    if isinstance(value, list):
        return [_strip_telemetry(v) for v in value]
    return value


# Validator attestation carried by a promoted plan.json; outside the identity.
PLAN_ATTESTATION_KEYS = ('execution_profile', 'validation_report')


def logical_plan(plan):
    """Hashed view of a plan: a pure projection without wall/CPU/memory telemetry.

    Drops top-level runtime/build_runtime, the top-level validator attestation
    (execution_profile, validation_report: it cannot be inside the hash it
    attests and validators never read it), optimization_passes[*].runtime and,
    recursively inside metadata, numeric leaves named in PLAN_TELEMETRY_KEYS.
    Every kept value is unchanged and the input is not mutated.
    """
    plan = raw(plan)
    if not isinstance(plan, dict):
        return plan
    view = {k: v for k, v in plan.items() if k not in ('runtime', 'build_runtime') + PLAN_ATTESTATION_KEYS}
    if isinstance(view.get('optimization_passes'), list):
        view['optimization_passes'] = [{k: v for k, v in p.items() if k != 'runtime'} if isinstance(p, dict) else p
                                       for p in view['optimization_passes']]
    if 'metadata' in view:
        view['metadata'] = _strip_telemetry(view['metadata'])
    return view


def plan_digest(plan):
    """Plan identity (plan_hash): digest of the logical view, stable across identical runs."""
    return digest(logical_plan(plan))


def trajectory_export(instance,plan,*,trace=None,code_snapshot=None,plan_hash=None,trace_hash=None):
    # plan_hash/trace_hash, when given, are plan_digest(plan)/digest(trace) already computed by the caller.
    plan=raw(plan)
    result=dict(segments=plan.get('trajectories',[]),horizon=instance.horizon,
        instance_hash=instance.content_hash(),code_snapshot=code_snapshot or plan.get('code_snapshot','unversioned'),plan_hash=plan_digest(plan) if plan_hash is None else plan_hash)
    if trace is not None:result['trace_hash']=digest(trace) if trace_hash is None else trace_hash
    return result


def _stationary_pose_violations(instance, segments, intervals):
    """Check the complete hold against one pose, independently of local continuity."""
    by_vehicle = defaultdict(list)
    for segment in segments:
        by_vehicle[segment['vehicle_id']].append(segment)
    vehicles = {vehicle.id: vehicle for vehicle in instance.vehicles}
    violations = []
    for interval in intervals:
        vid, start, unload = (interval[key] for key in ('vehicle_id', 'start', 'unload_id'))
        path = by_vehicle[vid]
        if unload is None:
            position, yaw = vehicles[vid].initial_position, vehicles[vid].initial_yaw
        else:
            # Geometry has already checked service coverage, the dock and the
            # link to this exact unloading action. The last service pose fixes
            # the anchor, including any heading allowed by that dock.
            service = max((s for s in path if s.get('action_id') == unload), key=lambda s: s['end'])
            position, yaw = service['end_position'], service['end_yaw']
        for segment in path:
            lo = max(start, segment['start'])
            hi = min(instance.horizon, segment['end'])
            if lo > hi:
                continue
            for tick in (lo, hi):
                fraction = (tick-segment['start'])/(segment['end']-segment['start'])
                heading = _interpolate_angle(segment['start_yaw'],segment['end_yaw'],fraction)
                if dist(_position(segment,tick),position) > TOL or abs(_angle_delta(heading,yaw)) > TOL:
                    violations.append(dict(
                        code='TERMINAL_POSE' if unload is not None else 'IDLE_POSE',
                        detail='continuous hold departs from the last unload pose' if unload is not None
                               else 'continuous hold departs from the initial pose',
                        action_id=segment.get('action_id') or unload or 'initial/'+vid,
                        resource_id=vid, vehicle_id=vid, timestamp=tick,
                    ))
                    break
            else:
                continue
            break
    return violations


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
    if geometric['valid']:
        holds=_stationary_pose_violations(instance,trajectories['segments'],temporal['stationary_intervals'])
        if holds:
            geometric.update(valid=False,geometry_validated=False,diagnostics=holds,violations=holds)
    diagnostics.extend(geometric['diagnostics'])
    if geometric['valid']:
        motion=sum(s['end']-s['start'] for s in trajectories['segments'] if s['type'] in {'MOVE','EMPTY_MOVE','TURN'})
        if abs(motion-plan['movement_objective'])>1e-8:
            diagnostics.append(dict(code='MOVEMENT_OBJECTIVE',detail=f'actual movement/turn ticks {motion} differ from reported {plan["movement_objective"]}; WAIT and SERVICE excluded',action_id='plan',resource_id='objective',timestamp=instance.horizon))
    return dict(valid=not diagnostics,executable=False,scope='FLEET_SPATIAL',geometry_validated=geometric['valid'],diagnostics=diagnostics,violations=diagnostics,temporal_report=temporal,spatial_report=geometric)
