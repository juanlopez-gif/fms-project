"""P3 fleet provider over the shared physical handling core."""
from pathlib import Path
import time
import ortools
from ortools.sat.python import cp_model
from fms.domain.schemas import Instance
from fms.domain.units import ticks
from fms.domain.fleet_solution import FleetSolution
from fms.scheduling.handling_model import build_model as handling_core
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve

OMITTED=['vehicle_kinematics','spatial_collisions','full_arm_kinematics']
def loc(kind,ident): return {'kind':kind,'id':ident}
def initial(v): return v.initial_location_ref.model_dump() if v.initial_location_ref else loc('initial',v.id)
def key(location): return (location['kind'],location['id'])

def validate_profile(instance):
    if instance.fleet_transport is None: raise ValueError('FLEET_PROFILE: fleet_transport required')
    if instance.layout.source_dock_id is None or instance.layout.sink_dock_id is None: raise ValueError('FLEET_PROFILE: source/sink docks required')
    if instance.obstacles: raise ValueError('UNSUPPORTED_FEATURE: temporal circular arm reach with obstacles')


def mission_circuit(model, selected):
    """Open chain via logical depot closure; works for zero/one/many nodes."""
    idle=model.new_bool_var('idle');model.add(sum(selected)==0).only_enforce_if(idle);model.add(sum(selected)>=1).only_enforce_if(idle.Not())
    arcs=[(0,0,idle)];links={}
    for i,z in enumerate(selected,1):
        arcs.append((i,i,z.Not()))
        for a,b in [(0,i),(i,0)]:
            q=model.new_bool_var(f'arc:{a}:{b}');model.add(q<=z);arcs.append((a,b,q));links[a,b]=q
    for i,z in enumerate(selected,1):
        for j,w in enumerate(selected,1):
            if i==j:continue
            q=model.new_bool_var(f'arc:{i}:{j}');model.add(q<=z);model.add(q<=w);arcs.append((i,j,q));links[i,j]=q
    model.add_circuit(arcs)
    return idle,links


def build_model(instance):
    validate_profile(instance);built=handling_core(instance,fleet=True);m=built.model;H=instance.horizon;unit=instance.time_unit.seconds_per_tick
    travel={(t.vehicle_id,t.mode,t.origin.kind,t.origin.id,t.destination.kind,t.destination.id):ticks(t.duration,unit) for t in instance.fleet_transport.travel_times}
    def duration(v,mode,a,b):
        k=(v,mode,*key(a),*key(b))
        if k not in travel: raise ValueError(f'FLEET_PROFILE: missing directed {k}')
        return travel[k]
    def both(*conditions):
        z=m.new_bool_var('conjunction')
        for c in conditions:m.add(z<=c)
        m.add(z>=sum(conditions)-len(conditions)+1)
        return z
    fleet_res=[];empty=[];selection={};circuits={};movement=[];terminal=[]
    occupancy={('dock',d.id):[] for d in instance.docks};occupancy.update({('parking',p.id):[] for p in instance.parking_slots})
    def reserve(kind,ident,v,start,end,p,mission=None):
        size=m.new_int_var(0,H,'dwell_size');m.add(size==end-start).only_enforce_if(p)
        interval=m.new_optional_interval_var(start,size,end,p,'fleet_occupancy')
        row=dict(kind=kind,resource_id=ident,vehicle_id=v,mission_id=mission,start=start,end=end,demand=1);fleet_res.append((p,row))
        if kind!='vehicle':occupancy[kind,ident].append(interval)
        return interval
    def stationary(location,v,start,end,p):
        if location['kind'] in {'dock','parking'}:reserve(location['kind'],location['id'],v,start,end,p)
    def empty_move(v,a,b,start,end,p):
        d=duration(v.id,'empty',a,b);m.new_optional_interval_var(start,d,end,p,'empty_move');movement.append(d*p)
        empty.append((p,dict(vehicle_id=v.id,origin=a,destination=b,start=start,end=end)))
    jobs={j.id:j for j in instance.jobs}
    for mission in built.missions:
        choices=[]
        for v in instance.vehicles:
            z=m.new_bool_var('assigned');selection[mission['id'],v.id]=z;choices.append(z)
            if jobs[mission['job']].load_class not in v.compatible_load_classes:m.add(z==0)
        m.add_exactly_one(choices)
        if not any(jobs[mission['job']].load_class in v.compatible_load_classes for v in instance.vehicles):built.diagnostics.append(f"NO_COMPATIBLE_VEHICLE: {mission['job']}")
    for v in instance.vehicles:
        zs=[selection[t['id'],v.id] for t in built.missions];idle,arcs=mission_circuit(m,zs);circuits[v.id]=(idle,arcs)
        vehicle_intervals=[];arrivals=[];departures=[]
        for i,t in enumerate(built.missions):
            z=zs[i];arr=m.new_int_var(0,H,'empty_arrival');dep=m.new_int_var(0,H,'empty_departure');arrivals.append(arr);departures.append(dep)
            m.add(arr<=t['load'][0]).only_enforce_if(z);m.add(dep>=t['unload'][1]).only_enforce_if(z)
            vehicle_intervals.append(reserve('vehicle',v.id,v.id,t['load'][0],t['unload'][1],z,t['id']))
            for x,a in t['origins']:
                stationary(loc('dock',a),v.id,arr,t['move'][0],both(z,x))
                for y,b in t['destinations']:
                    p=both(z,x,y)
                    if jobs[t['job']].load_class in v.compatible_load_classes:
                        d=duration(v.id,'loaded',loc('dock',a),loc('dock',b));m.new_optional_interval_var(t['move'][0],d,t['move'][1],p,'loaded_move');movement.append(d*p)
            for y,b in t['destinations']:stationary(loc('dock',b),v.id,t['move'][1],dep,both(z,y))
        m.add_no_overlap(vehicle_intervals)
        stationary(initial(v),v.id,0,H,idle)
        terminal.append((idle,dict(vehicle_id=v.id,location=initial(v),start=0,end=H,loaded=False)))
        for (a,b),q in arcs.items():
            if any(jobs[built.missions[n-1]['job']].load_class not in v.compatible_load_classes for n in (a,b) if n):continue
            if a==0:
                t=built.missions[b-1];depart=m.new_int_var(0,H,'initial_departure');m.add(depart>=ticks(v.availability,unit)).only_enforce_if(q)
                stationary(initial(v),v.id,0,depart,q)
                for x,dock in t['origins']:empty_move(v,initial(v),loc('dock',dock),depart,arrivals[b-1],both(q,x))
            elif b==0:
                t=built.missions[a-1]
                if v.terminal_parking_id:
                    arrival=m.new_int_var(0,H,'parking_arrival');parking=loc('parking',v.terminal_parking_id)
                    for x,dock in t['destinations']:empty_move(v,loc('dock',dock),parking,departures[a-1],arrival,both(q,x))
                    stationary(parking,v.id,arrival,H,q);terminal.append((q,dict(vehicle_id=v.id,location=parking,start=arrival,end=H,loaded=False)))
                else:
                    m.add(departures[a-1]==H).only_enforce_if(q)
                    for x,dock in t['destinations']:terminal.append((both(q,x),dict(vehicle_id=v.id,location=loc('dock',dock),start=t['unload'][1],end=H,loaded=False)))
            else:
                t,u=built.missions[a-1],built.missions[b-1]
                for x,source in t['destinations']:
                    for y,dest in u['origins']:empty_move(v,loc('dock',source),loc('dock',dest),departures[a-1],arrivals[b-1],both(q,x,y))
    for intervals in occupancy.values():m.add_no_overlap(intervals)
    # Half-open dwell intervals intentionally stop at H. Vehicles still exist
    # in the terminal state at H, even when the last arrival is exactly H.
    for kind,ident in occupancy:
        present=[p for p,row in terminal if row['location']==loc(kind,ident)]
        capacity=next(r.capacity for r in (instance.docks if kind=='dock' else instance.parking_slots) if r.id==ident)
        m.add(sum(present)<=capacity)
    built.fleet=dict(reservations=fleet_res,empty=empty,selection=selection,circuits=circuits,movement=sum(movement),terminal=terminal)
    return built


def solve(instance,code_snapshot=None,*,root=None):
    instance=Instance.model_validate(instance.model_dump());validate_profile(instance)
    digest=code_snapshot or snapshot((root or Path.cwd()).resolve());start=time.perf_counter()
    try:built=build_model(instance)
    except (OverflowError,TypeError) as exc:
        return FleetSolution(instance_hash=instance.content_hash(),code_snapshot=digest,solver_version=ortools.__version__,omitted_constraints=OMITTED,time_unit=instance.time_unit,horizon=instance.horizon,status='MODEL_INVALID',objective=None,best_bound=None,gap=None,runtime=0.,build_runtime=time.perf_counter()-start,seeds=instance.seeds,workers=instance.solver_config.workers,solver_config=instance.solver_config,assignments=[],actions=[],resource_reservations=[],terminal_states=[],converted_data=[],model_statistics={},diagnostics=[f'model_construction_error: {type(exc).__name__}: {exc}'],solver_invoked=False,vehicle_sequences=[],vehicle_timeline=[],vehicle_terminal_states=[],vehicle_reservations=[],movement_objective=None,optimization_passes=[],lexicographic_optimal=False)
    build_runtime=time.perf_counter()-start
    def search():
        solver=cp_model.CpSolver();solver.parameters.max_time_in_seconds=instance.solver_config.max_time_seconds;solver.parameters.num_search_workers=instance.solver_config.workers;solver.parameters.random_seed=instance.solver_config.random_seed
        outcome=budgeted_solve(solver,built.model,root=root);status=solver.status_name(outcome.status)
        return solver,outcome,status
    solver,outcome,status=search();inc=status in {'OPTIMAL','FEASIBLE'}
    primary_obj=solver.value(built.makespan) if inc else None;primary_bound=solver.best_objective_bound if outcome.invoked and (inc or status=='UNKNOWN') else None
    def pass_result(s,o,st,objective):
        value=s.value(objective) if st in {'OPTIMAL','FEASIBLE'} else None
        bound=s.best_objective_bound if o.invoked and st in {'OPTIMAL','FEASIBLE','UNKNOWN'} else None
        gap=max(0.,value-bound)/max(1,abs(value)) if value is not None else None
        return dict(status=st,objective=value,best_bound=bound,gap=gap,runtime=s.wall_time if o.invoked else 0.,solver_invoked=o.invoked,effective_solver_time_limit=o.allowance_seconds)
    passes=[pass_result(solver,outcome,status,built.makespan)]
    if inc:
        built.model.add(built.makespan==primary_obj);built.model.minimize(built.fleet['movement'])
        secondary,second_out,second_status=search();passes.append(pass_result(secondary,second_out,second_status,built.fleet['movement']))
        if second_status in {'OPTIMAL','FEASIBLE'}:solver=secondary
    def extract(row):return {k:solver.value(v) if k in {'start','end'} and not isinstance(v,int) else v for k,v in row.items()}
    actions=[];sequences=[];timeline=[];vehicle_terms=[];vehicle_res=[];reservations=[];terminals=[];assignments=[]
    if inc:
        assignments=[dict(job_id=j.id,operation_id=o.id,machine_id=a.machine_id) for j in instance.jobs for o in j.operations for a in o.alternatives if solver.value(built.choices[o.id,a.machine_id])]
        mission_vehicle={t['id']:next(v.id for v in instance.vehicles if solver.value(built.fleet['selection'][t['id'],v.id])) for t in built.missions}
        for p,row in built.exports:
            if not solver.value(p):continue
            row=extract(row);vid=mission_vehicle.get(row.get('mission_id'));row['vehicle_id']=vid
            for field in ['origin','destination']:
                if row[field]['kind']=='abstract_carrier':row[field]=loc('vehicle',vid)
            row['resources']=[dict(kind='vehicle',id=vid) if r['kind']=='abstract_carrier' else r for r in row['resources']];actions.append(row)
        reservations=[extract(r) for p,r in built.reservations if solver.value(p)];terminals=[extract(r) for r in built.terminals]
        vehicle_terms=[extract(r) for p,r in built.fleet['terminal'] if solver.value(p)]
        vehicle_res=[extract(r) for p,r in built.fleet['reservations'] if solver.value(p)]
        empties=[extract(r) for p,r in built.fleet['empty'] if solver.value(p)]
        for v in instance.vehicles:
            idle,arcs=built.fleet['circuits'][v.id];order=[];node=0
            if not solver.value(idle):
                while True:
                    node=next(b for (a,b),p in arcs.items() if a==node and solver.value(p))
                    if node==0:break
                    order.append(built.missions[node-1]['id'])
            sequences.append(dict(vehicle_id=v.id,mission_ids=order));events=[]
            # Stable order comes from the circuit, not IDs or zero-duration sorting.
            empty_rows=[r for r in empties if r['vehicle_id']==v.id]
            for i,mid in enumerate(order):
                mission_actions={a['type']:a for a in actions if a.get('mission_id')==mid};move=mission_actions['MOVE'];load=next(a for k,a in mission_actions.items() if k in {'C','C_source'});unload=next(a for k,a in mission_actions.items() if k in {'D','D_sink'})
                source=initial(v) if i==0 else loc('dock',next(a for a in actions if a.get('mission_id')==order[i-1] and a['type']=='MOVE')['destination_dock_id'])
                empty=next(r for r in empty_rows if r['origin']==source and r['destination']==loc('dock',move['origin_dock_id']) and r['end']<=load['start'] and r['start']>=(0 if i==0 else next(a for a in actions if a.get('mission_id')==order[i-1] and a['type'] in {'D','D_sink'})['end']))
                empty_rows.remove(empty);events.append(dict(type='EMPTY_MOVE',mission_id=mid,action_id=None,loaded=False,**empty))
                for a in [load,move,unload]:
                    origin=loc('dock',move['origin_dock_id'] if a is not unload else move['destination_dock_id']);destination=loc('dock',move['destination_dock_id']) if a is move else origin
                    events.append(dict(type=a['type'],vehicle_id=v.id,mission_id=mid,action_id=a['id'],start=a['start'],end=a['end'],origin=origin,destination=destination,loaded=a is not load))
            for e in empty_rows:events.append(dict(type='EMPTY_MOVE',mission_id=None,action_id=None,loaded=False,**e))
            cursor=0;where=initial(v);loaded=False
            for event in events:
                if cursor<event['start']:timeline.append(dict(id=f'timeline:{len(timeline)}',type='WAIT',vehicle_id=v.id,mission_id=None,action_id=None,start=cursor,end=event['start'],origin=where,destination=where,loaded=loaded))
                event['id']=f'timeline:{len(timeline)}';timeline.append(event);cursor=event['end'];where=event['destination']
                loaded=event['type'] in {'C','C_source','MOVE'}
            if cursor<instance.horizon:timeline.append(dict(id=f'timeline:{len(timeline)}',type='WAIT',vehicle_id=v.id,mission_id=None,action_id=None,start=cursor,end=instance.horizon,origin=where,destination=where,loaded=False))
    diagnostics=built.diagnostics.copy()
    if outcome.reason:diagnostics.append(outcome.reason)
    if status=='INFEASIBLE':diagnostics.append('NO_COMPATIBLE_VEHICLE' if any('NO_COMPATIBLE_VEHICLE' in d for d in diagnostics) else 'HORIZON_OR_RESOURCE_INFEASIBLE')
    converted=built.converted+[dict(kind='fleet_travel',**t.model_dump(),ticks=ticks(t.duration,instance.time_unit.seconds_per_tick)) for t in instance.fleet_transport.travel_times]
    return FleetSolution(instance_hash=instance.content_hash(),code_snapshot=digest,solver_version=ortools.__version__,omitted_constraints=OMITTED,time_unit=instance.time_unit,horizon=instance.horizon,status=status,objective=primary_obj,best_bound=primary_bound,gap=max(0.,primary_obj-primary_bound)/max(1,abs(primary_obj)) if inc else None,runtime=sum(p['runtime'] for p in passes),build_runtime=build_runtime,seeds=instance.seeds,workers=instance.solver_config.workers,solver_config=instance.solver_config,assignments=assignments,actions=actions,resource_reservations=reservations,terminal_states=terminals,converted_data=converted,model_statistics={'variables':len(built.model.proto.variables),'constraints':len(built.model.proto.constraints)},diagnostics=diagnostics,solver_invoked=outcome.invoked,effective_solver_time_limit=outcome.allowance_seconds,vehicle_sequences=sequences,vehicle_timeline=timeline,vehicle_terminal_states=vehicle_terms,vehicle_reservations=vehicle_res,movement_objective=solver.value(built.fleet['movement']) if inc else None,optimization_passes=passes,lexicographic_optimal=len(passes)==2 and all(p['status']=='OPTIMAL' for p in passes))
