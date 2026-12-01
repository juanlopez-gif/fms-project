"""Independent temporal fleet continuity reconstruction; no scheduler imports."""
from collections import Counter,defaultdict
from fms.domain.fleet_solution import FleetSolution
from fms.validation.handling import verify as verify_chain, _ticks


def verify(instance,exported,*,spatial=False,perturbations=None):
    if instance.fleet_transport is None and not spatial:
        return dict(valid=False,executable=False,scope='FLEET_TEMPORAL',violations=[dict(code='PROFILE_INPUT',detail='fleet_transport required')],piece_states=[])
    result=verify_chain(instance,exported,fleet=True,spatial=spatial,perturbations=perturbations)
    def fail(code,detail,action=None,resource=None,timestamp=None):result['violations'].append(dict(code=code,detail=detail,action_id=action,resource_id=resource,timestamp=timestamp,job_id=None));result['valid']=False
    schema=FleetSolution
    if spatial:
        from fms.domain.spatial_solution import SpatialSolution
        schema=SpatialSolution
    try:plan=schema.model_validate(exported.model_dump() if hasattr(exported,'model_dump') else exported)
    except (ValueError,TypeError):return result
    if plan.status not in {'OPTIMAL','FEASIBLE'}:return result
    if instance.fleet_transport is None and not spatial:fail('PROFILE_INPUT','fleet transport required');return result
    # Complete nominal spatial plans use the mission-backed hold policy.
    # Perturbation histories have a separate physical execution verifier.
    nominal_spatial=spatial and perturbations is None
    stationary_intervals=[]
    omissions={'full_arm_kinematics'} if spatial else {'vehicle_kinematics','spatial_collisions','full_arm_kinematics'}
    if set(plan.omitted_constraints)!=omissions:fail('MODEL_SCOPE','invalid omissions')
    unit=instance.time_unit.seconds_per_tick;vehicles={v.id:v for v in instance.vehicles};jobs={j.id:j for j in instance.jobs}
    initial_occupants=defaultdict(list)
    initial_capacities={('dock',d.id):d.capacity for d in instance.docks}
    initial_capacities.update({('parking',p.id):p.capacity for p in instance.parking_slots})
    for v in instance.vehicles:
        if v.initial_location_ref is not None:
            initial_occupants[v.initial_location_ref.kind,v.initial_location_ref.id].append(v.id)
    for (kind,rid),occupants in initial_occupants.items():
        if len(occupants)>initial_capacities.get((kind,rid),0):
            fail('INITIAL_CAPACITY',f'{kind} initially occupied by {occupants}; capacity {initial_capacities.get((kind,rid),0)}',f'initial/{occupants[0]}',rid,0)
    travel={} if spatial else {(t.vehicle_id,t.mode,t.origin.kind,t.origin.id,t.destination.kind,t.destination.id):_ticks(t.duration,unit) for t in instance.fleet_transport.travel_times}
    def location(kind,ident):return {'kind':kind,'id':ident}
    def initial(v):return v.initial_location_ref.model_dump() if v.initial_location_ref else location('initial',v.id)
    missions={};expected_k=[]
    for a in plan.actions:
        if a.type=='MOVE':
            if a.vehicle_id not in vehicles:fail('VEHICLE_ASSIGNMENT','unknown vehicle',a.id);continue
            if jobs.get(a.job_id) is None:continue
            if jobs[a.job_id].load_class not in vehicles[a.vehicle_id].compatible_load_classes:fail('LOAD_COMPATIBILITY','incompatible vehicle load',a.id,a.vehicle_id,a.start)
            actions=[x for x in plan.actions if x.mission_id==a.mission_id]
            loads=[x for x in actions if x.type in {'C','C_source'}];unloads=[x for x in actions if x.type in {'D','D_sink'}]
            if len(loads)!=1 or len(unloads)!=1:continue
            load,unload=loads[0],unloads[0];missions[a.mission_id]=(load,a,unload)
            for x in actions:
                if x.vehicle_id!=a.vehicle_id:fail('VEHICLE_CONTINUITY','mission changes vehicle',x.id,a.vehicle_id,x.start)
            expected_k.append(('vehicle',a.vehicle_id,a.vehicle_id,a.mission_id,load.start,unload.end,1))
        elif a.mission_id is None and a.vehicle_id is not None:fail('VEHICLE_ASSIGNMENT','nontransport action assigned vehicle',a.id)
    def coverage(actual,expected,code,label):
        for vid in actual.keys()|expected.keys():
            if actual[vid]!=expected[vid]:
                anchor=next((a for a in plan.actions if a.vehicle_id==vid),None)
                fail(code,f'{label}: vehicle={vid}, expected count={expected[vid]}, actual count={actual[vid]}',anchor.id if anchor else None,vid,anchor.start if anchor else 0)
    coverage(Counter(s.vehicle_id for s in plan.vehicle_sequences),Counter(vehicles.keys()),'SEQUENCE_COVERAGE','sequence coverage')
    coverage(Counter(t.vehicle_id for t in plan.vehicle_terminal_states),Counter(vehicles.keys()),'TERMINAL_COVERAGE','terminal coverage')
    for ident,count in Counter(t.id for t in plan.vehicle_timeline).items():
        if count>1:
            e=next(e for e in plan.vehicle_timeline if e.id==ident);fail('TIMELINE_ID',f'duplicate timeline ID count={count}',e.id,e.vehicle_id,e.start)
    for e in plan.vehicle_timeline:
        if e.vehicle_id not in vehicles:fail('TIMELINE_VEHICLE','unknown vehicle',e.id,e.vehicle_id,e.start)
    expected_dwell=[];all_sequences=[];movement=0;seen_actions=[];terminal_occupancy=defaultdict(list)
    for vid,v in vehicles.items():
        entries=[e for e in plan.vehicle_timeline if e.vehicle_id==vid]
        sequence=next((s.mission_ids for s in plan.vehicle_sequences if s.vehicle_id==vid),[]);all_sequences+=sequence
        if any(mid not in missions or missions[mid][1].vehicle_id!=vid for mid in sequence):fail('SEQUENCE_ASSIGNMENT',f'sequence inconsistent: vehicle={vid}, missions={sequence}',resource=vid,timestamp=0)
        cursor=0;where=initial(v);loaded=False;active=None;observed=[];dwell=[];last_unload=0;empty_count=0
        for e in entries:
            origin=e.origin.model_dump();dest=e.destination.model_dump()
            if e.start!=cursor or origin!=where:fail('POSITION_CONTINUITY','gap, overlap or teleport',e.id,vid,e.start)
            if e.end>instance.horizon:fail('TIMELINE_HORIZON','beyond horizon',e.id,vid,e.end)
            if e.loaded!=loaded:fail('LOAD_STATE','incorrect onboard state',e.id,vid,e.start)
            if e.type=='WAIT':
                if origin!=dest or e.action_id is not None or e.mission_id is not None:fail('WAIT_LOCATION','wait changed location or has action',e.id,vid,e.start)
            elif e.type=='EMPTY_MOVE':
                expected_mid=sequence[empty_count] if empty_count<len(sequence) else None
                expected_source=initial(v) if empty_count==0 else location('dock',missions[sequence[empty_count-1]][1].destination_dock_id) if empty_count<=len(sequence) and sequence[empty_count-1] in missions else None
                expected_dest=location('dock',missions[expected_mid][1].origin_dock_id) if expected_mid in missions else location('parking',v.terminal_parking_id) if v.terminal_parking_id else None
                if not spatial and (e.mission_id!=expected_mid or origin!=expected_source or dest!=expected_dest):fail('EMPTY_CONTINUITY','initial/successor/parking empty endpoints or mission differ',e.id,vid,e.start)
                empty_count+=1
                if loaded or e.action_id is not None:fail('EMPTY_LOADED','empty travel while loaded/action ref',e.id,vid,e.start)
                if e.start<_ticks(v.availability,unit):fail('AVAILABILITY','move before available',e.id,vid,e.start)
            else:
                action=next((a for a in plan.actions if a.id==e.action_id),None)
                if action is None or action.vehicle_id!=vid or action.type!=e.type or action.start!=e.start or action.end!=e.end or action.mission_id!=e.mission_id:
                    fail('TIMELINE_ACTION','timeline differs from physical service',e.id,vid,e.start)
                else:
                    seen_actions.append(action.id);trip=missions.get(e.mission_id)
                    if trip:
                        _,move,_=trip
                        expected_origin=location('dock',move.destination_dock_id if e.type in {'D','D_sink'} else move.origin_dock_id)
                        expected_dest=location('dock',move.destination_dock_id) if e.type=='MOVE' else expected_origin
                        if (origin,dest)!=(expected_origin,expected_dest):fail('TIMELINE_ENDPOINT','wrong service/move dock',e.id,vid,e.start)
                if e.type in {'C','C_source'}:
                    if loaded:fail('VEHICLE_CAPACITY','load while occupied',e.id,vid,e.start)
                    if e.start<_ticks(v.availability,unit):fail('AVAILABILITY','service before available',e.id,vid,e.start)
                    loaded=True;active=e.mission_id;observed.append(active)
                elif e.type in {'D','D_sink'}:
                    if not loaded or active!=e.mission_id:fail('LOAD_STATE','unload wrong mission',e.id,vid,e.start)
                    loaded=False;active=None;last_unload=e.end
                elif not loaded or active!=e.mission_id:fail('LOAD_STATE','move wrong mission',e.id,vid,e.start)
            if e.type in {'MOVE','EMPTY_MOVE'}:
                k=(vid,'loaded' if e.type=='MOVE' else 'empty',*origin.values(),*dest.values())
                if not spatial and (k not in travel or e.end-e.start!=travel[k]):fail('DIRECTED_TRAVEL','missing/wrong exact directed duration',e.id,vid,e.start)
                movement+=e.end-e.start
            else:
                if origin!=dest:fail('SERVICE_LOCATION','stationary action moved',e.id,vid,e.start)
                if origin['kind'] in {'dock','parking'} and e.start<e.end:dwell.append((origin['kind'],origin['id'],e.start,e.end))
            cursor=e.end;where=dest
        if cursor!=instance.horizon or loaded:fail('TIMELINE_COMPLETENESS','must occupy through horizon unloaded',resource=vid,timestamp=cursor)
        if observed!=sequence:fail('SEQUENCE_ORDER',f'load order differs: vehicle={vid}, expected={observed}, actual={sequence}',resource=vid,timestamp=next((e.start for e in entries if e.type in {'C','C_source'}),0))
        if not spatial and empty_count!=len(sequence)+(1 if sequence and v.terminal_parking_id else 0):fail('EMPTY_COVERAGE',f'empty legs missing/extra: vehicle={vid}, count={empty_count}, sequence={sequence}',resource=vid,timestamp=0)
        expected_final=initial(v) if not sequence else location('parking',v.terminal_parking_id) if v.terminal_parking_id else location('dock',missions[sequence[-1]][1].destination_dock_id) if sequence[-1] in missions else None
        activities=[e for e in entries if e.type!='WAIT']
        terminal=next((t for t in plan.vehicle_terminal_states if t.vehicle_id==vid),None)
        expected_start=0 if not sequence else next((e.end for e in reversed(entries) if e.type=='EMPTY_MOVE'),last_unload) if v.terminal_parking_id else last_unload
        if spatial and not nominal_spatial:
            expected_final=location('parking',v.terminal_parking_id) if activities and v.terminal_parking_id else where
            expected_start=activities[-1].end if activities else 0
        if nominal_spatial:
            anchor=None
            if not sequence:
                anchor=dict(vehicle_id=vid,start=0,unload_id=None)
            elif v.terminal_parking_id:
                expected_start=activities[-1].end if activities else 0
            elif sequence[-1] in missions:
                unload=missions[sequence[-1]][2]
                expected_start=unload.end
                anchor=dict(vehicle_id=vid,start=unload.end,unload_id=unload.id)
            if anchor is not None:
                stationary_intervals.append(anchor)
                for e in entries:
                    if e.start<expected_start and e.end<=expected_start:
                        continue
                    if e.type!='WAIT' or e.loaded or e.origin.model_dump()!=expected_final or e.destination.model_dump()!=expected_final:
                        code='IDLE_MOVEMENT' if anchor['unload_id'] is None else 'TERMINAL_MOVEMENT'
                        fail(code,f'vehicle={vid} must wait unloaded at {expected_final} through H',e.action_id or e.id,vid,max(expected_start,e.start))
        if expected_final is not None and expected_final['kind'] in {'dock','parking'}:terminal_occupancy[expected_final['kind'],expected_final['id']].append(vid)
        if terminal is None or terminal.location.model_dump()!=where or where!=expected_final or terminal.end!=instance.horizon or terminal.start!=expected_start:fail('TERMINAL_STATE',f'vehicle={vid}, expected location={expected_final}, start={expected_start}, end={instance.horizon}; actual={terminal.model_dump() if terminal else None}',entries[-1].action_id or entries[-1].id if entries else None,vid,expected_start)
        # Merge contiguous physical stays across service and wait boundaries.
        merged=[]
        for kind,ident,s,e in dwell:
            if merged and merged[-1][:2]==(kind,ident) and merged[-1][3]==s:merged[-1]=(kind,ident,merged[-1][2],e)
            else:merged.append((kind,ident,s,e))
        expected_dwell += [(k,r,vid,None,s,e,1) for k,r,s,e in merged]
    for mid in set(all_sequences)|missions.keys():
        actual=all_sequences.count(mid);expected=int(mid in missions)
        if actual!=expected:
            anchor=missions[mid][0] if mid in missions else None
            vid=anchor.vehicle_id if anchor else next((seq.vehicle_id for seq in plan.vehicle_sequences if mid in seq.mission_ids),mid)
            fail('MISSION_COVERAGE',f'mission={mid}, expected count={expected}, actual count={actual}',anchor.id if anchor else None,vid,anchor.start if anchor else 0)
    for a in plan.actions:
        if a.mission_id is not None and seen_actions.count(a.id)!=1:fail('TIMELINE_ACTION_COVERAGE',f'expected one timeline entry, actual count={seen_actions.count(a.id)}',a.id,a.vehicle_id,a.start)
    # Normalize exported split stays without merging overlaps (overlaps are errors).
    actual_k=[(r.kind,r.resource_id,r.vehicle_id,r.mission_id,r.start,r.end,r.demand) for r in plan.vehicle_reservations if r.kind=='vehicle']
    def reservation_differences(actual,expected,code):
        for difference,label in [(Counter(expected)-Counter(actual),'missing expected'),(Counter(actual)-Counter(expected),'unexpected or corrupted')]:
            for row,count in difference.items():
                kind,rid,vid,mid,start,end,demand=row
                candidates=[a for a in plan.actions if a.vehicle_id==vid and (mid is None or a.mission_id==mid)]
                if kind in {'dock','parking'}:candidates=[a for a in candidates if any(r.kind==kind and r.id==rid for r in a.resources)]
                anchor=next((a for a in candidates if a.start<=start<a.end),candidates[0] if candidates else None)
                timeline=next((e for e in plan.vehicle_timeline if e.vehicle_id==vid and e.start<=start<=e.end and (kind=='vehicle' or (e.origin.kind,e.origin.id)==(kind,rid))),None)
                fail(code,f'{label} {kind} reservation: vehicle={vid}, mission={mid}, interval=[{start},{end}), demand={demand}, count={count}',anchor.id if anchor else timeline.action_id or timeline.id if timeline else None,rid,start)
    reservation_differences(actual_k,expected_k,'VEHICLE_RESERVATION')
    grouped=defaultdict(list)
    for r in plan.vehicle_reservations:
        if r.end<r.start:fail('RESERVATION_ORDER','negative reservation',resource=r.resource_id,timestamp=r.start)
        if r.kind!='vehicle' and r.start<r.end:grouped[r.kind,r.resource_id,r.vehicle_id].append(r)
    actual_dwell=[]
    for (kind,rid,vid),rows in grouped.items():
        merged=[]
        for r in sorted(rows,key=lambda x:(x.start,x.end)):
            if r.mission_id is not None:fail('DWELL_RESERVATION','unexpected mission metadata',resource=rid,timestamp=r.start)
            if merged and merged[-1][1]==r.start:merged[-1]=(merged[-1][0],r.end)
            else:merged.append((r.start,r.end))
        actual_dwell += [(kind,rid,vid,None,s,e,1) for s,e in merged]
    reservation_differences(actual_dwell,expected_dwell,'DWELL_RESERVATION')
    occupancy=defaultdict(list)
    for kind,rid,vid,mid,s,e,_ in expected_dwell+expected_k:
        if s<e:occupancy[kind,rid].extend([(s,1),(e,-1)])
    for (kind,rid),events in occupancy.items():
        count=0
        for t in sorted({t for t,d in events}):
            count+=sum(d for x,d in events if x==t)
            if count>1:fail(kind.upper()+'_CAPACITY','overlapping occupancy',resource=rid,timestamp=t)
    # Separate terminal-state capacity at H: zero-duration terminal dwell is
    # not permission to share a dock/parking or to make a vehicle disappear.
    capacities={('dock',d.id):d.capacity for d in instance.docks}
    capacities.update({('parking',p.id):p.capacity for p in instance.parking_slots})
    for (kind,rid),occupants in terminal_occupancy.items():
        if len(occupants)>capacities.get((kind,rid),0):
            fail('TERMINAL_CAPACITY',f'{kind} terminal occupancy {len(occupants)} exceeds capacity {capacities.get((kind,rid),0)}; vehicles={occupants}',resource=rid,timestamp=instance.horizon)
    if not spatial and plan.movement_objective!=movement:fail('MOVEMENT_OBJECTIVE','sum loaded+empty only differs')
    if not spatial or plan.method=='joint_cp_sat':
        if not plan.optimization_passes or plan.optimization_passes[0].status!=plan.status or plan.optimization_passes[0].objective!=plan.objective or plan.optimization_passes[0].best_bound!=plan.best_bound:fail('OBJECTIVE_METADATA','primary pass differs')
        expected=plan.movement_objective if spatial else movement
        if len(plan.optimization_passes)==2 and plan.optimization_passes[1].status in {'OPTIMAL','FEASIBLE'} and plan.optimization_passes[1].objective!=expected:fail('OBJECTIVE_METADATA','secondary pass differs')
    elif plan.status=='OPTIMAL' or plan.solver_invoked or plan.optimization_passes or plan.best_bound!=0:
        fail('HEURISTIC_METADATA','constructive result must not claim CP execution or nontrivial bound')
    if nominal_spatial and result['valid']:
        result['stationary_intervals']=stationary_intervals
    return result
