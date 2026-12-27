"""Deterministic serial dispatch baseline: longest waiting, nearest free carrier.

Conservative serial actions are intentional. This is a local baseline, not an
optimizer: resources can block it. All actions pass the independent engine.
"""
from copy import deepcopy
from math import dist
from fms.simulation.engine import Engine,Violation,ticks,loc,validate_event_budget
from fms.simulation.diagnostics import classify_dispatch_wait
from fms.simulation.policy_interface import delivery_request, get_policy, resolve, static_data

# ADR D-10: the serial baseline observes the engine state with latency 0.
PICK=get_policy('pick','oldest_request');VEHICLE=get_policy('vehicle','nearest_free')

def dispatch(instance,*,code_snapshot='unversioned',max_events=100000,pick_policy='oldest_request',vehicle_policy='nearest_free'):
    validate_event_budget(max_events)
    vehicle=resolve('vehicle',vehicle_policy,'nearest_free',VEHICLE)
    pick=PICK if pick_policy=='oldest_request' else get_policy('pick',pick_policy);static=static_data(instance)
    e=Engine(instance,mode='policy',code_snapshot=code_snapshot);counter=0
    def action(kind,jid,origin,dest,resources,duration,**kw):
        nonlocal counter
        counter+=1;t=e.state.timestamp
        return dict(id=f'policy/{counter}',type=kind,job_id=jid,origin=origin,destination=dest,resources=[dict(kind=k,id=v) for k,v in resources],start=t,end=t+duration,operation_id=None,machine_id=None,mission_id=None,vehicle_id=None,origin_dock_id=None,destination_dock_id=None,**kw)
    # dict update avoids duplicate keyword defaults for fields selected below.
    def make(kind,jid,origin,dest,resources,duration,**kw):
        a=action(kind,jid,origin,dest,resources,duration);a.update(kw);return a
    def candidates(jid):
        p=e.state.pieces[jid];j=e.jobs[jid];k=p['stage'];idx=p['index'];t=e.state.timestamp
        if k=='DONE' or t<p['ready']:return []
        mid=f'{jid}/mission/{idx}';at=p['location'];out=[]
        if k in {'C_source','C'}:
            m=e.ms[p['machine']] if k=='C' else None;dock=m.dock if m else instance.layout.source_dock_id
            options=[]
            for vid,v in e.state.vehicles.items():
                duration=e.duration(vid,'empty',v['location'],loc('dock',dock))
                if v['cargo'] is None and v['mission'] is None and v['active'] is None and t>=v['ready'] and j.load_class in e.vs[vid].compatible_load_classes and duration is not None:options.append((duration,vid))
            for duration,vid in vehicle(e.state,options,instance=delivery_request(instance,dock,j,idx,e.unit)):
                v=e.state.vehicles[vid]
                if v['location']!=loc('dock',dock):out.append(make('EMPTY_MOVE',None,v['location'],loc('dock',dock),[('vehicle',vid)],duration,vehicle_id=vid));continue
                points=[instance.layout.source,e.ds[dock].position] if m is None else [e.bs[m.out_buffer].position,e.ds[dock].position]
                for rid,r in sorted(e.rs.items()):
                    if (r.serves_source if m is None else m.id in r.compatible_machines) and all(dist(r.position,x)<=r.reach+1e-9 for x in points):
                        out.append(make(k,jid,at,loc('vehicle',vid),[('vehicle',vid),('dock',dock),('arm',rid)],ticks(r.service_duration,e.unit),vehicle_id=vid,mission_id=mid,machine_id=m.id if m else None,operation_id=j.operations[idx-1].id if m else None))
        elif k=='MOVE':
            vid=at['id'];v=e.state.vehicles[vid]
            targets=[(None,instance.layout.sink_dock_id)] if idx==len(j.operations) else [(e.ms[x.machine_id],e.ms[x.machine_id].dock) for x in j.operations[idx].alternatives]
            for m,dock in sorted(targets,key=lambda pair:pair[1]):
                duration=e.duration(vid,'loaded',v['location'],loc('dock',dock))
                if duration is not None:out.append(make(k,jid,at,at,[('vehicle',vid)],duration,vehicle_id=vid,mission_id=mid,origin_dock_id=v['location']['id'],destination_dock_id=dock))
        else:
            if k=='D':
                vid=at['id'];where=e.state.vehicles[vid]['location'];machines=[e.ms[x.machine_id] for x in j.operations[idx].alternatives if loc('dock',e.ms[x.machine_id].dock)==where]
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
    if instance.fleet_transport is None or instance.obstacles:
        e.trace.status='UNSUPPORTED_PROFILE';return e.trace
    try:e.check_conservation({'id':'initial_state','job_id':'all'})
    except Violation as exc:
        e.trace.status='INVALID_PLAN';e.trace.diagnostics.append(exc.diagnostic);return e.trace
    blockers=[]
    while not all(p['stage']=='DONE' for p in e.state.pieces.values()):
        progressed=False;blockers=[]
        for jid,p in pick(e.state,e.state.pieces.items(),instance=static):
            for a in candidates(jid):
                if len(e.trace.events) + 2 > max_events:
                    e.trace.status='BUDGET_EXHAUSTED'
                    break
                before=deepcopy(e.state); ne=len(e.trace.events); ns=len(e.trace.snapshots); ni=len(e.intervals)
                try:
                    e.advance(e.state.timestamp,[a])
                    if a['end']>a['start']:e.advance(a['end'],[])
                except Violation as exc:
                    e.state=before;del e.trace.events[ne:];del e.trace.snapshots[ns:];del e.intervals[ni:]
                    blockers.append(exc.diagnostic);continue
                progressed=True;break
            if progressed or e.trace.status=='BUDGET_EXHAUSTED':break
        if e.trace.status=='BUDGET_EXHAUSTED':break
        if progressed:continue
        t=e.state.timestamp
        future=sorted({p['ready'] for p in e.state.pieces.values() if p['ready']>t}|{v['ready'] for v in e.state.vehicles.values() if v['ready']>t}|{w.end for m in instance.machines for w in m.calendar if w.end>t})
        if future and future[0]<=instance.horizon:
            e.trace.diagnostics.append(dict(code='TEMPORARY_BLOCK',detail='waiting for release/availability/calendar',action_id='dispatch',resource_id='clock',timestamp=t))
            try:e.advance(future[0],[])
            except Violation as exc:
                e.trace.status='STALLED_ENGINE';e.trace.diagnostics.append(exc.diagnostic);break
            continue
        result=classify_dispatch_wait(e, blockers)
        e.trace.status=result['status']
        if not blockers:
            jid=next(j for j,p in e.state.pieces.items() if p['stage']!='DONE')
            stage=e.state.pieces[jid]['stage']
            blocked_resources=list(e.vs) if stage in {'C_source','C'} else list(e.rs)
            blockers=[dict(code='NO_ADMISSIBLE_INTENT',detail=f'piece {jid}, stage {stage}: no compatible available resource or admissible destination',action_id='dispatch/'+jid,resource_id=rid,timestamp=t,wait_for={},future_events=[],alternatives_exhausted=False) for rid in blocked_resources or [jid]]
        e.trace.diagnostics.extend(dict(diagnostic, wait_for=result['wait_for'], cycle=result['cycle'],
                                        alternatives=result['alternatives'], closed_jobs=result['closed_jobs'],
                                        scope=result['scope'], alternatives_exhausted=result['alternatives_exhausted'],
                                        future_events=[]) for diagnostic in blockers)
        break
    else:
        # Required terminal parking remains physical movement after final unload.
        for vid,v in e.state.vehicles.items():
            parking=e.vs[vid].terminal_parking_id
            if parking and any(a.get('vehicle_id')==vid for a in e.intervals):
                dest=loc('parking',parking);duration=e.duration(vid,'empty',v['location'],dest)
                if duration is None:e.trace.status='STALLED_ENGINE';return e.trace
                if len(e.trace.events) + 2 > max_events:
                    e.trace.status='BUDGET_EXHAUSTED'
                    break
                a=make('EMPTY_MOVE',None,v['location'],dest,[('vehicle',vid)],duration,vehicle_id=vid)
                try:e.advance(e.state.timestamp,[a]);e.advance(a['end'],[])
                except Violation as exc:e.trace.status='STALLED_ENGINE';e.trace.diagnostics.append(exc.diagnostic);return e.trace
        else:
            try:
                if e.state.timestamp < instance.horizon:
                    e.advance(instance.horizon, [])
                e.trace.status='COMPLETED'
            except Violation as exc:
                e.trace.status='STALLED_ENGINE'
                e.trace.diagnostics.append(exc.diagnostic)
    if e.trace.status=='BUDGET_EXHAUSTED':e.trace.diagnostics.append(dict(code='EVENT_BUDGET',detail='dispatch event budget reached',action_id='dispatch',resource_id='event_queue',timestamp=e.state.timestamp))
    return e.trace
