"""Replay a supplied coordinated solution, never silently reroute or retime it."""
from fms.simulation.replay import replay
from fms.validation.spacetime import verify,raw,digest,plan_digest,trajectory_export
from fms.validation.arm_separation import check_arm_separation


def verify_bundle(instance,plan,trajectories=None,*,code_snapshot=None,max_events=100000):
    plan=raw(plan)
    if not isinstance(plan,dict):raise ValueError('spatial plan must be an object')
    code=code_snapshot or plan.get('code_snapshot','unversioned')
    # Computed once per call: nothing below mutates the plan or the finished trace,
    # so every later use sees the same value the base recomputed each time.
    plan_hash=plan_digest(plan)
    trace=replay(instance,plan,code_snapshot=code,max_events=max_events,plan_hash=plan_hash)
    dumped=trace.model_dump();trace_hash=digest(dumped)
    exported=raw(trajectories) if trajectories is not None else trajectory_export(instance,plan,trace=dumped,code_snapshot=code,plan_hash=plan_hash,trace_hash=trace_hash)
    if trace.status == 'BUDGET_EXHAUSTED':
        # A partial replay cannot authenticate the linked full-horizon trace.
        report = dict(status='BUDGET_EXHAUSTED', executable=False, geometry_validated=False,
                      execution_profile='TEMPORAL_RELAXATION', trace_status=trace.status,
                      instance_hash=instance.content_hash(), plan_hash=plan_hash,
                      trace_hash=trace_hash, code_snapshot=code,
                      stage='event_replay', retryable=True, budget=dict(max_events=max_events),
                      diagnostics=list(trace.diagnostics), scope='incomplete event replay')
        return dict(plan=plan, trajectories=exported, trace=dumped, report=report)
    validation=verify(instance,plan,exported,trace=dumped)
    diagnostics=list(validation['diagnostics'])
    # D-05 (INV-013): an instance whose arms violate the separation rule makes every plan non-executable.
    arm_violations=check_arm_separation(instance)
    diagnostics.extend(arm_violations)
    if trace.status!='COMPLETED':
        diagnostics.extend(trace.diagnostics)
        diagnostics.append(dict(code='EVENT_REPLAY',detail='independent event replay did not complete: '+trace.status,action_id='plan',resource_id='trace',timestamp=0))
    valid=validation['valid'] and trace.status=='COMPLETED' and not arm_violations
    report=dict(status='SPATIOTEMPORAL_VALIDATED' if valid else 'SPATIAL_INVALID',
        executable=valid,execution_profile='SPATIOTEMPORAL_VALIDATED' if valid else 'TEMPORAL_RELAXATION',
        geometry_validated=valid,trace_status=trace.status,instance_hash=instance.content_hash(),
        plan_hash=plan_hash,trace_hash=trace_hash,code_snapshot=code,
        temporal_report=validation.get('temporal_report'),spatial_report=validation.get('spatial_report'),
        diagnostics=diagnostics,scope='simulated coordinated fleet with continuous conservative disks and circular clear-workspace arms; not hardware certification')
    return dict(plan=plan,trajectories=exported,trace=dumped,report=report)

def _linked_instance(bundle):
    from fms.domain.schemas import Instance
    instance=Instance.model_validate(bundle['instance'])
    plan=bundle['plan'];trace=bundle['trace'];trajectories=bundle['trajectories'];report=bundle['report']
    if plan.get('model_profile')!='FLEET_SPATIAL':raise ValueError('coordinated bundle needs FLEET_SPATIAL')
    for field,expected in [('instance_hash',instance.content_hash()),('plan_hash',plan_digest(plan)),('trace_hash',digest(trace))]:
        if trajectories.get(field)!=expected or report.get(field)!=expected:
            raise ValueError('coordinated bundle evidence differs: '+field)
    if trace.get('instance_hash')!=instance.content_hash() or trace.get('plan_hash')!=plan_digest(plan):
        raise ValueError('coordinated bundle trace identities differ')
    if trace.get('code_snapshot')!=trajectories.get('code_snapshot') or report.get('code_snapshot')!=trajectories.get('code_snapshot'):
        raise ValueError('coordinated bundle code snapshots differ')
    claims=report.get('geometry_validated') or report.get('status')=='SPATIOTEMPORAL_VALIDATED' or report.get('execution_profile')=='SPATIOTEMPORAL_VALIDATED'
    if claims and not report.get('executable'):raise ValueError('inconsistent coordinated certificate')
    return instance


def _reproduce(bundle, instance):
    trace = bundle['trace']
    regenerated = verify_bundle(
        instance, bundle['plan'], bundle['trajectories'],
        code_snapshot=trace['code_snapshot'],
    )
    if not regenerated['report']['executable'] or digest(regenerated['trace']) != digest(trace):
        raise ValueError('coordinated bundle cannot reproduce executable certificate')
    return regenerated


def reproduce_executable_bundle(bundle):
    """Authenticate saved links and reproduce one executable, identical trace.

    This always replays the plan, including when the saved report does not
    claim executability. Consumers use the regenerated validation report.
    """
    return _reproduce(bundle, _linked_instance(bundle))


def validate_bundle(bundle):
    """Authenticate saved relationships and independently reproduce positives."""
    instance = _linked_instance(bundle)
    if bundle['report'].get('executable'):
        _reproduce(bundle, instance)
    return instance
