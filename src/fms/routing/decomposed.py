"""Production seed, reserved routing, and conservative serial refinement.

The seed is a production relaxation, never a spatial lower-bound certificate.
Routing failures do not forbid assignments. The fallback serializes complete
jobs and retains every idle vehicle as a physical obstacle through the horizon.
"""
import copy
import hashlib
import json

import ortools
from ortools.sat.python import cp_model
from fms.domain.units import ticks
from fms.orchestration.snapshot import build_snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.routing import work_budget
from fms.routing.graph import build_graph, endpoint_positions
from fms.routing.work_budget import now, wall
from fms.routing.reservations import ReservationTable, route, stationary
from fms.scheduling.handling_model import build_model
from fms.validation.spacetime import logical_plan


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def seed_hash(seed):
    """Identity of the logical seed: wall-clock telemetry (runtime, build_runtime) is excluded."""
    return _hash(logical_plan(seed))


# P12-T07: search mode of the production seed. 'first_solution' stops at the
# first feasible solution of the relaxation; 'to_limit' searches until the
# deterministic limit min(current limit, SEED_LIMIT_SECONDS). The default is the
# arm adopted by the frozen rule over results/p12_seed/manifest.json.
SEED_SEARCH='first_solution'
SEED_LIMIT_SECONDS=5.0
SEED_SEARCH_MODES=('first_solution','to_limit')


def production_seed(instance, *, root=None, max_seconds=None, fixed_modes=None, search=None):
    """One budget-ledger CP call for mode selection and a temporal seed."""
    if search is None:
        search=SEED_SEARCH
    if search not in SEED_SEARCH_MODES:
        raise ValueError(f'invalid seed search mode: {search!r}')
    build_started=wall()
    built=build_model(instance,fleet=True,spatial=True)
    for operation, machine in (fixed_modes or {}).items():
        if (operation, machine) not in built.choices:
            raise ValueError(f'invalid operation mode: {operation}/{machine}')
        built.model.add(built.choices[operation, machine] == 1)
    build_runtime=wall()-build_started
    solver=cp_model.CpSolver()
    limit=min(instance.solver_config.max_time_seconds,max_seconds) if max_seconds is not None else instance.solver_config.max_time_seconds
    if search=='to_limit':
        limit=min(limit,SEED_LIMIT_SECONDS)
    solver.parameters.max_deterministic_time,solver.parameters.max_time_in_seconds=work_budget.cp_limit(limit)
    solver.parameters.num_search_workers=instance.solver_config.workers
    solver.parameters.random_seed=instance.solver_config.random_seed
    solver.parameters.stop_after_first_solution=search=='first_solution'
    outcome=budgeted_solve(solver,built.model,root=root)
    work_budget.settle_cp(solver,outcome.invoked)
    status=solver.status_name(outcome.status)
    metadata=dict(status=status,solver_invoked=outcome.invoked,
                  runtime=solver.wall_time if outcome.invoked else 0.,
                  build_runtime=build_runtime,
                  model_statistics=dict(variables=len(built.model.proto.variables),
                                        constraints=len(built.model.proto.constraints)),
                  solver_version=ortools.__version__,
                  best_bound=solver.best_objective_bound if status in {'FEASIBLE','OPTIMAL'} else None,
                  effective_solver_time_limit=outcome.allowance_seconds,
                  objective=solver.value(built.makespan) if status in {'OPTIMAL','FEASIBLE'} else None,
                  seed_search=search,seed_limit_seconds=limit,
                  purpose='production relaxation seed only; no spatial bound')
    if status not in {'OPTIMAL','FEASIBLE'}:
        return dict(actions=[],assignments=[],metadata=metadata)
    actions=[]
    for selected,row in built.exports:
        if solver.value(selected):
            actions.append({k:solver.value(v) if k in {'start','end'} else copy.deepcopy(v) for k,v in row.items()})
    assignments=[dict(job_id=j.id,operation_id=o.id,machine_id=a.machine_id)
                 for j in instance.jobs for o in j.operations for a in o.alternatives
                 if solver.value(built.choices[o.id,a.machine_id])]
    return dict(actions=actions,assignments=assignments,metadata=metadata)


class RoutingFailure(Exception):
    def __init__(self,status,details):
        self.status,self.details=status,details
        super().__init__(str(details))


def _serial_refinement(instance,seed,deadline,*,priority_offset=0):
    unit=instance.time_unit.seconds_per_tick
    vehicles=list(instance.vehicles)
    vehicles=vehicles[priority_offset:]+vehicles[:priority_offset]
    actions=[];timeline=[];trajectories=[]
    sequences={v.id:[] for v in instance.vehicles}
    positions={v.id:list(v.initial_position) for v in instance.vehicles}
    yaws={v.id:v.initial_yaw for v in instance.vehicles}
    locations={v.id:(v.initial_location_ref.model_dump() if v.initial_location_ref else dict(kind='initial',id=v.id)) for v in instance.vehicles}
    cursors={v.id:0 for v in instance.vehicles}
    graphs={};clock=0
    machines={m.id:m for m in instance.machines}
    def failed(status,details):
        partial=dict(actions=actions,vehicle_timeline=timeline,trajectories=trajectories)
        details=dict(details,partial_candidate=copy.deepcopy(partial),candidate_hash=_hash(partial))
        return RoutingFailure(status,details)
    def ref(loc):return loc['kind']+':'+loc['id']
    def event(v,kind,start,end,origin,destination,loaded,action=None,mission=None):
        row=dict(id=f'timeline:{len(timeline)}',type=kind,vehicle_id=v.id,
                 mission_id=mission,action_id=action,start=start,end=end,
                 origin=dict(origin),destination=dict(destination),loaded=loaded)
        timeline.append(row);return row
    def table_for(v):
        table=ReservationTable(instance,trajectories)
        for other in instance.vehicles:
            if other.id!=v.id:
                table.reserve([stationary(other.id,positions[other.id],yaws[other.id],cursors[other.id],instance.horizon)])
        return table
    def wait(v,end,loaded=False):
        begin=cursors[v.id]
        if end<=begin:return
        piece=stationary(v.id,positions[v.id],yaws[v.id],begin,end,loaded=loaded)
        if not table_for(v).clear([piece]):
            raise failed('ROUTING_NOT_FOUND',dict(reason='stationary reservation conflict',segment=piece))
        event(v,'WAIT',begin,end,locations[v.id],locations[v.id],loaded)
        trajectories.append(piece);cursors[v.id]=end
    def travel(v,destination,*,loaded=False,action=None,mission=None,job=None,hold=0):
        nonlocal clock
        if now()>=deadline:raise failed('BUDGET_EXHAUSTED',{'reason':'decomposition wall budget'})
        origin=locations[v.id];start=cursors[v.id]
        if v.id not in graphs:
            graphs[v.id]=build_graph(instance,v,deadline=deadline)
        row=event(v,'MOVE' if loaded else 'EMPTY_MOVE',start,start,origin,destination,loaded,
                  action=action['id'] if action else None,mission=mission)
        link=action['id'] if action else 'timeline/'+row['id']
        found=route(instance,v,ref(origin),ref(destination),reservations=table_for(v),
                    start_time=start,start_yaw=yaws[v.id],loaded=loaded,action_id=link,
                    job_id=job if loaded else None,graph=graphs[v.id],max_seconds=max(0,min(instance.spatial_config.max_search_seconds,deadline-now())),goal_hold=hold)
        if found['status']!='FOUND':
            timeline.pop()
            raise failed(found['status'],dict(origin=origin,destination=destination,vehicle_id=v.id,start=start,route=found))
        end=start+found['duration'];row['end']=end
        trajectories.extend(found['segments']);cursors[v.id]=end;clock=end
        locations[v.id]=dict(destination);positions[v.id]=list(endpoint_positions(instance,v)[ref(destination)]);yaws[v.id]=found['end_yaw']
        if action is not None:
            action.update(start=start,end=end);actions.append(action)
        return found
    def service(v,a):
        nonlocal clock
        duration=a.pop('_duration');start=cursors[v.id];end=start+duration
        a.update(start=start,end=end);actions.append(a)
        kind=a['type'];loaded=kind in {'D','D_sink'}
        segment=stationary(v.id,positions[v.id],yaws[v.id],start,end,loaded=loaded,
                           action_id=a['id'],job_id=a['job_id'],kind='SERVICE')
        if end>instance.horizon or not table_for(v).clear([segment]):
            raise failed('ROUTING_NOT_FOUND',dict(reason='service cannot fit reservation/horizon',action=a))
        event(v,kind,start,end,locations[v.id],locations[v.id],loaded,a['id'],a['mission_id'])
        trajectories.append(segment);cursors[v.id]=end;clock=end
    def prepare(a,v):
        a=copy.deepcopy(a);a['_duration']=a['end']-a['start']
        a['vehicle_id']=v.id if a.get('mission_id') else None
        for field in ['origin','destination']:
            if a[field]['kind']=='abstract_carrier':a[field]=dict(kind='vehicle',id=v.id)
        a['resources']=[dict(kind='vehicle',id=v.id) if r['kind']=='abstract_carrier' else r for r in a['resources']]
        return a
    job_order=sorted(instance.jobs,key=lambda j:(min(a['start'] for a in seed['actions'] if a['job_id']==j.id),j.id))
    job_vehicles={}
    for ji,job in enumerate(job_order):
        compatible=[v for v in vehicles if job.load_class in v.compatible_load_classes]
        if compatible:job_vehicles[job.id]=compatible[ji%len(compatible)]
    for ji,job in enumerate(job_order):
        compatible=[v for v in vehicles if job.load_class in v.compatible_load_classes]
        if not compatible:raise failed('ROUTING_NOT_FOUND',dict(reason='no compatible vehicle',job=job.id))
        v=job_vehicles[job.id]
        wait(v,max(clock,ticks(job.release,unit),ticks(v.availability,unit)))
        raw=[a for a in seed['actions'] if a['job_id']==job.id]
        def get(kind,op=None):return prepare(next(a for a in raw if a['type']==kind and a.get('operation_id')==op),v)
        source=dict(kind='dock',id=instance.layout.source_dock_id)
        first=get('C_source');travel(v,source,hold=first['_duration'],job=job.id)
        service(v,first)
        for index,op in enumerate(job.operations):
            move=prepare(next(a for a in raw if a['type']=='MOVE' and a['mission_id']==f'{job.id}/mission/{index}'),v)
            move.pop('_duration');unload=get('D',op.id)
            sequences[v.id].append(move['mission_id'])
            travel(v,dict(kind='dock',id=move['destination_dock_id']),loaded=True,action=move,mission=move['mission_id'],job=job.id,hold=unload['_duration'])
            service(v,unload)
            production=[get(k,op.id) for k in ['L','PROCESS','U']]
            span=sum(a['_duration'] for a in production);start=clock
            calendar=sorted(machines[production[0]['machine_id']].calendar,key=lambda w:w.start)
            for w in calendar:
                if start<w.end and start+span>w.start:start=w.end
            wait(v,start)
            for a in production:
                duration=a.pop('_duration');a.update(start=clock,end=clock+duration)
                actions.append(a);clock+=duration
            wait(v,clock)
            service(v,get('C',op.id))
        last=prepare(next(a for a in raw if a['type']=='MOVE' and a['mission_id']==f'{job.id}/mission/{len(job.operations)}'),v)
        last.pop('_duration');unload=get('D_sink')
        sequences[v.id].append(last['mission_id'])
        travel(v,dict(kind='dock',id=last['destination_dock_id']),loaded=True,action=last,mission=last['mission_id'],job=job.id,hold=unload['_duration'])
        service(v,unload)
        # Returning after each complete job makes the conservative serial repair
        # repeatable while all other vehicles remain fully represented.
        parking=dict(kind='parking',id=v.terminal_parking_id) if v.terminal_parking_id else (v.initial_location_ref.model_dump() if v.initial_location_ref else dict(kind='initial',id=v.id))
        last_use=not any(job_vehicles.get(j.id)==v for j in job_order[ji+1:])
        if v.terminal_parking_id or not last_use:travel(v,parking,job=job.id)
    for v in instance.vehicles:
        wait(v,instance.horizon)
    return dict(actions=actions,assignments=seed['assignments'],vehicle_sequences=[dict(vehicle_id=v.id,mission_ids=sequences[v.id]) for v in instance.vehicles],vehicle_timeline=timeline,trajectories=trajectories,graph_keys={vid:g['cache_key'] for vid,g in graphs.items()})


@work_budget.metered
def solve(instance,code_snapshot=None,*,root=None,max_seconds=None,max_iterations=3):
    """Return an honest FEASIBLE heuristic or UNKNOWN with retained attempts.

    max_seconds covers seed and routing wall time; each CP invocation additionally
    consumes the persistent project solver ledger. No assignment cuts are added.
    """
    from fms.domain.spatial_solution import SpatialSolution
    from fms.routing.spatial_export import assemble
    started=wall()
    allowance=max_seconds if max_seconds is not None else instance.spatial_config.max_search_seconds*max(1,len(instance.jobs))+instance.solver_config.max_time_seconds
    deadline=now()+max(0,allowance)
    digest=code_snapshot or build_snapshot()
    history=[]
    metadata=dict(bound_kind='trivial_nonnegative',optimality_certified=False,
                  refinement='serial complete-job rescheduling with full fleet reservations',
                  assignment_cuts=[],iterations=history,max_seconds=allowance,max_iterations=max_iterations)
    def failure(reason):
        metadata['routing_status']=reason
        metadata.update(work_budget.metadata(allowance))
        return SpatialSolution(instance_hash=instance.content_hash(),code_snapshot=digest,
            solver_version=ortools.__version__,method='reservation_decomposition',metadata=metadata,
            omitted_constraints=['full_arm_kinematics'],time_unit=instance.time_unit,horizon=instance.horizon,
            status='UNKNOWN',objective=None,best_bound=None,gap=None,runtime=wall()-started,
            build_runtime=0.,seeds=instance.seeds,workers=instance.solver_config.workers,
            solver_config=instance.solver_config,assignments=[],actions=[],resource_reservations=[],
            terminal_states=[],converted_data=[],model_statistics={},diagnostics=[reason],solver_invoked=False)
    if allowance<=0 or max_iterations<=0:return failure('BUDGET_EXHAUSTED')
    seed=production_seed(instance,root=root,max_seconds=max(1e-6,deadline-now()))
    metadata['production_seed']=seed['metadata']
    metadata['production_seed_hash']=seed_hash(seed)
    if not seed['actions']:return failure('BUDGET_EXHAUSTED' if seed['metadata']['status']=='UNKNOWN' else 'PRODUCTION_SEED_NOT_FOUND')
    # Try the exact seed movement window before relaxing production times. This
    # seed has zero-cost transportation, so this usually exhibits the duration
    # conflict that triggers rescheduling; it is retained as non-executable.
    probe=next(a for a in sorted(seed['actions'],key=lambda a:(a['start'],a['id'])) if a['type']=='MOVE')
    job=next(j for j in instance.jobs if j.id==probe['job_id'])
    v=next((v for v in instance.vehicles if job.load_class in v.compatible_load_classes),None)
    if v is None:return failure('ROUTING_NOT_FOUND')
    holds=[stationary(other.id,other.initial_position,other.initial_yaw,0,instance.horizon)
           for other in instance.vehicles if other.id!=v.id]
    found=route(instance,v,'dock:'+probe['origin_dock_id'],'dock:'+probe['destination_dock_id'],
                start_time=probe['start'],loaded=True,action_id=probe['id'],job_id=job.id,
                reservations=ReservationTable(instance,holds),latest_arrival=probe['end'],
                max_seconds=max(0,min(instance.spatial_config.max_search_seconds,deadline-now())))
    history.append(dict(iteration=0,stage='seed_fixed_window_probe',candidate_hash=_hash(seed['actions']),
                        candidate_actions=seed['actions'],status=found['status'],route=found,
                        executable=False,reason='production seed requires full route/reschedule validation'))
    for iteration in range(max_iterations):
        if now()>=deadline:return failure('BUDGET_EXHAUSTED')
        try:
            candidate=_serial_refinement(instance,seed,deadline,priority_offset=iteration%len(instance.vehicles))
        except RoutingFailure as exc:
            history.append(dict(iteration=iteration+1,stage='serial_refinement',status=exc.status,
                                priority_offset=iteration%len(instance.vehicles),failure=exc.details,executable=False))
            if exc.status=='BUDGET_EXHAUSTED':return failure(exc.status)
            continue
        objective=max(a['end'] for a in candidate['actions'] if a['type']=='D_sink')
        history.append(dict(iteration=iteration+1,stage='serial_refinement',status='CANDIDATE',
                            candidate_hash=_hash(candidate),priority_offset=iteration%len(instance.vehicles),
                            executable=False))
        metadata['graph_keys']=candidate.pop('graph_keys')
        history[-1]['candidate_hash']=_hash(candidate)
        metadata['routing_status']='FOUND'
        metadata['seed_solver_usage']=seed['metadata']
        metadata.update(work_budget.metadata(allowance))
        result=assemble(instance,**candidate,code_snapshot=digest,solver_version=ortools.__version__,
                        method='reservation_decomposition',metadata=metadata,status='FEASIBLE',
                        objective=objective,best_bound=0.,gap=objective/max(1,objective),
                        runtime=wall()-started,build_runtime=0.,solver_invoked=False,
                        diagnostics=['Constructive rescheduling; zero bound is trivial, not a CP certificate.'])
        from fms.validation.spacetime import verify
        checked=verify(instance,result.model_dump(mode='json'))
        history[-1]['validation']=dict(valid=checked['valid'],diagnostics=checked.get('diagnostics',[]))
        if not checked['valid']:
            history[-1]['status']='INVALID_TRAJECTORY'
            history[-1]['candidate']=candidate
            continue
        # The independent replay workflow still controls promotion to executable.
        result.metadata['iterations']=history
        return result
    return failure('INVALID_TRAJECTORY' if history and history[-1]['status']=='INVALID_TRAJECTORY' else 'ROUTING_NOT_FOUND')
