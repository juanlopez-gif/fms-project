"""Independent seeded-duration, custody, trajectory and history checks.

No scheduling/controller imports. Offline production/fleet capacity reconstruction
and continuous geometry supplement transactional replay of the saved prefix.
"""
import hashlib
import json
from collections import defaultdict
from copy import deepcopy
from fms.validation.spacetime import digest, plan_digest
from fms.validation.arm_separation import check_arm_separation


class KeyedDelays:
    """A scenario plus the draw event of each started action, computed here from a trace
    (``realization_events``); ``expected_delay`` reads the event of an action id from it."""
    def __init__(self,config,events):
        self.config=config;self.events=events


def realization_event(action,ordinal):
    """Draw event of the 'job_sequence' key, computed independently of the simulator:
    'job/<job_id>/<type>/<k>' or, without job, 'vehicle/<vehicle_id>/<type>/<k>'."""
    owner='job/'+str(action['job_id']) if action.get('job_id') is not None else 'vehicle/'+str(action.get('vehicle_id'))
    return owner+'/'+action['type']+'/'+str(ordinal)


def realization_events(events):
    """{action_id: event} of the START events in trace order (k = earlier starts of the same
    job or vehicle and type)."""
    counts=defaultdict(int);out={}
    for ev in events:
        if ev['type']!='START':continue
        a=ev['action'];owner=realization_event(a,0).rsplit('/',1)[0]
        out[a['id']]=realization_event(a,counts[owner]);counts[owner]+=1
    return out


def expected_delay(config,kind,action_id,event=None):
    """Seeded delay of a service or PROCESS (movements are timed by geometry: 0).
    The draw event is the action id under the default key, else ``event`` (or the event
    recorded for ``action_id`` when ``config`` is a ``KeyedDelays``)."""
    from fms.simulation.perturbations import PerturbationConfig
    if isinstance(config,KeyedDelays):
        event=config.events.get(action_id) if event is None else event;config=config.config
    cfg=PerturbationConfig.model_validate(config).model_dump(mode='json')
    if kind in {'MOVE','EMPTY_MOVE'}:return 0
    if cfg.get('realization_key','action')=='action':event=action_id
    elif event is None:raise ValueError(f'job_sequence realization: no draw event for {action_id}')
    category='process' if kind=='PROCESS' else 'handling';rule=cfg[category]
    n=int(hashlib.sha256((str(cfg['seed'])+':'+category+':'+event).encode()).hexdigest(),16)
    return rule['minimum']+n%(rule['maximum']-rule['minimum']+1)


def cancelled_jobs(config,events,now):
    """JOB_CANCELLED: {job_id: at} of the declared cancellations that take effect by ``now``
    (no START of the job with timestamp < at). Rejects any START of such a job at or after at."""
    from fms.simulation.perturbations import effective_cancellations,realize_job_cancellations
    cancellations=realize_job_cancellations(config)
    if not cancellations:return {}
    effective=effective_cancellations(cancellations,events)
    for ev in events:
        jid=ev['action'].get('job_id')
        if ev['type']=='START' and jid in effective and ev['timestamp']>=effective[jid]:
            raise ValueError(f"JOB_CANCELLED: {ev['action']['id']} of {jid} starts at {ev['timestamp']} after its cancellation at {effective[jid]}")
    return {jid:at for jid,at in effective.items() if at<=now}


def new_jobs(instance,config,events,*,finished=False):
    """NEW_JOB: the world instance (instance plus the declared new jobs) rebuilt from ``config``.
    Rejects any action of a job neither in the instance nor declared and a START of a new job
    before its arrival; with ``finished`` also a declared new job without its final unload."""
    from fms.simulation.perturbations import extended_instance,realize_new_jobs
    world=extended_instance(instance,config);known={j.id for j in world.jobs}
    arrivals={n['job_id']:n['at'] for n in realize_new_jobs(config)}
    for ev in events:
        jid=ev['action'].get('job_id')
        if jid is not None and jid not in known:raise ValueError(f"NEW_JOB: {ev['action']['id']} acts on undeclared job {jid}")
        if ev['type']=='START' and jid in arrivals and ev['timestamp']<arrivals[jid]:
            raise ValueError(f"NEW_JOB: {ev['action']['id']} of {jid} starts at {ev['timestamp']} before its arrival at {arrivals[jid]}")
    done={ev['action'].get('job_id') for ev in events if ev['type']=='END' and ev['action']['type']=='D_sink'}
    if finished and set(arrivals)-done:raise ValueError(f"NEW_JOB: declared new job {sorted(set(arrivals)-done)[0]} does not finish")
    return world


def _unfinished(state,cancelled):
    """Pieces not DONE, except those of effectively cancelled jobs (never started)."""
    return any(p['stage']!='DONE' and jid not in cancelled for jid,p in state.pieces.items())


def replay_prefix(instance,trace,config):
    """Independent replay (fms.validation.history) of an authenticated trace prefix."""
    from fms.validation.history import History
    _snapshot_identity(trace['code_snapshot'])
    if trace['time_unit']!=instance.time_unit.model_dump(mode='json') or trace['seed']!=instance.seeds.scenario:
        raise ValueError('trace units or scenario seed differ from instance')
    h=History(instance,config=config,mode=trace['mode'],code_snapshot=trace['code_snapshot'])
    if trace['instance_hash']!=instance.content_hash() or trace['initial_state']!=h.state.export():raise ValueError('initial state or instance changed')
    return _extend_replay(h, trace)


def _extend_replay(replayer, trace):
    """Accept only an identical old prefix and independently replay new batches."""
    from fms.validation.history import extend
    return extend(replayer, trace)


def check_adapter_history(commands,acks,trace):
    from fms.adapters import HardwareCommand,SimulatedHardware
    h=SimulatedHardware();lookup={c['order_id']:c for c in commands}
    if len(lookup)!=len(commands):raise ValueError('duplicate command identity')
    history_by_order = defaultdict(list)
    for ack in acks:
        history_by_order[ack['order_id']].append(ack)
        oid=ack['order_id'];status=ack['status'];t=ack['timestamp']
        if status=='accepted':h.submit(HardwareCommand.model_validate(lookup[oid]),now=t)
        elif status=='failed':h.fail(oid,now=t,error=ack['error'])
        else:getattr(h,{'started':'start','completed':'complete','cancelled':'cancel'}[status])(oid,now=t)
    if h.commands()!=commands or h.history()!=acks:raise ValueError('adapter lifecycle differs')
    starts={x['action']['id']:x for x in trace['events'] if x['type']=='START'}
    ends={x['action']['id']:x for x in trace['events'] if x['type']=='END'}
    for command in commands:
        payload=command['payload']
        if (command['action_id']!=payload['id'] or command['kind']!=payload['type']
            or command['issued_at']!=payload['start']
            or command['resource_ids']!=[r['kind']+':'+r['id'] for r in payload['resources']]):
            raise ValueError('command identity, kind, time or resources differ from payload')
        aid=command['action_id'];records=history_by_order[command['order_id']]
        began=[a for a in records if a['status']=='started']
        if bool(began)!=(aid in starts):raise ValueError('command and physical start differ')
        if began and (command['payload']!=starts[aid]['action'] or began[0]['timestamp']!=starts[aid]['timestamp']):raise ValueError('command payload/start differs from physical action')
        done=[a for a in records if a['status']=='completed']
        if done and (aid not in ends or done[0]['timestamp']!=ends[aid]['timestamp']):raise ValueError('ack completion differs from physical effect')
        if aid in ends and h.status(command['order_id']).status not in {'completed','failed'}:raise ValueError('physical completion lacks reconciliation')
    if set(starts)!={c['action_id'] for c in commands if any(a['status']=='started' for a in history_by_order[c['order_id']])}:raise ValueError('uncommanded physical action')
    return h


def verify_checkpoint(instance,checkpoint,*,include_geometry=False):
    return _verify_checkpoint(instance, checkpoint, include_geometry=include_geometry)


def _checkpoint_suffix(checkpoint, previous):
    """Trim already checked immutable records for structural validation only."""
    if previous is None:
        return checkpoint
    def suffix(rows, old):
        if rows[:len(old)] != old:
            raise ValueError('verified checkpoint history rewritten')
        return rows[len(old):]
    fields = ('paths', 'timelines', 'commands', 'acknowledgements', 'observations', 'retries', 'replans')
    delta = dict(checkpoint)
    for field in fields:
        delta[field] = suffix(checkpoint[field], previous[field])
    trace = dict(checkpoint['trace'])
    for field in ('events', 'snapshots'):
        trace[field] = suffix(trace[field], previous['trace'][field])
    delta['trace'] = trace
    return delta


def _verify_checkpoint(instance, checkpoint, *, include_geometry=False, replay_engine=None, previous=None):
    errors=[]
    try:
        raw = checkpoint
        delta = _checkpoint_suffix(raw, previous)
        _checkpoint_shape(delta)
        from fms.adapters.interfaces import json_copy
        json_copy(delta)
        vehicle_ids={v.id for v in instance.vehicles}
        for field in ('poses','positions','yaws'):
            if set(raw[field])!=vehicle_ids:
                raise ValueError(f'checkpoint {field} vehicle coverage differs')
        for pose in raw['poses'].values():validate_pose(pose)
        hashed=dict(raw);claimed=hashed.pop('digest')
        if claimed!=digest(hashed):raise ValueError('checkpoint digest differs')
        if raw['instance_hash']!=instance.content_hash():raise ValueError('checkpoint instance differs')
        world=new_jobs(instance,raw['config'],raw['trace']['events'])
        if replay_engine is None:
            e = replay_prefix(world, raw['trace'], raw['config'])
        else:
            # This replayer belongs to one live controller and one immutable scenario.
            for key in ('code_snapshot','instance_hash','mode','time_unit','seed','initial_state'):
                if raw['trace'][key] != getattr(replay_engine.trace, key):
                    raise ValueError('live trace identity differs: '+key)
            if raw['config'] != replay_engine.config:
                raise ValueError('live perturbation scenario differs')
            e = _extend_replay(replay_engine, raw['trace'])
        if e.state.export()!=raw['state'] or raw['timestamp']!=e.state.timestamp:raise ValueError('checkpoint state differs')
        cancelled=cancelled_jobs(raw['config'],raw['trace']['events'],e.state.timestamp)
        if 'dispatch_counter' in raw:
            issued = [int(c['action_id'].split('/')[-1]) for c in raw['commands']
                      if c['action_id'].startswith('policy/')]
            if raw['dispatch_counter'] is None or raw['dispatch_counter'] < max(issued, default=0):
                raise ValueError('dispatch counter predates an issued command')
        if 'terminal_plan' in raw:
            from fms.domain.spatial_solution import SpatialSolution
            terminal = SpatialSolution.model_validate(raw['terminal_plan'])
            if (raw['timestamp'] != instance.horizon or raw['trace']['status'] != 'COMPLETED'
                    or e.state.active or _unfinished(e.state, cancelled)
                    or terminal.instance_hash != raw['instance_hash'] or terminal.code_snapshot != raw['trace']['code_snapshot']
                    or plan_digest(raw['terminal_plan']) != raw['trace']['plan_hash']):
                raise ValueError('terminal plan differs from completed trace')
        check_adapter_history(raw['commands'],raw['acknowledgements'],raw['trace'])
        check_fault_lifecycle(raw,checkpoint=True)
        # Full trajectory prefix plus the begun route defines continuous pose.
        from math import pi
        for v in instance.vehicles:
            pos=list(v.initial_position);yaw=v.initial_yaw;t=raw['timestamp']
            segments=sorted([s for s in raw['paths']+raw['pending_segments'] if s['vehicle_id']==v.id],key=lambda s:(s['start'],s['end']))
            for s in segments:
                if t<s['start']:break
                if t>=s['end']:pos=list(s['end_position']);yaw=s['end_yaw'];continue
                q=(t-s['start'])/(s['end']-s['start']);pos=[x+q*(y-x) for x,y in zip(s['start_position'],s['end_position'])]
                yaw=s['start_yaw']+q*((s['end_yaw']-s['start_yaw']+pi)%(2*pi)-pi);break
            got=raw['poses'][v.id]
            if any(abs(x-y)>1e-8 for x,y in zip(pos,got['position'])) or yaw_differs(yaw,got['yaw']):raise ValueError('checkpoint continuous pose differs')
            completed=[s for s in segments if s['end']<=t and s not in raw['pending_segments']]
            expected_pos=list(completed[-1]['end_position']) if completed else list(v.initial_position)
            expected_yaw=completed[-1]['end_yaw'] if completed else v.initial_yaw
            if raw['positions'][v.id]!=expected_pos or raw['yaws'][v.id]!=expected_yaw:raise ValueError('checkpoint dispatch pose changed')
        verified_segments=check_prefix_geometry(instance,raw)
        check_observed_poses(instance,raw['observations'],raw['pending_observations'],raw['paths']+raw['pending_segments'],raw['config'])
        check_observations(raw['observations'],raw['pending_observations'],raw['trace'],raw['timestamp'])
        check_audit(raw,instance=instance,segments=raw['paths']+raw['pending_segments'])
    except (ValueError,KeyError,TypeError,IndexError) as exc:errors.append(dict(code='CHECKPOINT_INVALID',detail=str(exc)))
    result=dict(valid=not errors,diagnostics=errors)
    if include_geometry and not errors:
        result['verified_segments']=verified_segments
    return result


def verify_hold(instance, checkpoint):
    """Authenticate the recoverable prefix, then drain only begun work and hold to H."""
    from fms.validation.history import HistoryViolation

    prefix = verify_checkpoint(instance, checkpoint)
    report = dict(prefix, checkpoint_valid=prefix['valid'], nonpreemptive=True,
                  from_tick=checkpoint['timestamp'], through_tick=None,
                  horizon=instance.horizon, first_incompatible_tick=None,
                  scope='begun actions drain; custody and vehicle footprints held to horizon')
    if not prefix['valid']:
        return report
    from fms.simulation.perturbations import extended_instance
    engine = replay_prefix(extended_instance(instance, checkpoint['config']), checkpoint['trace'], checkpoint['config'])
    boundaries = {instance.horizon, *(a['end'] for a in engine.state.active.values()),
                  *(w.start for m in instance.machines for w in m.calendar)}
    try:
        for tick in sorted(t for t in boundaries if t >= checkpoint['timestamp']):
            engine.advance(tick, [])
    except HistoryViolation as exc:
        tick = exc.diagnostic['timestamp']
        report.update(valid=False, first_incompatible_tick=tick, through_tick=tick-1,
                      diagnostics=[exc.diagnostic])
    else:
        report['through_tick'] = instance.horizon
    return report


def check_observations(history,pending,trace,now):
    from fms.adapters import Observation,SimulatedVision
    vision=SimulatedVision()
    states=[trace['initial_state']]+trace['snapshots']
    for row in history:
        o=Observation.model_validate(row['observation'])
        if o.received_at>now:raise ValueError('observation delivered in future')
        if o.state['physical'] not in states or o.state['physical']['timestamp']!=o.captured_at:raise ValueError('observation is not historical physical state')
        if vision.ingest(o).model_dump(mode='json')!=row['receipt']:raise ValueError('observation receipt differs')
    for item in pending:
        o=Observation.model_validate(item)
        if o.state['physical'] not in states or o.captured_at>now or o.state['physical']['timestamp']!=o.captured_at:raise ValueError('pending observation changed history')
    return vision


def verify_execution(instance,bundle):
    diagnostics=[];temporal=None;spatial=None
    identities=dict(plan_hash=None,trace_hash=None,config_hash=None,code_snapshot=None)
    try:
        _bundle_shape(bundle)
        identities=dict(plan_hash=plan_digest(bundle['plan']),trace_hash=digest(bundle['trace']),config_hash=digest(bundle['config']),code_snapshot=bundle['trace']['code_snapshot'])
        from fms.validation.fleet import verify as timing
        from fms.validation.spatial import verify as geometry
        plan=bundle['plan'];config=bundle['config'];trace=bundle['trace']
        _snapshot_identity(plan['code_snapshot'])
        if trace['code_snapshot']!=plan['code_snapshot']:
            raise ValueError('trace and plan code snapshot differ')
        if bundle['config_hash']!=digest(config):raise ValueError('scenario identity differs')
        if instance_hash_mismatch(instance,bundle):raise ValueError('bundle instance differs')
        if trace['plan_hash']!=plan_digest(plan):raise ValueError('trace plan identity differs')
        trajectories=bundle['trajectories']
        if (trajectories['code_snapshot']!=plan['code_snapshot']
            or trajectories['instance_hash']!=instance.content_hash()
            or trajectories['horizon']!=instance.horizon):
            raise ValueError('trajectory snapshot, instance or horizon differs')
        if trajectories.get('segments')!=plan['trajectories'] or trajectories.get('trace_hash')!=digest(trace) or trajectories.get('plan_hash')!=plan_digest(plan):raise ValueError('trajectory evidence identity differs')
        # PATH_BLOCKED: no movement may START while its realized route crosses an active block.
        from fms.simulation.perturbations import realize_path_blocks,blocking
        blocks=realize_path_blocks(config)
        for ev in trace['events'] if blocks else []:
            if ev['type']=='START' and ev['action']['type'] in {'MOVE','EMPTY_MOVE'}:
                aid=ev['action']['id'];links={aid,'timeline/'+aid} if ev['action']['type']=='EMPTY_MOVE' else {aid}
                if blocking(blocks,ev['timestamp'],[s for s in plan['trajectories'] if s.get('action_id') in links]):
                    raise ValueError(f"PATH_BLOCKED: {aid} starts through a blocked path")
        world=new_jobs(instance,config,trace['events'],finished=True)
        cancelled=cancelled_jobs(config,trace['events'],float('inf'))
        # Under 'job_sequence' the plan's durations are checked with the draw events of the trace.
        delays=KeyedDelays(config,realization_events(trace['events'])) if config.get('realization_key','action')!='action' else config
        if cancelled or world is not instance:
            # The production plan covers the extended instance (NEW_JOB) minus the cancelled
            # jobs; it keeps the identity of the given instance.
            if plan['instance_hash']!=instance.content_hash():raise ValueError('plan instance differs')
            produced=type(world).model_validate(dict(world.model_dump(mode='json'),jobs=[j.model_dump(mode='json') for j in world.jobs if j.id not in cancelled]))
            temporal=timing(produced,dict(plan,instance_hash=produced.content_hash()),spatial=True,perturbations=delays)
        else:temporal=timing(instance,plan,spatial=True,perturbations=delays)
        diagnostics.extend(temporal['violations'])
        e=replay_prefix(world,trace,config)
        cancelled={jid:at for jid,at in cancelled.items() if at<=e.state.timestamp}
        if trace['status']!='COMPLETED' or _unfinished(e.state,cancelled) or e.state.active:raise ValueError('physical execution did not finish')
        e.finish(cancelled)
        if e.intervals!=bundle['physical_actions']:raise ValueError('physical action history differs')
        # Plan normalization only strips typed defaults; every physical interval must match.
        physical={a['id']:a for a in e.intervals if a['type']!='EMPTY_MOVE'}
        if set(physical)!={a['id'] for a in plan['actions']}:raise ValueError('plan/physical action coverage differs')
        for a in plan['actions']:
            if any(physical[a['id']].get(k)!=v for k,v in a.items() if k!='presence'):raise ValueError('plan rewrites physical interval '+a['id'])
        empty={a['id']:a for a in e.intervals if a['type']=='EMPTY_MOVE'}
        rows=[r for r in plan['vehicle_timeline'] if r['type']=='EMPTY_MOVE']
        if set(empty)!={r['id'] for r in rows}:raise ValueError('empty physical route coverage differs')
        for r in rows:
            if any(empty[r['id']].get(k)!=r[k] for k in ['start','end','origin','destination','vehicle_id']):raise ValueError('empty move timing changed')
        check_adapter_history(bundle['commands'],bundle['acknowledgements'],trace)
        check_fault_lifecycle(bundle,checkpoint=False)
        check_observations(bundle['observations'],bundle.get('pending_observations',[]),trace,e.state.timestamp)
        check_observed_poses(instance,bundle['observations'],bundle.get('pending_observations',[]),plan['trajectories'],config)
        for cp in bundle.get('checkpoints',[]):
            if cp['config']!=config:raise ValueError('checkpoint scenario differs')
            if cp['trace']['code_snapshot']!=plan['code_snapshot']:raise ValueError('checkpoint code snapshot differs')
            report=verify_checkpoint(instance,cp)
            diagnostics.extend(report['diagnostics'])
            prefix=cp['trace']['events']
            if trace['events'][:len(prefix)]!=prefix:raise ValueError('checkpoint prefix rewritten')
        check_audit(bundle)
        spatial=geometry(instance,dict(segments=plan['trajectories'],horizon=instance.horizon,instance_hash=instance.content_hash(),code_snapshot=plan['code_snapshot']),plan=plan)
        diagnostics.extend(spatial['diagnostics'])
    except (ValueError,KeyError,TypeError,IndexError) as exc:diagnostics.append(dict(code='PERTURBATION_HISTORY',detail=str(exc)))
    # D-05 (INV-013): arm-separation violations of the instance block execution of any plan.
    diagnostics.extend(check_arm_separation(instance))
    valid=not diagnostics
    return dict(valid=valid,executable=valid,status='SPATIOTEMPORAL_VALIDATED' if valid else 'PERTURBATION_INVALID',
        execution_profile='SPATIOTEMPORAL_VALIDATED' if valid else 'TEMPORAL_RELAXATION',geometry_validated=bool(spatial and spatial['valid']),
        instance_hash=instance.content_hash(),**identities,
        diagnostics=diagnostics,temporal_report=temporal,spatial_report=spatial,scope='seeded software simulation; serial residual heuristic; not hardware certification')


def check_prefix_geometry(instance,cp):
    """Validate begun routes through completion and stationary retained footprint to H."""
    from fms.validation.spatial import verify
    actions=[deepcopy(event['action']) for event in cp['trace']['events'] if event['type']=='START']
    active=cp['state']['active'];segments=deepcopy(cp['paths'])
    for a in actions:
        if a['type']=='EMPTY_MOVE':a['id']='timeline/'+a['id']
    # Each pending segment belongs to the active movement of its own vehicle; orphans are rejected.
    moving={a['vehicle_id'] for a in active.values() if a.get('vehicle_id') and a['type'] in {'MOVE','EMPTY_MOVE'}}
    if any(s.get('vehicle_id') not in moving for s in cp['pending_segments']):raise ValueError('pending segment without an active movement of its vehicle')
    for a in active.values():
        vid=a.get('vehicle_id')
        if not vid:continue
        if a['type'] in {'MOVE','EMPTY_MOVE'}:
            for segment in cp['pending_segments']:
                if segment['vehicle_id']!=vid:continue
                segment=deepcopy(segment)
                segment.update(action_id=a['id'] if a['type']=='MOVE' else 'timeline/'+a['id'],job_id=a.get('job_id') if a['type']=='MOVE' else None)
                segments.append(segment)
        else:
            dock=next(r['id'] for r in a['resources'] if r['kind']=='dock')
            position=next(d.position for d in instance.docks if d.id==dock)
            segments.append(_stationary(vid,position,cp['yaws'][vid],a['start'],a['end'],loaded=a['type'] in {'D','D_sink'},job_id=a.get('job_id'),action_id=a['id'],kind='SERVICE'))
    # Completed timeline is evidence too, not a trusted reconstruction cache.
    completed=[e['action'] for e in cp['trace']['events'] if e['type']=='END' and e['action'].get('vehicle_id')]
    rows=[r for r in cp['timelines'] if r['type']!='WAIT']
    by_id = {r['id']:r for r in rows}
    if len(by_id)!=len(rows) or set(by_id)!={a['id'] for a in completed}:raise ValueError('checkpoint timeline coverage differs')
    for a in completed:
        r=by_id[a['id']]
        for key in ['type','vehicle_id','start','end','mission_id']:
            if r[key]!=a.get(key):raise ValueError('checkpoint timeline action changed')
        if a['type']=='MOVE':origin={'kind':'dock','id':a['origin_dock_id']};destination={'kind':'dock','id':a['destination_dock_id']}
        elif a['type']=='EMPTY_MOVE':origin=a['origin'];destination=a['destination']
        else:
            dock=next(x['id'] for x in a['resources'] if x['kind']=='dock')
            origin=destination={'kind':'dock','id':dock}
        if r['origin']!=origin or r['destination']!=destination:raise ValueError('checkpoint timeline position changed')
    for v in instance.vehicles:
        rows=sorted([s for s in segments if s['vehicle_id']==v.id],key=lambda s:(s['start'],s['end']))
        t=0;pos=list(v.initial_position);yaw=v.initial_yaw
        for row in rows+[dict(start=instance.horizon,end=instance.horizon,type='SENTINEL')]:
            if row['start']>t:segments.append(_stationary(v.id,pos,yaw,t,row['start']))
            if row['type']=='SENTINEL':break
            t=row['end'];pos=row['end_position'];yaw=row['end_yaw']
    report=verify(instance,dict(segments=segments,horizon=instance.horizon,instance_hash=instance.content_hash(),code_snapshot=cp['trace']['code_snapshot']),
        plan=dict(instance_hash=instance.content_hash(),actions=actions,vehicle_timeline=[]),check_terminal=False)
    if not report['valid']:raise ValueError('unsafe checkpoint trajectory: '+str(report['diagnostics']))
    return segments


def yaw_differs(a,b,tol=1e-8):
    """True if yaws a and b are different orientations: wrapped angular distance in
    [-pi, pi) exceeds tol, or the distance is not a finite comparable number (NaN)."""
    from math import pi,isfinite
    d=abs(((a-b+pi)%(2*pi))-pi)
    return not (isfinite(d) and d<=tol)


def check_observed_poses(instance,history,pending,segments,config):
    from math import pi
    for o in [r['observation'] for r in history]+pending:
        category='observation';rule=config[category]
        n=int(hashlib.sha256((str(config['seed'])+':'+category+':'+o['observation_id']).encode()).hexdigest(),16)
        delay=rule['minimum']+n%(rule['maximum']-rule['minimum']+1)
        if o['received_at']!=o['captured_at']+delay:raise ValueError('observation latency differs from seeded scenario')
        if set(o['state']['poses'])!={v.id for v in instance.vehicles}:raise ValueError('observation pose coverage differs')
        for v in instance.vehicles:
            position=list(v.initial_position);yaw=v.initial_yaw;t=o['captured_at']
            for seg in sorted([s for s in segments if s['vehicle_id']==v.id],key=lambda s:(s['start'],s['end'])):
                if t<seg['start']:break
                if t>=seg['end']:position=list(seg['end_position']);yaw=seg['end_yaw'];continue
                q=(t-seg['start'])/(seg['end']-seg['start'])
                position=[x+q*(y-x) for x,y in zip(seg['start_position'],seg['end_position'])]
                yaw=seg['start_yaw']+q*((seg['end_yaw']-seg['start_yaw']+pi)%(2*pi)-pi);break
            pose=o['state']['poses'][v.id]
            validate_pose(pose)
            if any(abs(x-y)>1e-8 for x,y in zip(position,pose['position'])) or yaw_differs(yaw,pose['yaw']):raise ValueError('observation pose differs from continuous physical history')


def _snapshot_identity(value):
    if type(value) is not str or len(value)!=64 or any(c not in '0123456789abcdef' for c in value):
        raise ValueError('code snapshot must be a lowercase SHA256 identity')


def check_audit(bundle,*,instance=None,segments=None):
    """Bind controller explanations to physical records; logs cannot assert success."""
    from fms.domain.schemas import Instance
    if instance is None:instance=Instance.model_validate(bundle['instance'])
    if segments is None:segments=bundle['plan']['trajectories']
    trace=bundle['trace'];states=[trace['initial_state']]+trace['snapshots']
    checkpoints={cp['digest']:cp for cp in bundle.get('checkpoints',[])}
    # Match canonical digest(events[:n]) while serializing each event once.
    prefix_lengths = {digest([]): 0}
    stream = hashlib.sha256(b'[')
    for n, event in enumerate(trace['events'], 1):
        if n > 1:
            stream.update(b',')
        stream.update(json.dumps(event, sort_keys=True, separators=(',', ':')).encode())
        complete = stream.copy()
        complete.update(b']')
        prefix_lengths[complete.hexdigest()] = n
    for record in bundle.get('replans',[]):
        # Restored runs also retain the original checkpoint's entire prefix in the new trace.
        cp=checkpoints.get(record['checkpoint_digest'])
        count=prefix_lengths.get(record['prefix_digest'])
        if count is None:raise ValueError('replan prefix hash differs')
        prefix=trace['events'][:count]
        if any(event['timestamp']>record['timestamp'] for event in prefix):raise ValueError('replan prefix comes from future')
        basis=record['observation_basis']
        if basis not in states:raise ValueError('replan observation basis changed')
        # Both public callers already reconstructed all vision receipts. A stale
        # or duplicate delivery never replaces the last accepted observation.
        # At equal ticks a restored decision can precede a later physical START
        # and its immediate capture. Such a capture is outside this event prefix.
        prefix_started={e['action']['id'] for e in prefix if e['type']=='START'}
        prefix_ended={e['action']['id'] for e in prefix if e['type']=='END'}
        observed=next((row['observation'] for row in reversed(bundle['observations'])
            if row['receipt']['status']=='accepted' and row['observation']['received_at']<=record['timestamp']
            and set(row['observation']['state']['physical']['completed'])<=prefix_ended
            and set(row['observation']['state']['physical']['active'])<=prefix_started),None)
        expected_basis=observed['state']['physical'] if observed else trace['initial_state']
        if (basis!=expected_basis or record['captured_at']!=(observed['captured_at'] if observed else None)
            or record['received_at']!=(observed['received_at'] if observed else None)):
            raise ValueError('replan basis was not the latest observation received at decision time')
        known_started=set(basis['completed'])|set(basis['active']);known_ended=set(basis['completed'])
        # The record ends at its immutable checkpoint prefix, not at later execution.
        expected=[event for event in prefix if (event['type']=='START' and event['action']['id'] not in known_started) or (event['type']=='END' and event['action']['id'] not in known_ended)]
        if expected!=record['reconciled_events']:raise ValueError('reconciliation event suffix differs')
        if record['preserved_state'] not in states or record['actual_state'] not in states:raise ValueError('replan state not in physical history')
        if record['preserved_state']!=record['actual_state']:raise ValueError('replan changed preserved state')
        if (set(record['actual_state']['completed'])!=prefix_ended
            or set(record['actual_state']['active'])!=prefix_started-prefix_ended):
            raise ValueError('replan state does not correspond to its exact event prefix')
        if record['preserved_active']!=record['preserved_state']['active']:raise ValueError('replan releases begun action')
        if record['timestamp']!=record['actual_state']['timestamp']:raise ValueError('replan timestamp differs')
        check_observed_poses(instance,[],[dict(observation_id='audit',captured_at=record['preserved_state']['timestamp'],received_at=record['preserved_state']['timestamp'],state=dict(poses=record['poses']))],segments,dict(seed=0,observation=dict(minimum=0,maximum=0)))
        if cp is not None:
            if record['preserved_state']!=cp['state'] or record['poses']!=cp['poses'] or prefix!=cp['trace']['events']:raise ValueError('replan checkpoint binding differs')
    for record in bundle.get('safe_stops',[]):
        if record['state'] not in states or record['timestamp']!=record['state']['timestamp']:raise ValueError('safe stop invents state')
        if not record.get('nonpreemptive'):raise ValueError('safe stop cannot cancel active actions')
        check_observed_poses(instance,[],[dict(observation_id='audit',captured_at=record['timestamp'],received_at=record['timestamp'],state=dict(poses=record['poses']))],segments,dict(seed=0,observation=dict(minimum=0,maximum=0)))
        if 'retained_state' in record:
            if record['retained_state'] not in states or record['drained_at']!=record['retained_state']['timestamp']:raise ValueError('safe stop custody changed')
            drain=max([record['timestamp']]+[a['end'] for a in record['state']['active'].values()])
            if record['drained_at']!=drain or record['retained_state']['active']:
                raise ValueError('safe stop did not drain exactly the begun work')
    commands={c['order_id']:c for c in bundle['commands']}
    for record in bundle.get('retries',[]):
        command=commands[record['order_id']]
        statuses=[a for a in bundle['acknowledgements'] if a['order_id']==record['order_id'] and a['timestamp']<=record['timestamp']]
        if record['timestamp']<command['issued_at'] or not any(a['status']==record['reconciled_status'] for a in statuses):raise ValueError('retry reconciliation differs')
        if record['reason']=='ack_lost' and record['reconciled_status'] not in {'started','completed','failed'}:raise ValueError('lost start acknowledgement not reconciled')


def validate_pose(pose):
    from math import isfinite
    if not isinstance(pose,dict) or set(pose)!={'position','yaw'}:raise ValueError('pose needs position and yaw')
    point=pose['position']
    if not isinstance(point,list) or len(point)!=2:raise ValueError('pose requires exactly two coordinates')
    if any(type(x) not in (int,float) or not isfinite(x) for x in point+[pose['yaw']]):raise ValueError('pose requires finite numeric coordinates and yaw')


def instance_hash_mismatch(instance,bundle):
    from fms.domain.schemas import Instance
    return Instance.model_validate(bundle['instance']).content_hash()!=instance.content_hash()


def _stationary(vid,position,yaw,start,end,*,loaded=False,job_id=None,action_id=None,kind='WAIT'):
    return dict(vehicle_id=vid,type=kind,start=start,end=end,start_position=list(position),end_position=list(position),start_yaw=yaw,end_yaw=yaw,loaded=loaded,job_id=job_id,action_id=action_id)


def _object(value,path):
    if type(value) is not dict:raise ValueError(path+' must be an object')
    return value


def _array(value,path):
    if type(value) is not list:raise ValueError(path+' must be an array')
    return value


def _text(value,path,nullable=False):
    if nullable and value is None:return
    if type(value) is not str or not value:raise ValueError(path+' must be a nonempty string')


def _tick(value,path):
    if type(value) is not int or value<0:raise ValueError(path+' must be a nonnegative integer tick')


def _location_shape(value,path):
    _object(value,path)
    for key in ('kind','id'):_text(value[key],path+'.'+key)


def _action_shape(value,path):
    _object(value,path)
    for key in ('id','type'):_text(value[key],path+'.'+key)
    for key in ('start','end'):_tick(value[key],path+'.'+key)
    for key in ('origin','destination'):_location_shape(value[key],path+'.'+key)
    for resource in _array(value['resources'],path+'.resources'):_location_shape(resource,path+'.resources[]')
    for key in ('job_id','vehicle_id','mission_id','operation_id','machine_id','origin_dock_id','destination_dock_id'):
        if key in value:_text(value[key],path+'.'+key,nullable=True)


def _state_shape(value,path):
    _object(value,path);_tick(value['timestamp'],path+'.timestamp')
    for name in ('pieces','vehicles','machines','arms','buffers','active'):_object(value[name],path+'.'+name)
    for identity in _array(value['completed'],path+'.completed'):_text(identity,path+'.completed[]')
    for row in value['pieces'].values():
        _object(row,path+'.piece');_location_shape(row['location'],path+'.piece.location')
        _text(row['stage'],path+'.piece.stage');_text(row['machine'],path+'.piece.machine',nullable=True)
        for key in ('index','ready'):_tick(row[key],path+'.piece.'+key)
    for row in value['vehicles'].values():
        _object(row,path+'.vehicle');_location_shape(row['location'],path+'.vehicle.location')
        _tick(row['ready'],path+'.vehicle.ready')
        for key in ('cargo','mission','active'):_text(row[key],path+'.vehicle.'+key,nullable=True)
    for name in ('machines','arms'):
        for owner in value[name].values():_text(owner,path+'.'+name+'[]',nullable=True)
    for row in value['buffers'].values():
        _object(row,path+'.buffer')
        for name in ('pieces','reservations'):
            for identity in _array(row[name],path+'.buffer.'+name):_text(identity,path+'.buffer.'+name+'[]')
    for row in value['active'].values():_action_shape(row,path+'.active[]')


def _trace_shape(value,path):
    from fms.domain.trace import SimulationTrace
    _object(value,path);SimulationTrace.model_validate(value)
    _state_shape(value['initial_state'],path+'.initial_state')
    for row in _array(value['snapshots'],path+'.snapshots'):_state_shape(row,path+'.snapshots[]')
    for row in _array(value['events'],path+'.events'):
        _object(row,path+'.event');_tick(row['timestamp'],path+'.event.timestamp');_tick(row['event_index'],path+'.event.event_index')
        if row['type'] not in ('START','END'):raise ValueError(path+' has unknown event type')
        _action_shape(row['action'],path+'.event.action')


def _poses_shape(value,path):
    for pose in _object(value,path).values():validate_pose(pose)


def _observation_shape(value,path):
    from fms.adapters import Observation
    _object(value,path);Observation.model_validate(value)
    _object(value['state'],path+'.state')
    _state_shape(value['state']['physical'],path+'.state.physical')
    _poses_shape(value['state']['poses'],path+'.state.poses')


def _history_shapes(value,path):
    from fms.adapters import HardwareCommand,Acknowledgement,ObservationReceipt
    for row in _array(value['commands'],path+'.commands'):
        _object(row,path+'.command');HardwareCommand.model_validate(row);_action_shape(row['payload'],path+'.command.payload')
    for row in _array(value['acknowledgements'],path+'.acknowledgements'):
        _object(row,path+'.acknowledgement');Acknowledgement.model_validate(row)
    for row in _array(value['observations'],path+'.observations'):
        _object(row,path+'.observation_record');_observation_shape(row['observation'],path+'.observation_record.observation')
        _object(row['receipt'],path+'.receipt');ObservationReceipt.model_validate(row['receipt'])
    for row in _array(value['pending_observations'],path+'.pending_observations'):_observation_shape(row,path+'.pending_observations[]')
    for row in _array(value['replans'],path+'.replans'):
        _object(row,path+'.replan')
        for key in ('timestamp',):_tick(row[key],path+'.replan.'+key)
        for key in ('captured_at','received_at'):
            if row[key] is not None:_tick(row[key],path+'.replan.'+key)
        for key in ('checkpoint_digest','prefix_digest','status','policy'):_text(row[key],path+'.replan.'+key)
        for key in ('observation_basis','preserved_state','actual_state'):_state_shape(row[key],path+'.replan.'+key)
        _poses_shape(row['poses'],path+'.replan.poses')
        for action in _object(row['preserved_active'],path+'.replan.preserved_active').values():_action_shape(action,path+'.replan.preserved_active[]')
        for event in _array(row['reconciled_events'],path+'.replan.reconciled_events'):
            _object(event,path+'.replan.event');_tick(event['timestamp'],path+'.replan.event.timestamp');_action_shape(event['action'],path+'.replan.event.action')
    for row in _array(value['safe_stops'],path+'.safe_stops'):
        _object(row,path+'.safe_stop');_tick(row['timestamp'],path+'.safe_stop.timestamp');_text(row['reason'],path+'.safe_stop.reason')
        _state_shape(row['state'],path+'.safe_stop.state');_poses_shape(row['poses'],path+'.safe_stop.poses')
        if type(row['nonpreemptive']) is not bool:raise ValueError(path+'.safe_stop.nonpreemptive must be boolean')
        if 'retained_state' in row:_state_shape(row['retained_state'],path+'.safe_stop.retained_state');_tick(row['drained_at'],path+'.safe_stop.drained_at')


def _checkpoint_shape(value):
    from fms.domain.observed_state import ControllerCheckpoint
    from fms.domain.spatial import SpatialSegment
    from fms.domain.fleet_solution import TimelineEntry
    from fms.simulation.perturbations import PerturbationConfig
    _object(value,'checkpoint');ControllerCheckpoint.model_validate(value)
    _trace_shape(value['trace'],'checkpoint.trace');_state_shape(value['state'],'checkpoint.state')
    _object(value['config'],'checkpoint.config');PerturbationConfig.model_validate(value['config'])
    _poses_shape(value['poses'],'checkpoint.poses')
    for name in ('paths','pending_segments'):
        for row in _array(value[name],'checkpoint.'+name):_object(row,'checkpoint.segment');SpatialSegment.model_validate(row)
    for row in _array(value['timelines'],'checkpoint.timelines'):_object(row,'checkpoint.timeline');TimelineEntry.model_validate(row)
    for identity,position in _object(value['positions'],'checkpoint.positions').items():
        validate_pose(dict(position=position,yaw=value['yaws'][identity]))
    _object(value['yaws'],'checkpoint.yaws')
    _history_shapes(value,'checkpoint')
    _retry_shapes(value,'checkpoint')
    for key in ('failure_used','stopped'):
        if type(value[key]) is not bool:raise ValueError('checkpoint.'+key+' must be boolean')


def _bundle_shape(value):
    """Validate untrusted serialized boundaries before any physical calculations.

    Shape checks supplement, never replace, independent semantic reconstruction.
    Input failures raise ValueError/KeyError/TypeError at the public boundary;
    programming errors are not hidden under a catch-all exception handler.
    """
    from fms.adapters.interfaces import json_copy
    from fms.domain.schemas import Instance
    from fms.domain.spatial_solution import SpatialSolution
    from fms.domain.spatial import Trajectories
    from fms.simulation.perturbations import PerturbationConfig
    _object(value,'bundle');json_copy(value)
    _object(value['instance'],'bundle.instance');Instance.model_validate(value['instance'])
    _object(value['plan'],'bundle.plan');SpatialSolution.model_validate(value['plan'])
    _object(value['trajectories'],'bundle.trajectories');Trajectories.model_validate(value['trajectories'])
    _object(value['config'],'bundle.config');PerturbationConfig.model_validate(value['config']);_text(value['config_hash'],'bundle.config_hash')
    _trace_shape(value['trace'],'bundle.trace');_history_shapes(value,'bundle')
    for row in _array(value['physical_actions'],'bundle.physical_actions'):_action_shape(row,'bundle.physical_actions[]')
    for row in _array(value['checkpoints'],'bundle.checkpoints'):_checkpoint_shape(row)
    _retry_shapes(value,'bundle')


def _retry_shapes(value,path):
    for row in _array(value['retries'],path+'.retries'):
        _object(row,'bundle.retry');_tick(row['timestamp'],'bundle.retry.timestamp')
        for key in ('order_id','reason','reconciled_status'):_text(row[key],'bundle.retry.'+key)


def check_fault_lifecycle(data,*,checkpoint):
    """Infer stop/failure state from the deterministic scenario and lifecycle.

    A digest cannot authenticate a rewritten flag. A pending midpoint failure is
    allowed only in an unfinished prefix and must not have been skipped on resume.
    """
    config=data['config'];commands=data['commands'];acks=data['acknowledgements']
    trace=data['trace'];now=data['timestamp'] if checkpoint else max([0]+[s['timestamp'] for s in trace['snapshots']])
    target=next((c for c in commands if c['kind']==config['fail_action_type']),None)
    failures=[ack for ack in acks if ack['status']=='failed']
    fault_records=[row for row in data['safe_stops'] if row['reason'] in {'adapter error','command rejected before physical start'}]
    repairs=[row for row in data['safe_stops'] if row['reason']=='explicit simulated repair']
    recovered_records=[row for row in data['safe_stops'] if 'recovery' in row or 'recovery_at' in row]
    if target is None:
        if failures or fault_records or repairs or recovered_records:raise ValueError('fault/repair history has no configured target command')
        used=False;stopped=False
    else:
        action=target['payload'];oid=target['order_id'];aid=target['action_id']
        due=action['start']+(action['end']-action['start'])//2 if config['fail_after_start'] else action['start']
        matching=[ack for ack in failures if ack['order_id']==oid]
        if len(failures)!=len(matching) or len(matching)>1:raise ValueError('failure does not match the first configured target order')
        used=bool(matching);stopped=used
        if not used:
            if fault_records or repairs or recovered_records:raise ValueError('repair/stop has no failed command')
            status=next(ack['status'] for ack in reversed(acks) if ack['order_id']==oid)
            active=trace['snapshots'][-1]['active'] if trace['snapshots'] else {}
            if not checkpoint or not config['fail_after_start'] or aid not in active or status!='started' or now>due:
                raise ValueError('configured fault was skipped instead of retained as a pending transition')
        else:
            failure=matching[0]
            if failure['timestamp']!=due:raise ValueError('configured fault timestamp differs')
            if len(fault_records)!=1:raise ValueError('failure requires exactly one physical fault record')
            fault=fault_records[0]
            reason='adapter error' if config['fail_after_start'] else 'command rejected before physical start'
            if fault.get('order_id')!=oid or fault['reason']!=reason or fault['timestamp']!=due:raise ValueError('fault record is not linked to the configured order')
            started=[event for event in trace['events'] if event['type']=='START' and event['action']['id']==aid]
            if bool(started)!=config['fail_after_start']:raise ValueError('fault start phase differs from configured scenario')
            if not config['fail_after_start'] and (aid in fault['state']['active'] or aid in fault['state']['completed']):raise ValueError('pre-start failure has a physical effect')
            drain=action['end'] if config['fail_after_start'] else action['start']
            ended=any(event['type']=='END' and event['action']['id']==aid for event in trace['events'])
            drained=ended if config['fail_after_start'] else True
            if drained:
                if fault.get('drained_at')!=drain or 'retained_state' not in fault:raise ValueError('drained fault has no retained-state reconciliation')
            elif 'drained_at' in fault or 'retained_state' in fault:raise ValueError('fault claims completion before physical drain')
            repair_time=None
            if recovered_records:
                if recovered_records!=[fault] or not config['recover'] or not drained or fault.get('recovery_at')!=drain or fault.get('recovery')!='explicit configured simulated repair; custody retained':
                    raise ValueError('configured recovery marker is not supported by fault/drain history')
                repair_time=drain
            elif config['recover'] and drained:raise ValueError('configured recovery transition was skipped')
            if repairs:
                if len(repairs)!=1 or repair_time is not None:raise ValueError('duplicate or redundant repair transition')
                repair=repairs[0]
                if repair.get('order_id')!=oid or not drained or repair['timestamp']<drain or repair['timestamp']>now:raise ValueError('explicit repair is not after the failed command drain')
                repair_time=repair['timestamp']
            stopped=repair_time is None
            target_index=commands.index(target)
            later_ids={c['action_id'] for c in commands[target_index+1:]}
            for event in trace['events']:
                if event['type']=='START' and event['action']['id'] in later_ids:
                    if stopped or event['timestamp']<repair_time:raise ValueError('new work started while an unrepaired fault inhibited execution')
            if not checkpoint and stopped:raise ValueError('completed execution still has an unrepaired fault')
    if checkpoint and (data['failure_used']!=used or data['stopped']!=stopped):
        raise ValueError('checkpoint failure_used/stopped flags differ from fault and repair history')
