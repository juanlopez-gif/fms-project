"""Strict exported-plan replay; offline verification supplements the engine."""
from fms.simulation.engine import Engine

def replay(instance,plan,*,code_snapshot='unversioned',max_events=100000,plan_hash=None):
    # plan_hash, when given, is plan_digest of this exact plan already computed by the caller.
    from fms.validation.spacetime import plan_digest
    raw=plan.model_dump() if hasattr(plan,'model_dump') else plan
    digest=plan_digest(raw) if plan_hash is None else plan_hash
    spatial=raw.get('model_profile')=='FLEET_SPATIAL'
    engine=Engine(instance,plan_hash=digest,code_snapshot=code_snapshot,spatial=spatial)
    if raw.get('model_profile') not in {'FLEET_TEMPORAL','FLEET_SPATIAL'}:
        engine.trace.status='UNSUPPORTED_PROFILE'
        engine.trace.diagnostics=[dict(code='UNSUPPORTED_PROFILE',detail='Replay supports fleet profiles only; spatial traces still require independent trajectory verification',action_id='input',resource_id='model_profile',timestamp=0)]
        return engine.trace
    from fms.validation.fleet import verify
    report=verify(instance,raw,spatial=spatial)
    if not report['valid']:
        engine.trace.status='INVALID_PLAN'
        engine.trace.diagnostics=[dict(v,action_id=v.get('action_id') or 'input',resource_id=v.get('resource_id') or 'plan',timestamp=v.get('timestamp') if v.get('timestamp') is not None else 0) for v in report['violations']]
        return engine.trace
    actions=[dict(a) for a in raw['actions']]
    actions += [dict(e,id='timeline/'+e['id'],resources=[dict(kind='vehicle',id=e['vehicle_id'])]) for e in raw['vehicle_timeline'] if e['type']=='EMPTY_MOVE']
    trace=engine.run(actions,max_events=max_events)
    if trace.status=='COMPLETED':
        for terminal in raw['vehicle_terminal_states']:
            if engine.state.vehicles[terminal['vehicle_id']]['location']!=terminal['location']:
                trace.status='INVALID_PLAN';trace.diagnostics.append(dict(code='TERMINAL_STATE',detail='simulated vehicle differs from export',action_id='terminal',resource_id=terminal['vehicle_id'],timestamp=instance.horizon))
        for terminal in raw['terminal_states']:
            if engine.state.pieces[terminal['job_id']]['location']!=terminal['location']:
                trace.status='INVALID_PLAN';trace.diagnostics.append(dict(code='TERMINAL_STATE',detail='simulated piece differs from export',action_id='terminal',resource_id=terminal['job_id'],timestamp=instance.horizon))
    return trace
