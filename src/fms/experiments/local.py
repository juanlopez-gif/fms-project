"""Spatial local dispatcher: engine intents and real reserved paths, without CP.

Actions are serial, selected by longest waiting piece and nearest currently
feasible empty route. This intentionally conservative heuristic may stall;
continuous verification is mandatory, and stalls never prove infeasibility.
"""
from copy import deepcopy
from math import dist, isfinite
import time
import ortools
from fms.simulation.engine import Engine, Violation, ticks, loc, validate_event_budget
from fms.simulation.policy_interface import delivery_request, get_policy, record, resolve, static_data
from fms.routing.graph import build_graph, endpoint_positions
from fms.routing.reservations import ReservationTable, route, stationary
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import bundle_metrics

# ADR D-10: S1 decisions come from named, versioned policies fed with the observed view.
PICK = get_policy('pick', 'oldest_request')
VEHICLE = get_policy('vehicle', 'nearest_free')


def coordinated_arm_seed(instance,root,max_seconds):
    """Optimize a production relaxation to choose/sequence shared arm services.

    This is an arm-dispatch coordination heuristic, not a spatial lower bound.
    The spatial dispatcher still checks each selected service and all routes.
    """
    from ortools.sat.python import cp_model
    from fms.scheduling.handling_model import build_model
    from fms.orchestration.solver_budget import budgeted_solve
    built=build_model(instance,fleet=True,spatial=True)
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=min(instance.solver_config.max_time_seconds,max_seconds)
    solver.parameters.num_search_workers=instance.solver_config.workers
    solver.parameters.random_seed=instance.solver_config.random_seed
    outcome=budgeted_solve(solver,built.model,root=root)
    status=solver.status_name(outcome.status)
    actions=[]
    if status in {'OPTIMAL','FEASIBLE'}:
        for selected,row in built.exports:
            if solver.value(selected):actions.append({k:solver.value(v) if k in {'start','end'} else deepcopy(v) for k,v in row.items()})
    return dict(actions=actions,metadata=dict(status=status,solver_invoked=outcome.invoked,
        effective_solver_time_limit=outcome.allowance_seconds,runtime=solver.wall_time if outcome.invoked else 0.,
        purpose='optimized production arm choices/priorities; no spatial bound'))


def goal_held(instance, vehicle_id, goal, segments, tick):
    """D-04 GOAL_HELD (amendment P13-T10): True if ``goal`` (the destination endpoint position) is within
    ``r_v + r_w + tolerance`` of a stationary reservation of another AMR ``w`` that starts at or before
    ``tick`` and lasts to the horizon. Any arrival at T in [tick, horizon] ends with a hold at ``goal`` that
    meets that reservation on a closed common interval, so ``route`` can never return FOUND: the answer
    "not found" is a proof, not a heuristic. The vehicle's own reservations never count."""
    radii={v.id:v.profile.radius+v.profile.margin for v in instance.vehicles}
    tolerance=max(1e-8,instance.spatial_config.tolerance)
    for s in segments:
        w=s['vehicle_id']
        if w==vehicle_id or s['start']>tick or s['end']<instance.horizon or s['start_position']!=s['end_position']:continue
        if dist(goal,s['start_position'])<=radii[vehicle_id]+radii[w]+tolerance:return True
    return False


# Units reserved below the limit of a deterministic budget: a route or graph search may count a few
# units past its deadline before it stops, and published usage must never exceed the limit.
WORK_RESERVE = 8

# D-04 S1 (P17-T09e): units charged to the work clock per trace event (plus one) each time the
# controller prepares a dispatched action (Engine copies and prefix geometry check grow with the trace).
PREP_WORK_UNITS_PER_EVENT = 20


def dispatch(instance, *, code_snapshot=None, root=None, max_seconds=10.,
             max_events=100000, admission='local', arms='local', controller=None, work_budget=None,
             pick_policy='oldest_request', vehicle_policy='nearest_free'):
    """Local dispatch. ``pick_policy`` names the registered pick policy (default ``oldest_request``,
    the module attribute ``PICK`` read at call time) and ``vehicle_policy`` the vehicle policy (default
    ``nearest_free``, the module attribute ``VEHICLE`` read at call time); an unknown name raises ``ValueError``. With ``work_budget`` (D-04 S1) the deadline is ``work_budget`` units of the
    deterministic work clock (``fms.routing.work_budget``) counted from the start of this call, one more
    unit per decision iteration; ``max_seconds`` then decides nothing, graphs are built without the
    cross-run cache and the receipt publishes ``budget = {type, unit, limit, used, max_events}``."""
    if isinstance(max_seconds,bool) or not isfinite(max_seconds) or max_seconds<0:
        raise ValueError('max_seconds must be finite and nonnegative')
    pick=PICK if pick_policy=='oldest_request' else get_policy('pick',pick_policy)
    vehicle=resolve('vehicle',vehicle_policy,'nearest_free',VEHICLE)
    if work_budget is None:
        return _dispatch(instance,code_snapshot=code_snapshot,root=root,max_seconds=max_seconds,max_events=max_events,
                         admission=admission,arms=arms,controller=controller,work=None,pick=pick,vehicle=vehicle)
    from fms.routing import work_budget as clock
    if isinstance(work_budget,bool) or not isinstance(work_budget,int) or work_budget<=0:
        raise ValueError('work_budget must be a positive integer number of work units')
    if arms=='coordinated':
        raise ValueError('coordinated arms use a CP-SAT wall-time seed; unsupported with work_budget')
    with clock.session():
        base=clock.used()
        receipt=_dispatch(instance,code_snapshot=code_snapshot,root=root,max_seconds=max_seconds,max_events=max_events,
                          admission=admission,arms=arms,controller=controller,work=(clock,base+max(0,work_budget-WORK_RESERVE)),pick=pick,vehicle=vehicle)
        used=clock.used()-base
    if used>work_budget:
        raise RuntimeError(f'deterministic budget overrun: {used} > {work_budget} work units')
    receipt['budget']=dict(type=clock.BUDGET_TYPE,unit=clock.BUDGET_UNIT,limit=work_budget,used=used,max_events=max_events)
    return receipt


def _dispatch(instance, *, code_snapshot, root, max_seconds, max_events, admission, arms, controller, work, pick, vehicle):
    validate_event_budget(max_events)
    if admission not in {'local','advance'} or arms not in {'local','coordinated'}:
        raise ValueError('unknown admission/arm policy')
    if code_snapshot is None:
        from fms.orchestration.snapshot import build_snapshot
        code_snapshot=build_snapshot()
    started=time.monotonic()
    if work is None:
        clock=time.monotonic;deadline=started+max(0,max_seconds)
        def tick():pass
    else:
        # Deterministic: deadline and clock in nominal seconds of the work counter (never wall time).
        wb,limit=work
        clock=lambda:wb.used()/wb.UNITS_PER_SECOND;deadline=limit/wb.UNITS_PER_SECOND
        def tick():
            if wb.used()<limit:wb.charge(1)
    e=controller.engine if controller is not None else Engine(instance,mode='policy',code_snapshot=code_snapshot,spatial=True)
    used_ids=[a['id'] for a in e.intervals+list(e.state.active.values())]
    if controller is not None:used_ids += [c['action_id'] for c in controller.hardware.commands()]
    counter=max([int(aid.split('/')[-1]) for aid in used_ids if aid.startswith('policy/')]+[0])
    if controller is not None:
        counter = max(counter, controller.dispatch_counter)
        controller.dispatch_counter = counter
    decisions=[];routes={};graphs={};paths=[];timelines=[]
    yaws={v.id:v.initial_yaw for v in instance.vehicles}
    positions={v.id:list(v.initial_position) for v in instance.vehicles}
    if controller is not None:
        paths=controller.paths;timelines=controller.timelines
        positions=controller.positions;yaws=controller.yaws

    m_capacity={b.id:b.capacity for b in instance.buffers}
    static=static_data(instance)
    seed=None;rank={};selected_arms={};advance_slots={};intent_targets={}
    receipt=dict(status='UNKNOWN',objective=None,movement=None,executable=False,
        cache_hit=False,solver_status=None,best_bound=None,gap=None,metrics=None,
        evidence={},method='local_dispatch',diagnostics=[],decisions=decisions,
        policy=dict(admission=admission,arms=arms),policies=record(pick,vehicle),budget=dict(wall_seconds=max_seconds,max_events=max_events),solver_runtime=0.)
    if instance.layout.source_dock_id is None or instance.layout.sink_dock_id is None:
        # INV-011: without explicit source and sink docks no route can be built; declare it, run nothing.
        receipt.update(status='UNSUPPORTED',diagnostics=['explicit source and sink docks required'],elapsed=time.monotonic()-started)
        return receipt
    if arms=='coordinated' and max_seconds>0:
        seed=coordinated_arm_seed(instance,root,max(1e-6,deadline-time.monotonic()))
        receipt['coordination_seed']=seed
        receipt['solver_runtime']=seed['metadata']['runtime']
        for a in seed['actions']:
            key=(a['job_id'],a.get('operation_id'),a['type'])
            rank[key]=a['start']
            ar=[r['id'] for r in a['resources'] if r['kind']=='arm']
            if ar:selected_arms[key]=ar[0]
        if not seed['actions']:
            receipt.update(status='TIMEOUT' if seed['metadata']['status']=='UNKNOWN' else 'UNKNOWN',diagnostics=['arm coordination seed unavailable'],elapsed=time.monotonic()-started)
            return receipt
    def route_duration(vid,mode,origin,destination):
        key=(e.state.timestamp,vid,mode,origin['kind'],origin['id'],destination['kind'],destination['id'])
        if key not in routes:
            v=e.vs[vid]
            if clock()>=deadline:return None
            holds=[stationary(other.id,positions[other.id],yaws[other.id],e.state.timestamp,instance.horizon)
                   for other in instance.vehicles if other.id!=vid]
            goal=endpoint_positions(instance,v).get(destination['kind']+':'+destination['id'])
            if work is not None and goal is not None and goal_held(instance,vid,goal,holds,e.state.timestamp):
                # D-04 S1 (work_budget only): a search that cannot succeed costs 1 unit, never a search.
                work[0].charge(1)
                routes[key]=dict(status='GOAL_HELD',segments=[],duration=None,executable=False,expanded_states=0,
                                 reservation_conflicts=0,diagnostics=['destination held to the horizon by a stopped AMR'])
                return None
            if vid not in graphs:graphs[vid]=build_graph(instance,v,deadline=deadline,use_cache=work is None)
            endpoint=next((item for item in [*instance.docks,*instance.parking_slots] if item.id==destination['id']),None)
            end_yaw=endpoint.yaw if endpoint is not None else None
            found=route(instance,v,origin['kind']+':'+origin['id'],destination['kind']+':'+destination['id'],
                reservations=ReservationTable(instance,holds),start_time=e.state.timestamp,start_yaw=yaws[vid],
                loaded=mode=='loaded',end_yaw=end_yaw,graph=graphs[vid],max_seconds=max(0,deadline-clock()))
            routes[key]=found
        found=routes[key]
        return found['duration'] if found['status']=='FOUND' else None
    e.duration=route_duration
    def action(kind,jid,origin,dest,resources,duration,**kw):
        nonlocal counter
        counter+=1;t=e.state.timestamp
        return dict(id=f'policy/{counter}',type=kind,job_id=jid,origin=origin,destination=dest,resources=[dict(kind=k,id=v) for k,v in resources],start=t,end=t+duration,operation_id=None,machine_id=None,mission_id=None,vehicle_id=None,origin_dock_id=None,destination_dock_id=None,**kw)
    # dict update avoids duplicate keyword defaults for fields selected below.
    def make(kind,jid,origin,dest,resources,duration,**kw):
        a=action(kind,jid,origin,dest,resources,duration);a.update(kw);return a
    view=e.state
    def cancelled():
        # JOB_CANCELLED orders are known from their tick on, never before.
        return controller.cancelled() if controller is not None else {}
    def candidates(jid):
        # Controller mode enumerates on its observed belief, never on Engine state.
        p=view.pieces[jid];j=e.jobs[jid];k=p['stage'];idx=p['index'];t=view.timestamp
        if k=='DONE' or t<p['ready'] or jid in cancelled():return []
        mid=f'{jid}/mission/{idx}';at=p['location'];out=[]
        if k in {'C_source','C'}:
            if admission=='advance' and idx<len(j.operations):
                targets=[e.ms[a.machine_id] for a in j.operations[idx].alternatives]
                targets=[m for m in targets if len(view.buffers[m.in_buffer]['reservations'])+sum(b==m.in_buffer for b in advance_slots.values())<m_capacity[m.in_buffer]]
                if not targets:
                    decisions.append(dict(kind='ADVANCE_ADMISSION_BLOCK',job_id=jid,timestamp=t));return []
                intent_targets[jid]=sorted(targets,key=lambda m:m.id)[0].in_buffer
            m=e.ms[p['machine']] if k=='C' else None;dock=m.dock if m else instance.layout.source_dock_id
            options=[]
            for vid,v in view.vehicles.items():
                duration=e.duration(vid,'empty',v['location'],loc('dock',dock))
                if v['cargo'] is None and v['mission'] is None and v['active'] is None and t>=v['ready'] and j.load_class in e.vs[vid].compatible_load_classes and duration is not None:options.append((duration,vid))
            for duration,vid in vehicle(view,options,instance=delivery_request(instance,dock,j,idx,e.unit)):
                v=view.vehicles[vid]
                if v['location']!=loc('dock',dock) or duration>0:out.append(make('EMPTY_MOVE',None,v['location'],loc('dock',dock),[('vehicle',vid)],duration,vehicle_id=vid));continue
                points=[instance.layout.source,e.ds[dock].position] if m is None else [e.bs[m.out_buffer].position,e.ds[dock].position]
                for rid,r in sorted(e.rs.items()):
                    if (r.serves_source if m is None else m.id in r.compatible_machines) and all(dist(r.position,x)<=r.reach+1e-9 for x in points):
                        out.append(make(k,jid,at,loc('vehicle',vid),[('vehicle',vid),('dock',dock),('arm',rid)],ticks(r.service_duration,e.unit),vehicle_id=vid,mission_id=mid,machine_id=m.id if m else None,operation_id=j.operations[idx-1].id if m else None))
        elif k=='MOVE':
            vid=at['id'];v=view.vehicles[vid]
            targets=[(None,instance.layout.sink_dock_id)] if idx==len(j.operations) else [(e.ms[x.machine_id],e.ms[x.machine_id].dock) for x in j.operations[idx].alternatives]
            for m,dock in sorted(targets,key=lambda pair:pair[1]):
                if admission=='advance' and m is not None and advance_slots.get(jid)!=m.in_buffer:
                    decisions.append(dict(kind='ADVANCE_ADMISSION_BLOCK',job_id=jid,buffer_id=m.in_buffer,timestamp=t));continue
                duration=e.duration(vid,'loaded',v['location'],loc('dock',dock))
                if duration is not None:out.append(make(k,jid,at,at,[('vehicle',vid)],duration,vehicle_id=vid,mission_id=mid,origin_dock_id=v['location']['id'],destination_dock_id=dock))
        else:
            if k=='D':
                vid=at['id'];where=view.vehicles[vid]['location'];machines=[e.ms[x.machine_id] for x in j.operations[idx].alternatives if loc('dock',e.ms[x.machine_id].dock)==where]
            elif k=='D_sink':vid=at['id'];machines=[None]
            else:vid=None;machines=[e.ms[p['machine']]]
            for m in machines:
                if k=='PROCESS':
                    duration=ticks(next(x.duration for x in j.operations[idx].alternatives if x.machine_id==m.id),e.unit)
                    out.append(make(k,jid,at,at,[('machine',m.id)],duration,machine_id=m.id,operation_id=j.operations[idx].id));continue
                dock=instance.layout.sink_dock_id if m is None else m.dock
                dest=loc('sink','sink') if k=='D_sink' else loc('buffer',m.in_buffer) if k=='D' else loc('machine',m.id) if k=='L' else loc('buffer',m.out_buffer)
                points=[e.ds[dock].position,instance.layout.sink] if k=='D_sink' else [e.ds[dock].position,e.bs[m.in_buffer].position] if k=='D' else [e.bs[m.in_buffer].position,m.position] if k=='L' else [m.position,e.bs[m.out_buffer].position]
                for rid,r in sorted(e.rs.items()):
                    if (r.serves_sink if m is None else m.id in r.compatible_machines) and all(dist(r.position,x)<=r.reach+1e-9 for x in points):
                        if k=='L':
                            # Serial policy admits a machine only if its selected
                            # load, process and a feasible withdrawal fit before
                            # the next unavailable window. This is local safety,
                            # not a promise that an OUT slot will remain free.
                            process=ticks(next(x.duration for x in j.operations[idx].alternatives if x.machine_id==m.id),e.unit)
                            retire=[ticks(ar.service_duration,e.unit) for ar in e.rs.values() if m.id in ar.compatible_machines and all(dist(ar.position,x)<=ar.reach+1e-9 for x in [m.position,e.bs[m.out_buffer].position])]
                            if not retire:continue
                            completion=t+ticks(r.service_duration,e.unit)+process+min(retire)
                            if any(t<w.end and w.start<completion for w in m.calendar):continue
                        resources=[('arm',rid)]+([('vehicle',vid),('dock',dock)] if vid else [('machine',m.id)])
                        out.append(make(k,jid,at,dest,resources,ticks(r.service_duration,e.unit),vehicle_id=vid,mission_id=mid if vid else None,machine_id=m.id if m else None,operation_id=j.operations[idx].id if m else None))
        return out
    def commit(a):
        """Commit only an engine-admissible intent and its already reserved route."""
        if len(e.trace.events) + 2 > max_events:
            raise TimeoutError('START/END pair exceeds event budget')
        if controller is not None:
            controller.dispatch_counter = counter
        old=deepcopy(e.state);ne=len(e.trace.events);ns=len(e.trace.snapshots);ni=len(e.intervals)
        vid=a.get('vehicle_id');kind=a['type'];origin=deepcopy(old.vehicles[vid]['location']) if vid else None
        try:
            if controller is None:
                e.advance(a['start'],[a])
                if a['end']>a['start']:e.advance(a['end'],[])
            else:
                movement=None
                if kind in {'MOVE','EMPTY_MOVE'}:
                    dest=a['destination'] if kind=='EMPTY_MOVE' else loc('dock',a['destination_dock_id'])
                    key=(a['start'],vid,'loaded' if kind=='MOVE' else 'empty',origin['kind'],origin['id'],dest['kind'],dest['id'])
                    movement=deepcopy(routes[key]['segments'])
                if work is not None:
                    wb.charge(min(PREP_WORK_UNITS_PER_EVENT*(len(e.trace.events)+1),max(0,limit-wb.used())))
                a=controller.execute(a,movement)
        except Violation:
            e.state=old;del e.trace.events[ne:];del e.trace.snapshots[ns:];del e.intervals[ni:]
            raise
        if vid:
            destination=deepcopy(e.state.vehicles[vid]['location'])
            if kind in {'MOVE','EMPTY_MOVE'}:
                mode='loaded' if kind=='MOVE' else 'empty'
                key=(a['start'],vid,mode,origin['kind'],origin['id'],destination['kind'],destination['id'])
                found=routes[key]
                # With a controller the recorded trajectory is the realized one.
                segments=deepcopy(controller.realized_movement if controller is not None else found['segments'])
                for segment in segments:
                    segment.update(action_id=a['id'] if kind=='MOVE' else 'timeline/'+a['id'],job_id=a['job_id'] if kind=='MOVE' else None)
                paths.extend(segments);yaws[vid]=found['end_yaw']
                positions[vid]=list(endpoint_positions(instance,e.vs[vid])[destination['kind']+':'+destination['id']])
            else:
                paths.append(stationary(vid,positions[vid],yaws[vid],a['start'],a['end'],loaded=kind in {'D','D_sink'},action_id=a['id'],job_id=a['job_id'],kind='SERVICE'))
            timelines.append(dict(id=a['id'],type=kind,vehicle_id=vid,mission_id=a.get('mission_id'),
                action_id=a['id'] if kind!='EMPTY_MOVE' else None,start=a['start'],end=a['end'],origin=origin,destination=destination,loaded=kind in {'MOVE','D','D_sink'}))
        if controller is not None:
            controller.persist_completion()
        if admission=='advance':
            if kind in {'C','C_source'} and a['job_id'] in intent_targets:
                advance_slots[a['job_id']]=intent_targets.pop(a['job_id'])
                decisions.append(dict(kind='ADVANCE_RESERVE',job_id=a['job_id'],buffer_id=advance_slots[a['job_id']],timestamp=a['start']))
            elif kind=='D':advance_slots.pop(a['job_id'],None)
        decisions.append(dict(kind='DISPATCH',timestamp=a['start'],action_type=kind,job_id=a.get('job_id'),vehicle_id=vid,
            arm_ids=[r['id'] for r in a['resources'] if r['kind']=='arm'],ready=old.pieces[a['job_id']]['ready'] if a.get('job_id') else None))
    status='COMPLETED';blockers=[]
    try:
        if controller is not None:
            if len(e.trace.events) + len(e.state.active) > max_events:
                raise TimeoutError('resumed prefix and its pending completions exceed event budget')
            controller.finish_active()
        e.check_conservation({'id':'initial_state','job_id':'all'})
        def observe():
            # None: an own completion is not yet observed; only waiting can help.
            nonlocal view
            if controller is None:view=e.state;return view
            controller.deliver();view=controller.belief();return view
        def wait(t,belief):
            future={p['ready'] for p in belief.pieces.values() if p['ready']>t}|{v['ready'] for v in belief.vehicles.values() if v['ready']>t} if belief else set()
            future|={w.end for m in instance.machines for w in m.calendar if w.end>t} if belief else set()
            if controller is not None:future|={o['received_at'] for o in controller.pending_observations if o['received_at']>t}
            future=sorted(future)
            if controller is not None and controller.resume_world(t,future[0] if future else None):
                # Resume on the world's observation, not on the hidden window end.
                now=e.state.timestamp
                return True if any(o['received_at']<=now for o in controller.pending_observations) or now in controller.cancelled().values() or now in controller.arrived().values() else wait(now,belief)
            if not future or future[0]>instance.horizon:return False
            e.advance(future[0],[])
            return True
        while True:
            while observe() is None or not all(p['stage']=='DONE' or jid in cancelled() for jid,p in view.pieces.items()):
                if controller is not None and controller.stopped:status='SAFE_STOP';break
                tick()
                if clock()>=deadline:status='TIMEOUT';break
                progressed=False;blockers=[]
                pending=pick(view,view.pieces.items(),instance=static) if view is not None else []
                intents=[]
                for jid,p in pending:
                    for a in candidates(jid):
                        key=(a.get('job_id'),a.get('operation_id'),a['type'])
                        ar=[r['id'] for r in a['resources'] if r['kind']=='arm']
                        if arms=='coordinated' and ar and selected_arms.get(key)!=ar[0]:continue
                        intents.append((rank.get(key,float('inf')) if arms=='coordinated' else 0,a))
                if arms=='coordinated':
                    # Preserve local non-arm intent positions; reorder only competing
                    # arm services using the genuine production coordination seed.
                    services=iter(sorted([pair for pair in intents if any(r['kind']=='arm' for r in pair[1]['resources'])],key=lambda pair:pair[0]))
                    intents=[next(services) if any(r['kind']=='arm' for r in pair[1]['resources']) else pair for pair in intents]
                for _,a in intents:
                    try:commit(a)
                    except Violation as exc:
                        blockers.append(exc.diagnostic)
                        if controller is not None and exc.diagnostic['code']=='ADAPTER_FAILURE' and not controller.stopped:
                            # A repaired rejected order is terminal; re-enumerate a new intent ID.
                            progressed=True;break
                        continue
                    progressed=True;break
                if progressed:continue
                if controller is not None and controller.stopped:
                    status='SAFE_STOP'
                    break
                if wait(e.state.timestamp,view):continue
                # D-04 (amendment P13-T10): only searches of the stop tick decide a TIMEOUT.
                now=e.state.timestamp
                status='TIMEOUT' if clock()>=deadline or any(k[0]==now and r['status']=='BUDGET_EXHAUSTED' for k,r in routes.items()) else 'UNKNOWN'
                if status=='UNKNOWN' and controller is not None and not controller.pending_observations and not controller.awaiting():
                    # No future event can resume the world and every observation is
                    # delivered: certify a custody cycle on the physical state (P-26),
                    # else a cycle of docks held by stopped AMRs (dock_wait, D-04).
                    from fms.simulation.diagnostics import classify_dispatch_wait, dock_wait_certificate
                    left=sorted(jid for jid,p in e.state.pieces.items() if p['stage']!='DONE' and jid not in cancelled())
                    proof=classify_dispatch_wait(e,left,exclude=cancelled())
                    if proof['status']=='DEADLOCK':
                        status='DEADLOCK';blockers=blockers+[proof];receipt['certificate']=proof
                    else:
                        from fms.validation.order_deadlock import verify_dock_deadlock
                        certificate=dock_wait_certificate(e,instance,positions,left,exclude=cancelled())
                        checked=verify_dock_deadlock(instance,certificate,controller.checkpoint())
                        if checked['valid']:
                            status='DEADLOCK';blockers=blockers+[certificate];receipt['certificate']=certificate
                        else:blockers=blockers+[dict(code='DOCK_WAIT_REJECTED',detail=checked['diagnostics'])]
                break
            if status=='COMPLETED':
                for vid in list(e.state.vehicles):
                    parking=e.vs[vid].terminal_parking_id
                    if parking and any(a.get('vehicle_id')==vid for a in e.intervals):
                        # Terminal parking also waits to observe the last unload.
                        while observe() is None:
                            if not wait(e.state.timestamp,None):raise Violation('OBSERVATION','no observation can reveal the last completion before the horizon','parking',vid,e.state.timestamp)
                        v=view.vehicles[vid]
                        from fms.validation.yaw import within_yaw_tolerance
                        dest = loc('parking', parking)
                        slot = next(p for p in instance.parking_slots if p.id == parking)
                        if (v['location'] == dest and dist(positions[vid], slot.position) <= instance.spatial_config.tolerance
                                and (slot.yaw is None or within_yaw_tolerance(yaws[vid], slot.yaw, slot.yaw_tolerance))):
                            continue
                        duration=route_duration(vid,'empty',v['location'],dest)
                        if duration is None:status='UNKNOWN';break
                        commit(make('EMPTY_MOVE',None,v['location'],dest,[('vehicle',vid)],duration,vehicle_id=vid))
            # World: a NEW_JOB order still to come keeps the execution open; the idle
            # dispatcher (already parked) only waits and is woken at the arrival tick.
            if status!='COMPLETED' or controller is None or not controller.awaiting():break
            if not wait(e.state.timestamp,None):status='UNKNOWN';break
    except Violation as exc:
        status='UNKNOWN';blockers.append(exc.diagnostic)
    except TimeoutError as exc:
        status='TIMEOUT';blockers.append(dict(reason=str(exc)))
    if controller is not None and controller.stopped:status='SAFE_STOP'
    receipt['partial_actions']=deepcopy(e.intervals)
    receipt['route_attempts']=[dict(key=list(key),result=value) for key,value in routes.items()]
    if status!='COMPLETED':
        receipt.update(status=status,diagnostics=blockers or ['finite wall/event/route budget exhausted' if status=='TIMEOUT' else 'no admissible local intent; not an infeasibility proof'],elapsed=time.monotonic()-started)
        return receipt
    # Fill all stationary gaps, including unused vehicles and terminal dwell.
    # Synthetic dwell is derived output. Older terminal checkpoints already
    # contain these rows; regenerate them without changing the execution history.
    timelines = [row for row in timelines if row['type'] != 'WAIT']
    paths = [row for row in paths if row['type'] != 'WAIT' or row.get('action_id') is not None]
    for v in instance.vehicles:
        entries=sorted([x for x in timelines if x['vehicle_id']==v.id],key=lambda x:(x['start'],x['end']))
        cursor=0;where=v.initial_location_ref.model_dump() if v.initial_location_ref else loc('initial',v.id)
        pos=list(v.initial_position);yaw=v.initial_yaw;loaded=False;job_id=None
        for row in entries+[dict(start=instance.horizon,end=instance.horizon,type='SENTINEL')]:
            if row['start']>cursor:
                timelines.append(dict(id=f'wait/{v.id}/{cursor}',type='WAIT',vehicle_id=v.id,mission_id=None,action_id=None,start=cursor,end=row['start'],origin=where,destination=where,loaded=loaded))
                paths.append(stationary(v.id,pos,yaw,cursor,row['start'],loaded=loaded,job_id=job_id))
            if row['type']=='SENTINEL':break
            where=row['destination'];cursor=row['end']
            matching=[s for s in paths if s['vehicle_id']==v.id and s['end']==cursor and s['start']>=row['start']]
            if matching:
                last=matching[-1];pos=last['end_position'];yaw=last['end_yaw']
            if row['type'] in {'C','C_source'}:
                loaded=True;job_id=next(a['job_id'] for a in e.intervals if a['id']==row['action_id'])
            elif row['type'] in {'D','D_sink'}:loaded=False;job_id=None
    actions=[a for a in e.intervals if a['type']!='EMPTY_MOVE']
    # The plan covers the extended instance (NEW_JOB copies) minus the cancelled jobs;
    # it keeps the identity of the given instance.
    produced=controller.world if controller is not None else instance
    if cancelled():
        if len(cancelled())==len(produced.jobs):
            receipt.update(status='UNKNOWN',diagnostics=[dict(code='JOB_CANCELLED',detail='every job was cancelled before starting; there is no production plan to assemble')],elapsed=time.monotonic()-started)
            return receipt
        produced=type(produced).model_validate(dict(produced.model_dump(mode='json'),jobs=[j.model_dump(mode='json') for j in produced.jobs if j.id not in cancelled()]))
    assignments=[dict(job_id=a['job_id'],operation_id=a['operation_id'],machine_id=a['machine_id']) for a in actions if a['type']=='PROCESS']
    sequences=[dict(vehicle_id=v.id,mission_ids=[a['mission_id'] for a in actions if a['type']=='MOVE' and a['vehicle_id']==v.id]) for v in instance.vehicles]
    plan=assemble(produced,actions,assignments,sequences,sorted(timelines,key=lambda x:(x['vehicle_id'],x['start'],x['end'])),
        sorted(paths,key=lambda x:(x['vehicle_id'],x['start'],x['end'])),code_snapshot=code_snapshot,solver_version=ortools.__version__,
        method='local_dispatch',metadata=dict(bound_kind='trivial_nonnegative',policy=receipt['policy'],decisions=decisions,coordination_seed=seed),
        status='FEASIBLE',objective=max(a['end'] for a in actions if a['type']=='D_sink'),best_bound=0.,gap=1.,
        runtime=time.monotonic()-started,build_runtime=0.,solver_invoked=False,instance_hash=instance.content_hash())
    if controller is None:
        bundle=verify_bundle(instance,plan,code_snapshot=code_snapshot)
    else:
        from fms.validation.perturbations import verify_execution
        if controller.terminal_plan is not None:
            # Retain provenance and measured runtime only when the complete
            # independently regenerated physical plan is identical.
            from fms.domain.spatial_solution import SpatialSolution
            saved = SpatialSolution.model_validate(controller.terminal_plan)
            derived = {'metadata', 'runtime'}
            if saved.model_dump(exclude=derived) != plan.model_dump(exclude=derived):
                raise ValueError('terminal checkpoint plan differs from reconstructed execution')
            plan = saved
        bundle=controller.bundle(plan.model_dump(mode='json'))
        bundle['report']=verify_execution(instance,bundle)
        controller.final_bundle=bundle
    receipt.update(plan=plan.model_dump(mode='json'),bundle=dict(bundle,instance=instance.model_dump(mode='json')))
    if bundle['report']['executable']:
        metrics=bundle_metrics(bundle) if controller is None else controller.metrics(plan.model_dump(mode='json'))
        receipt.update(status='FEASIBLE',objective=metrics['makespan'],movement=metrics['loaded_movement']+metrics['empty_movement'],
            executable=True,metrics=metrics,best_bound=0.,gap=1.)
    else:receipt.update(status='INVALID',diagnostics=bundle['report']['diagnostics'])
    receipt['elapsed']=time.monotonic()-started
    return receipt
