"""Independent P2 reconstruction, capacity sweep and piece-state checker.

This module deliberately does not import a scheduling constructor or OR-Tools.
"""
from collections import Counter, defaultdict
from fractions import Fraction
from math import dist
from pydantic import ValidationError
from fms.domain.handling_solution import HandlingSolution
from fms.domain.schemas import Instance


def _ticks(value,unit):
    rational=Fraction(str(value))/Fraction(str(unit))
    return -(-rational.numerator//rational.denominator)


def verify(instance:Instance,exported, *, fleet=False, spatial=False, perturbations=None)->dict:
    fleet=fleet or spatial
    failures=[];states=[]
    def fail(code,detail,action=None,resource=None,timestamp=None,job=None):
        failures.append({'code':code,'detail':detail,'action_id':action,'resource_id':resource,'timestamp':timestamp,'job_id':job})
    def finish():return {'valid':not failures,'executable':False,'scope':'FLEET_SPATIAL_TIMING' if spatial else 'FLEET_TEMPORAL' if fleet else 'HANDLING_ABSTRACT_TRANSPORT','violations':failures,'piece_states':states}
    from fms.domain.fleet_solution import FleetSolution
    schema=FleetSolution if fleet else HandlingSolution
    if spatial:
        from fms.domain.spatial_solution import SpatialSolution
        schema=SpatialSolution
    try:plan=schema.model_validate(exported.model_dump() if isinstance(exported,HandlingSolution) else exported)
    except (ValidationError,ValueError,TypeError) as exc:
        fail('SOLUTION_SCHEMA',str(exc));return finish()
    if instance.layout.source_dock_id is None or instance.layout.sink_dock_id is None or (not fleet and instance.handling_transport is None):
        fail('PROFILE_INPUT','source/sink dock and directed travel required');return finish()
    if instance.obstacles and not spatial:fail('UNSUPPORTED_FEATURE','P2 circular reach does not support obstacles');return finish()
    if plan.instance_hash!=instance.content_hash():fail('INSTANCE_HASH','instance differs')
    if plan.time_unit!=instance.time_unit or plan.horizon!=instance.horizon:fail('TIME_METADATA','unit or horizon differs')
    if plan.seeds!=instance.seeds or plan.workers!=instance.solver_config.workers or plan.solver_config!=instance.solver_config:fail('SOLVER_METADATA','solver metadata differs')
    if not fleet and set(plan.omitted_constraints)!={'vehicle_assignment','aggregate_fleet_capacity','empty_travel','vehicle_position_continuity','vehicle_kinematics','spatial_collisions','full_arm_kinematics'}:fail('MODEL_SCOPE','missing explicit relaxation omissions')
    if plan.status not in {'OPTIMAL','FEASIBLE'}:fail('NO_INCUMBENT',plan.status+' is not a plan');return finish()
    machines={m.id:m for m in instance.machines};buffers={b.id:b for b in instance.buffers};docks={d.id:d for d in instance.docks};arms={a.id:a for a in instance.arms}
    assignments={a.operation_id:a for a in plan.assignments};expected_ops={o.id:(j,o) for j in instance.jobs for o in j.operations}
    if Counter(a.operation_id for a in plan.assignments)!=Counter(expected_ops.keys()):fail('ASSIGNMENT_COVERAGE','exactly one assignment per operation required')
    if len({a.id for a in plan.actions})!=len(plan.actions):fail('ACTION_ID','duplicate action IDs')
    travel={(t.origin_dock_id,t.destination_dock_id):_ticks(t.duration,instance.time_unit.seconds_per_tick) for t in instance.handling_transport.travel_times} if not fleet else {}
    expected_reservations=[];expected_terminals=[];arm_use=defaultdict(list);dock_use=defaultdict(list);machine_use=defaultdict(list);buffer_use=defaultdict(list)
    expected_action_keys=[]
    mission_vehicles={a.mission_id:a.vehicle_id for a in plan.actions if a.type=='MOVE'} if fleet else {}
    def loc(kind,ident):return {'kind':'vehicle','id':mission_vehicles.get(ident)} if fleet and kind=='abstract_carrier' else {'kind':kind,'id':ident}
    def cid(job,index):return f'{job.id}/mission/{index}'
    def reservation(kind,ident,job,op,mission,start,end):
        if fleet and kind in {'dock','abstract_carrier'}:return
        expected_reservations.append((kind,ident,job,op,mission,start,end,1))
        if kind=='machine':machine_use[ident].append((start,end,op))
        if kind=='buffer':buffer_use[ident].append((start,end,op))
        if kind=='dock':dock_use[ident].append((start,end,mission))
    for job in instance.jobs:
        selected=[];valid=True
        for op in job.operations:
            assignment=assignments.get(op.id)
            if assignment is None or assignment.job_id!=job.id or assignment.machine_id not in {a.machine_id for a in op.alternatives}:
                fail('ASSIGNMENT_LINK',f'invalid assignment for {op.id}');valid=False;continue
            selected.append((op,machines[assignment.machine_id]))
        if not valid:continue
        source=instance.layout.source_dock_id;sink=instance.layout.sink_dock_id
        specifications=[]
        def spec(kind,op,mission,origin,destination,resources,points=None,permission=None,duration=None,machine=None,route=None):
            if fleet:
                resources={('vehicle',mission_vehicles.get(ident)) if k=='abstract_carrier' else (k,ident) for k,ident in resources}
                if kind=='MOVE':duration=None
            specifications.append({'type':kind,'op':op,'mission':mission,'origin':origin,'destination':destination,'resources':resources,'points':points,'permission':permission,'duration':duration,'machine':machine,'route':route})
        spec('C_source',None,cid(job,0),loc('source','source'),loc('abstract_carrier',cid(job,0)),{('dock',source),('abstract_carrier',cid(job,0))},[instance.layout.source,docks[source].position],lambda r:r.serves_source)
        previous_dock=source
        for index,(op,m) in enumerate(selected):
            bi,bo=buffers[m.in_buffer],buffers[m.out_buffer];dock=docks[m.dock];mission=cid(job,index)
            if not fleet and (previous_dock,m.dock) not in travel:fail('DIRECTED_TRAVEL','missing edge',resource=f'{previous_dock}->{m.dock}');return finish()
            spec('MOVE',None,mission,loc('abstract_carrier',mission),loc('abstract_carrier',mission),{('abstract_carrier',mission)},duration=travel.get((previous_dock,m.dock)),route=(previous_dock,m.dock))
            permission=lambda r,mid=m.id:mid in r.compatible_machines
            spec('D',op.id,mission,loc('abstract_carrier',mission),loc('buffer',bi.id),{('dock',m.dock),('abstract_carrier',mission)},[dock.position,bi.position],permission,machine=m.id)
            spec('L',op.id,None,loc('buffer',bi.id),loc('machine',m.id),{('machine',m.id)},[bi.position,m.position],permission,machine=m.id)
            duration=next(a.duration for a in op.alternatives if a.machine_id==m.id)
            spec('PROCESS',op.id,None,loc('machine',m.id),loc('machine',m.id),{('machine',m.id)},duration=_ticks(duration,instance.time_unit.seconds_per_tick),machine=m.id)
            spec('U',op.id,None,loc('machine',m.id),loc('buffer',bo.id),{('machine',m.id)},[m.position,bo.position],permission,machine=m.id)
            spec('C',op.id,cid(job,index+1),loc('buffer',bo.id),loc('abstract_carrier',cid(job,index+1)),{('dock',m.dock),('abstract_carrier',cid(job,index+1))},[bo.position,dock.position],permission,machine=m.id)
            previous_dock=m.dock
        mission=cid(job,len(selected))
        if not fleet and (previous_dock,sink) not in travel:fail('DIRECTED_TRAVEL','missing sink edge');return finish()
        spec('MOVE',None,mission,loc('abstract_carrier',mission),loc('abstract_carrier',mission),{('abstract_carrier',mission)},duration=travel.get((previous_dock,sink)),route=(previous_dock,sink))
        spec('D_sink',None,mission,loc('abstract_carrier',mission),loc('sink','sink'),{('dock',sink),('abstract_carrier',mission)},[docks[sink].position,instance.layout.sink],lambda r:r.serves_sink)
        sequence=[]
        for expected in specifications:
            key=(job.id,expected['type'],expected['op'],expected['mission']);expected_action_keys.append(key)
            matching=[a for a in plan.actions if (a.job_id,a.type,a.operation_id,a.mission_id)==key]
            if len(matching)!=1:fail('ACTION_COVERAGE',f'exactly one action required for {key}');valid=False;continue
            action=matching[0];sequence.append(action)
            if action.origin.model_dump()!=expected['origin'] or action.destination.model_dump()!=expected['destination'] or action.machine_id!=expected['machine']:
                fail('ACTION_LINK','piece location or selected machine inconsistent',action.id,timestamp=action.start)
            if action.end>instance.horizon:fail('HORIZON','action outside horizon',action.id,timestamp=action.end)
            resources={(r.kind,r.id) for r in action.resources};expected_resources=expected['resources'].copy()
            if expected['points'] is not None:
                arm_refs=[r.id for r in action.resources if r.kind=='arm']
                if len(arm_refs)!=1 or arm_refs[0] not in arms:
                    fail('ARM_RESOURCE','exactly one known arm required',action.id);continue
                arm=arms[arm_refs[0]];expected_resources.add(('arm',arm.id))
                if not expected['permission'](arm) or any(dist(arm.position,p)>arm.reach+1e-9 for p in expected['points']):fail('ARM_COMPATIBILITY','logical permission or both-endpoint circular reach violated',action.id,arm.id,action.start)
                if spatial:
                    for obstacle in instance.obstacles:
                        nearest=[max(obstacle.minimum[k],min(obstacle.maximum[k],arm.position[k])) for k in (0,1)]
                        if dist(arm.position,nearest)<=arm.reach+instance.spatial_config.tolerance:
                            fail('ARM_OBSTACLE','conservative circular arm workspace intersects obstacle '+obstacle.id,action.id,arm.id,action.start)
                duration=_ticks(arm.service_duration,instance.time_unit.seconds_per_tick);arm_use[arm.id].append((action.start,action.end,action.id))
            else:duration=expected['duration']
            if resources!=expected_resources:fail('SIMULTANEOUS_RESOURCES','missing or extra resource',action.id,timestamp=action.start)
            if duration is not None and perturbations is not None and action.type!='MOVE':
                from fms.validation.perturbations import expected_delay
                duration+=expected_delay(perturbations,action.type,action.id)
            if duration is not None and action.end-action.start!=duration:fail('DURATION','selected duration differs',action.id,timestamp=action.start)
            route=(action.origin_dock_id,action.destination_dock_id)
            if route!=(expected['route'] or (None,None)):fail('TRANSPORT_ENDPOINTS','directed route differs from selected docks',action.id,timestamp=action.start)
        if not valid:continue
        if sequence[0].start<_ticks(job.release,instance.time_unit.seconds_per_tick):fail('RELEASE','source load before release',sequence[0].id,timestamp=sequence[0].start)
        ordered=True
        for a,b in zip(sequence,sequence[1:]):
            if a.end>b.start:fail('PRECEDENCE',f'{a.id} has not ended',b.id,timestamp=b.start);ordered=False
            if a.destination!=b.origin:fail('CONSERVATION','piece changes location without transfer',b.id,timestamp=b.start)
        by_op={(a.operation_id,a.type):a for a in sequence if a.operation_id is not None}
        for op,m in selected:
            d,l,u,c=(by_op[op.id,k] for k in ['D','L','U','C'])
            reservation('machine',m.id,job.id,op.id,None,l.start,u.end)
            reservation('buffer',m.in_buffer,job.id,op.id,None,d.start,l.end)
            reservation('buffer',m.out_buffer,job.id,op.id,None,u.start,c.end)
        for index in range(len(selected)+1):
            mission=cid(job,index);load=next(a for a in sequence if a.mission_id==mission and a.type in {'C','C_source'});unload=next(a for a in sequence if a.mission_id==mission and a.type in {'D','D_sink'})
            reservation('abstract_carrier',mission,job.id,None,mission,load.start,unload.end)
            movement=next(a for a in sequence if a.mission_id==mission and a.type=='MOVE')
            reservation('dock',movement.origin_dock_id,job.id,None,mission,load.start,movement.start)
            reservation('dock',movement.destination_dock_id,job.id,None,mission,movement.end,unload.end)
        expected_terminals.append((job.id,sequence[-1].end,'sink','sink'))
        if ordered:
            cursor=0;current=loc('source','source');current_dock=None
            for action in sequence:
                if cursor<action.start:states.append({'job_id':job.id,'start':cursor,'end':action.start,'state':current['kind'],'location':current,'dock_id':current_dock})
                if action.start<action.end:
                    state='transfer' if action.type not in {'MOVE','PROCESS'} else 'moving_abstract_carrier' if action.type=='MOVE' else 'machine'
                    states.append({'job_id':job.id,'start':action.start,'end':action.end,'state':state,'action_id':action.id,'location':action.origin.model_dump()})
                cursor=action.end;current=action.destination.model_dump()
                current_dock=action.destination_dock_id if action.type=='MOVE' else next((r.id for r in action.resources if r.kind=='dock'),None) if action.type in {'C','C_source'} else None
            if cursor<instance.horizon:states.append({'job_id':job.id,'start':cursor,'end':instance.horizon,'state':'sink','location':current})
            # Expected chain provides exactly one contiguous state per piece; transfer
            # state is distinct from simultaneous reservations, which are not pieces.
    actual_keys=Counter((a.job_id,a.type,a.operation_id,a.mission_id) for a in plan.actions)
    if actual_keys!=Counter(expected_action_keys):fail('ACTION_COVERAGE','missing, duplicate or extraneous actions')
    actual_res=Counter((r.kind,r.resource_id,r.job_id,r.operation_id,r.mission_id,r.start,r.end,r.demand) for r in plan.resource_reservations)
    expected_res=Counter(expected_reservations)
    for difference,label in [(expected_res-actual_res,'missing expected'),(actual_res-expected_res,'unexpected or corrupted')]:
        for row,count in difference.items():
            kind,ident,job,op,mission,start,end,demand=row
            candidates=[a for a in plan.actions if a.job_id==job and
                        (a.operation_id==op if op is not None else a.mission_id==mission)]
            anchor=next((a for a in candidates if a.start==start),candidates[0] if candidates else None)
            fail('RESERVATION_LINK',f'{label} {kind} reservation for job={job}, operation={op}, mission={mission}, interval=[{start},{end}), demand={demand}, count={count}',anchor.id if anchor else None,ident,start,job)

    def sweep(intervals,capacity,kind,ident):
        events=defaultdict(list)
        for start,end,label in intervals:
            if end<start:fail('RESERVATION_ORDER','negative interval',label,ident,start)
            if start<end:events[start].append((1,label));events[end].append((-1,label))
        occupied=0
        for timestamp in sorted(events):
            # Batch boundaries implement [start,end): release before new reservations.
            occupied+=sum(delta for delta,_ in events[timestamp])
            if occupied>capacity:fail(kind+'_CAPACITY',f'occupancy {occupied} exceeds {capacity}',resource=ident,timestamp=timestamp)
    for ident,intervals in arm_use.items():sweep(intervals,1,'ARM',ident)
    for ident,intervals in dock_use.items():sweep(intervals,1,'DOCK',ident)
    for ident,intervals in machine_use.items():
        sweep(intervals,1,'MACHINE',ident)
        for start,end,label in intervals:
            for w in machines[ident].calendar:
                if start<w.end and w.start<end:fail('CALENDAR','extended machine occupancy intersects unavailability',label,ident,max(start,w.start))
    for ident,intervals in buffer_use.items():sweep(intervals,buffers[ident].capacity,'BUFFER',ident)
    terminals=Counter((t.job_id,t.end,t.location.kind,t.location.id) for t in plan.terminal_states)
    expected_terminal_counts=Counter(expected_terminals)
    for difference,label in [(expected_terminal_counts-terminals,'missing expected'),(terminals-expected_terminal_counts,'unexpected or corrupted')]:
        for (job,end,kind,ident),count in difference.items():
            anchor=next((a for a in plan.actions if a.job_id==job and a.type=='D_sink'),None)
            fail('TERMINAL_STATE',f'{label} terminal for job={job}, location={kind}:{ident}, end={end}, count={count}',anchor.id if anchor else None,ident,end,job)

    if plan.objective!=max((t[1] for t in expected_terminals),default=0):fail('MAKESPAN','must include final sink unloading')
    expected_converted=[{'kind':'handling','arm_id':r.id,'original_seconds':r.service_duration,'ticks':_ticks(r.service_duration,instance.time_unit.seconds_per_tick)} for r in instance.arms]
    expected_converted += [{'kind':'travel','origin':t.origin_dock_id,'destination':t.destination_dock_id,'original_seconds':t.duration,'ticks':_ticks(t.duration,instance.time_unit.seconds_per_tick)} for t in (instance.handling_transport.travel_times if not fleet else [])]
    expected_converted += [{'kind':'process','operation_id':o.id,'machine_id':a.machine_id,'original_seconds':a.duration,'ticks':_ticks(a.duration,instance.time_unit.seconds_per_tick)} for j in instance.jobs for o in j.operations for a in o.alternatives]
    expected_converted += [{'kind':'release','job_id':j.id,'original_seconds':j.release,'ticks':_ticks(j.release,instance.time_unit.seconds_per_tick)} for j in instance.jobs]
    if fleet and not spatial: expected_converted += [dict(kind='fleet_travel',**t.model_dump(),ticks=_ticks(t.duration,instance.time_unit.seconds_per_tick)) for t in instance.fleet_transport.travel_times]
    if plan.converted_data!=expected_converted:fail('UNIT_CONVERSION','original/converted values differ')
    return finish()
