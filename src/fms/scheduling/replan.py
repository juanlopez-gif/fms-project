"""Restore only replay-authenticated controller history; arbitrary initial states remain rejected."""
from copy import deepcopy
from fms.validation.perturbations import verify_checkpoint,_extend_replay,check_adapter_history,check_observations


def restore(instance,checkpoint,*,repair=False,max_events=None):
    from fms.simulation.controller import Controller
    report=verify_checkpoint(instance,checkpoint)
    if not report['valid']:raise ValueError('UNSUPPORTED_STATE: '+str(report['diagnostics']))
    if max_events is not None:
        from fms.simulation.engine import validate_event_budget
        validate_event_budget(max_events)
        if len(checkpoint['trace']['events']) > max_events:
            raise ValueError('max_events is smaller than the immutable checkpoint event history')
    c=Controller(instance,checkpoint['config'],code_snapshot=checkpoint['trace']['code_snapshot'])
    # The checkpoint is authenticated by the independent replay above; the world Engine
    # of the resumed controller is rebuilt here by replaying the same verified prefix.
    from fms.simulation.engine import Engine
    trace=checkpoint['trace']
    engine=Engine(instance,spatial=True,mode=trace['mode'],code_snapshot=trace['code_snapshot'],perturbations=checkpoint['config'])
    if trace['instance_hash']!=instance.content_hash() or trace['initial_state']!=engine.state.export():raise ValueError('initial state or instance changed')
    c.engine=_extend_replay(engine,trace)
    c.hardware=check_adapter_history(checkpoint['commands'],checkpoint['acknowledgements'],checkpoint['trace'])
    c.vision=check_observations(checkpoint['observations'],checkpoint['pending_observations'],checkpoint['trace'],checkpoint['timestamp'])
    for field in ['paths','timelines','positions','yaws','pending_segments','pending_observations','replans','retries','safe_stops','failure_used','stopped']:
        setattr(c,field,deepcopy(checkpoint[field]))
    c.dispatch_counter = checkpoint.get('dispatch_counter', 0)
    c.terminal_plan = deepcopy(checkpoint.get('terminal_plan'))
    captures=[o['observation']['captured_at'] for o in checkpoint['observations']]+[o['captured_at'] for o in checkpoint['pending_observations']]
    c._last_capture=max(captures,default=-1)
    c.checkpoints=[deepcopy(checkpoint)]
    c._record_reconciliation(checkpoint)
    if type(repair) is not bool:raise ValueError('repair must be boolean')
    if repair and c.stopped:
        if max_events is not None and len(c.engine.trace.events)+len(c.engine.state.active) > max_events:
            return c
        c.finish_active()
        if c.stopped:
            failed=next(ack for ack in reversed(c.hardware.history()) if ack['status']=='failed')
            c.safe_stops.append(dict(timestamp=c.engine.state.timestamp,state=c.engine.state.export(),poses=c.poses(),reason='explicit simulated repair',order_id=failed['order_id'],nonpreemptive=True))
            c.stopped=False
    return c


def replan(instance,checkpoint,*,max_seconds=10.,max_events=100000,repair=False):
    from fms.simulation.controller import run
    return run(instance,checkpoint=checkpoint,max_seconds=max_seconds,max_events=max_events,repair=repair)
