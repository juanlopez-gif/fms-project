"""P2 CP-SAT handling, finite buffers and abstract directed transport.

No real vehicle assignment, aggregate fleet capacity or collision claim is made.
"""
from dataclasses import dataclass
from math import dist
import time
import json
import ortools
from ortools.sat.python import cp_model
from fms.domain.schemas import Instance
from fms.domain.units import ticks
from fms.domain.handling_solution import HandlingSolution
from fms.orchestration.snapshot import build_snapshot
from fms.orchestration.solver_budget import budgeted_solve

OMITTED = ['vehicle_assignment','aggregate_fleet_capacity','empty_travel','vehicle_position_continuity','vehicle_kinematics','spatial_collisions','full_arm_kinematics']


def validate_profile(instance):
    if instance.layout.source_dock_id is None or instance.layout.sink_dock_id is None:
        raise ValueError('HANDLING_PROFILE: explicit source_dock_id and sink_dock_id required')
    if instance.handling_transport is None:
        raise ValueError('HANDLING_PROFILE: directed handling_transport matrix required')
    if instance.obstacles:
        raise ValueError('UNSUPPORTED_FEATURE: P2 circular arm profile with obstacles; geometry phase required')
    times={(t.origin_dock_id,t.destination_dock_id):t.duration for t in instance.handling_transport.travel_times}
    machines={m.id:m for m in instance.machines}
    for job in instance.jobs:
        origins=[instance.layout.source_dock_id]
        for op in job.operations:
            destinations=[machines[a.machine_id].dock for a in op.alternatives]
            for a in origins:
                for b in destinations:
                    if (a,b) not in times: raise ValueError(f'HANDLING_PROFILE: missing directed travel {a}->{b}')
            origins=destinations
        for a in origins:
            if (a,instance.layout.sink_dock_id) not in times:
                raise ValueError(f'HANDLING_PROFILE: missing directed travel {a}->{instance.layout.sink_dock_id}')


def action_id(*parts): return 'action:'+json.dumps(parts,ensure_ascii=False,separators=(',',':'))

def carrier(job_id,index): return f'{job_id}/mission/{index}'
def location(kind,ident): return {'kind':kind,'id':ident}
def resource(kind,ident): return {'kind':kind,'id':ident}


@dataclass
class HandlingModel:
    model: cp_model.CpModel
    action_times: dict
    choices: dict
    exports: list
    reservations: list
    makespan: object
    terminals: list
    diagnostics: list
    converted: list
    missions: list
    dock_intervals: dict


def build_model(instance:Instance, *, fleet=False, spatial=False)->HandlingModel:
    instance=Instance.model_validate(instance.model_dump())
    if spatial and not fleet: raise ValueError('spatial core requires fleet=True')
    if not fleet: validate_profile(instance)
    if fleet and (instance.layout.source_dock_id is None or instance.layout.sink_dock_id is None): raise ValueError('UNSUPPORTED: explicit source and sink docks required')
    model=cp_model.CpModel(); H=instance.horizon; unit=instance.time_unit.seconds_per_tick
    machines={m.id:m for m in instance.machines}; buffers={b.id:b for b in instance.buffers}; docks={d.id:d for d in instance.docks}
    arm_intervals={r.id:[] for r in instance.arms}; dock_intervals={d.id:[] for d in instance.docks}
    machine_intervals={m.id:[] for m in instance.machines}; buffer_intervals={b.id:[] for b in instance.buffers}
    times={(t.origin_dock_id,t.destination_dock_id):ticks(t.duration,unit) for t in instance.handling_transport.travel_times} if not fleet else {}
    action_times={};choices={};exports=[];reservations=[];terminals=[];diagnostics=[];converted=[];missions=[]
    for machine in instance.machines:
        union=[]
        for w in sorted(machine.calendar,key=lambda w:w.start):
            if union and w.start<=union[-1][1]: union[-1]=(union[-1][0],max(union[-1][1],w.end))
            else: union.append((w.start,w.end))
        for i,(s,e) in enumerate(union):machine_intervals[machine.id].append(model.new_fixed_size_interval_var(s,e-s,f'calendar:{machine.id}:{i}'))
    def new_action(job,op,kind,key=None):
        key=key or (job.id,op,kind)
        s=model.new_int_var(0,H,f'{key}:s');e=model.new_int_var(0,H,f'{key}:e');action_times[key]=(s,e)
        return s,e
    def reserve(kind,ident,job,op,mission,start,end,presence):
        if fleet and kind in {'dock','abstract_carrier'}: return
        size=model.new_int_var(0,H,f'{kind}:{ident}:{job}:{op}:{mission}:size');model.add(size==end-start).only_enforce_if(presence)
        interval=model.new_optional_interval_var(start,size,end,presence,f'{kind}:{ident}:{job}:{op}:{mission}')
        row={'kind':kind,'resource_id':ident,'job_id':job,'operation_id':op,'mission_id':mission,'start':start,'end':end,'demand':1}
        reservations.append((presence,row))
        if kind=='machine':machine_intervals[ident].append(interval)
        elif kind=='buffer':buffer_intervals[ident].append(interval)
        elif kind=='dock':dock_intervals[ident].append(interval)
    def handling(job,op,kind,start,end,origin,destination,points,permission,presence,extra,machine=None,mission=None):
        eligible=[r for r in instance.arms if permission(r) and all(dist(r.position,p)<=r.reach+1e-9 for p in points)
            and (not spatial or all(dist(r.position,[max(o.minimum[k],min(r.position[k],o.maximum[k])) for k in range(2)])>r.reach+instance.spatial_config.tolerance for o in instance.obstacles))]
        selected=[]
        for arm in eligible:
            y=model.new_bool_var(f'arm:{job.id}:{op}:{kind}:{machine}:{arm.id}');selected.append(y)
            interval=model.new_optional_interval_var(start,ticks(arm.service_duration,unit),end,y,f'handling:{job.id}:{op}:{kind}:{machine}:{arm.id}')
            arm_intervals[arm.id].append(interval)
            exports.append((y,{'id':action_id(job.id,op,kind),'type':kind,'job_id':job.id,'operation_id':op,'machine_id':machine,'mission_id':mission,'origin':origin,'destination':destination,'resources':[resource('arm',arm.id)]+extra,'start':start,'end':end}))
        model.add(sum(selected)==presence)
        if not eligible:diagnostics.append(f'DISABLED_ACTION_MODE: {job.id}/{op}/{kind}/{machine}; circular reach and logical permissions')
        return bool(eligible)
    for job in instance.jobs:
        source=instance.layout.source_dock_id;sink=instance.layout.sink_dock_id
        source_s,source_e=new_action(job,None,'C_source');model.add(source_s>=ticks(job.release,unit))
        source_possible=handling(job,None,'C_source',source_s,source_e,location('source','source'),location('abstract_carrier',carrier(job.id,0)),[instance.layout.source,docks[source].position],lambda r:r.serves_source,1,[resource('dock',source),resource('abstract_carrier',carrier(job.id,0))],mission=carrier(job.id,0))
        if not source_possible:diagnostics.append(f'NO_COMPATIBLE_MODE: {job.id}/C_source')
        previous_modes=[(1,source)];previous_C=(source_s,source_e)
        for index,op in enumerate(job.operations):
            intervals={k:new_action(job,op.id,k) for k in ['D','L','PROCESS','U','C']}
            for a,b in zip(['D','L','PROCESS','U'],['L','PROCESS','U','C']):model.add(intervals[a][1]<=intervals[b][0])
            mode_list=[];possible_alternatives=[]
            for alternative in op.alternatives:
                machine=machines[alternative.machine_id];x=model.new_bool_var(f'x:{op.id}:{machine.id}');choices[op.id,machine.id]=x;mode_list.append((x,machine.dock))
                bi,bo=buffers[machine.in_buffer],buffers[machine.out_buffer];dock=docks[machine.dock]
                permission=lambda r,mid=machine.id:mid in r.compatible_machines
                possible_actions=[]
                for kind,origin,destination,points,extra,mission in [
                    ('D',location('abstract_carrier',carrier(job.id,index)),location('buffer',bi.id),[dock.position,bi.position],[resource('dock',dock.id),resource('abstract_carrier',carrier(job.id,index))],carrier(job.id,index)),
                    ('L',location('buffer',bi.id),location('machine',machine.id),[bi.position,machine.position],[resource('machine',machine.id)],None),
                    ('U',location('machine',machine.id),location('buffer',bo.id),[machine.position,bo.position],[resource('machine',machine.id)],None),
                    ('C',location('buffer',bo.id),location('abstract_carrier',carrier(job.id,index+1)),[bo.position,dock.position],[resource('dock',dock.id),resource('abstract_carrier',carrier(job.id,index+1))],carrier(job.id,index+1))]:
                    possible_actions.append(handling(job,op.id,kind,*intervals[kind],origin,destination,points,permission,x,extra,machine.id,mission))
                possible_alternatives.append(all(possible_actions))
                ps,pe=intervals['PROCESS'];model.new_optional_interval_var(ps,ticks(alternative.duration,unit),pe,x,f'process:{op.id}:{machine.id}')
                exports.append((x,{'id':action_id(job.id,op.id,'PROCESS'),'type':'PROCESS','job_id':job.id,'operation_id':op.id,'machine_id':machine.id,'origin':location('machine',machine.id),'destination':location('machine',machine.id),'resources':[resource('machine',machine.id)],'start':ps,'end':pe}))
                reserve('machine',machine.id,job.id,op.id,None,intervals['L'][0],intervals['U'][1],x)
                reserve('buffer',bi.id,job.id,op.id,None,intervals['D'][0],intervals['L'][1],x)
                reserve('buffer',bo.id,job.id,op.id,None,intervals['U'][0],intervals['C'][1],x)
            if not any(possible_alternatives):diagnostics.append(f'NO_COMPATIBLE_MODE: {job.id}/{op.id}')
            model.add_exactly_one([x for x,_ in mode_list])
            move_s,move_e=new_action(job,str(index),'MOVE');model.add(move_e>=move_s);model.add(previous_C[1]<=move_s);model.add(move_e<=intervals['D'][0])
            for x,a in previous_modes:
                for y,b in mode_list:
                    z=model.new_bool_var(f'edge:{job.id}:{index}:{a}:{b}');model.add(z<=x);model.add(z<=y);model.add(z>=x+y-1)
                    if not fleet: model.new_optional_interval_var(move_s,times[a,b],move_e,z,f'move:{job.id}:{index}:{a}:{b}')
                    reserve('dock',a,job.id,None,carrier(job.id,index),previous_C[0],move_s,z)
                    reserve('dock',b,job.id,None,carrier(job.id,index),move_e,intervals['D'][1],z)
                    exports.append((z,{'id':action_id(job.id,None,'MOVE',index),'type':'MOVE','job_id':job.id,'mission_id':carrier(job.id,index),'origin_dock_id':a,'destination_dock_id':b,'origin':location('abstract_carrier',carrier(job.id,index)),'destination':location('abstract_carrier',carrier(job.id,index)),'resources':[resource('abstract_carrier',carrier(job.id,index))],'start':move_s,'end':move_e}))
            missions.append(dict(id=carrier(job.id,index),job=job.id,load=previous_C,move=(move_s,move_e),unload=intervals['D'],origins=previous_modes,destinations=mode_list))
            reserve('abstract_carrier',carrier(job.id,index),job.id,None,carrier(job.id,index),previous_C[0],intervals['D'][1],1)
            previous_modes=mode_list;previous_C=intervals['C']
        last=len(job.operations);sink_s,sink_e=new_action(job,None,'D_sink')
        sink_possible=handling(job,None,'D_sink',sink_s,sink_e,location('abstract_carrier',carrier(job.id,last)),location('sink','sink'),[docks[sink].position,instance.layout.sink],lambda r:r.serves_sink,1,[resource('dock',sink),resource('abstract_carrier',carrier(job.id,last))],mission=carrier(job.id,last))
        if not sink_possible:diagnostics.append(f'NO_COMPATIBLE_MODE: {job.id}/D_sink')
        ms,me=new_action(job,str(last),'MOVE');model.add(me>=ms);model.add(previous_C[1]<=ms);model.add(me<=sink_s)
        for x,a in previous_modes:
            if not fleet: model.new_optional_interval_var(ms,times[a,sink],me,x,f'last_move:{job.id}:{a}')
            reserve('dock',a,job.id,None,carrier(job.id,last),previous_C[0],ms,x)
            reserve('dock',sink,job.id,None,carrier(job.id,last),me,sink_e,x)
            exports.append((x,{'id':action_id(job.id,None,'MOVE',last),'type':'MOVE','job_id':job.id,'mission_id':carrier(job.id,last),'origin_dock_id':a,'destination_dock_id':sink,'origin':location('abstract_carrier',carrier(job.id,last)),'destination':location('abstract_carrier',carrier(job.id,last)),'resources':[resource('abstract_carrier',carrier(job.id,last))],'start':ms,'end':me}))
        missions.append(dict(id=carrier(job.id,last),job=job.id,load=previous_C,move=(ms,me),unload=(sink_s,sink_e),origins=previous_modes,destinations=[(1,sink)]))
        reserve('abstract_carrier',carrier(job.id,last),job.id,None,carrier(job.id,last),previous_C[0],sink_e,1)
        terminals.append({'job_id':job.id,'end':sink_e,'location':location('sink','sink')})
    for intervals in list(arm_intervals.values())+list(dock_intervals.values())+list(machine_intervals.values()):model.add_no_overlap(intervals)
    for b in instance.buffers:model.add_cumulative(buffer_intervals[b.id],[1]*len(buffer_intervals[b.id]),b.capacity)
    makespan=model.new_int_var(0,H,'sink_makespan');model.add_max_equality(makespan,[t['end'] for t in terminals]);model.minimize(makespan)
    converted=[{'kind':'handling','arm_id':r.id,'original_seconds':r.service_duration,'ticks':ticks(r.service_duration,unit)} for r in instance.arms]
    converted += [{'kind':'travel','origin':t.origin_dock_id,'destination':t.destination_dock_id,'original_seconds':t.duration,'ticks':ticks(t.duration,unit)} for t in (instance.handling_transport.travel_times if not fleet else [])]
    converted += [{'kind':'process','operation_id':o.id,'machine_id':a.machine_id,'original_seconds':a.duration,'ticks':ticks(a.duration,unit)} for j in instance.jobs for o in j.operations for a in o.alternatives]
    converted += [{'kind':'release','job_id':j.id,'original_seconds':j.release,'ticks':ticks(j.release,unit)} for j in instance.jobs]
    return HandlingModel(model,action_times,choices,exports,reservations,makespan,terminals,diagnostics,converted,missions,dock_intervals)


def solve(instance:Instance,code_snapshot=None,*,root=None):
    instance=Instance.model_validate(instance.model_dump());validate_profile(instance)
    digest=code_snapshot or build_snapshot();t0=time.perf_counter()
    try:
        built=build_model(instance);build_runtime=time.perf_counter()-t0
        solver=cp_model.CpSolver();solver.parameters.max_time_in_seconds=instance.solver_config.max_time_seconds;solver.parameters.num_search_workers=instance.solver_config.workers;solver.parameters.random_seed=instance.solver_config.random_seed
    except (ValueError,TypeError,OverflowError) as exc:
        return HandlingSolution(instance_hash=instance.content_hash(),code_snapshot=digest,solver_version=ortools.__version__,omitted_constraints=OMITTED,time_unit=instance.time_unit,horizon=instance.horizon,status='MODEL_INVALID',objective=None,best_bound=None,gap=None,runtime=0.0,build_runtime=time.perf_counter()-t0,seeds=instance.seeds,workers=instance.solver_config.workers,solver_config=instance.solver_config,assignments=[],actions=[],resource_reservations=[],terminal_states=[],converted_data=[],model_statistics={},diagnostics=[f'model_construction_error: {type(exc).__name__}: {exc}'],solver_invoked=False)
    validation=built.model.validate();outcome=budgeted_solve(solver,built.model,root=root);status_code=outcome.status;status=solver.status_name(status_code);incumbent=status in {'OPTIMAL','FEASIBLE'}
    def extract(row):return {k:solver.value(v) if k in {'start','end'} else v for k,v in row.items()}
    actions=[extract(row) for presence,row in built.exports if incumbent and solver.value(presence)]
    reservations=[extract(row) for presence,row in built.reservations if incumbent and solver.value(presence)]
    terminals=[extract(row) for row in built.terminals] if incumbent else []
    assignments=[{'job_id':j.id,'operation_id':o.id,'machine_id':a.machine_id} for j in instance.jobs for o in j.operations for a in o.alternatives if incumbent and solver.value(built.choices[o.id,a.machine_id])]
    objective=solver.value(built.makespan) if incumbent else None;bound=solver.best_objective_bound if outcome.invoked and (incumbent or status=='UNKNOWN') else None
    diagnostics=built.diagnostics.copy()
    if outcome.reason:diagnostics.append(outcome.reason)
    if validation:diagnostics.append('MODEL_INVALID: '+validation)
    if status=='INFEASIBLE':diagnostics.append('NO_COMPATIBLE_MODE' if any(d.startswith('NO_COMPATIBLE_MODE') for d in diagnostics) else 'HORIZON_OR_RESOURCE_INFEASIBLE: supplied horizon, handling resources and directed travel')
    if status=='UNKNOWN':diagnostics.append('BUDGET_EXHAUSTED_WITHOUT_INCUMBENT: not an infeasibility proof')
    return HandlingSolution(instance_hash=instance.content_hash(),code_snapshot=digest,solver_version=ortools.__version__,omitted_constraints=OMITTED,time_unit=instance.time_unit,horizon=instance.horizon,status=status,objective=objective,best_bound=bound,gap=max(0.0,objective-bound)/max(1,abs(objective)) if incumbent else None,runtime=solver.wall_time if outcome.invoked else 0.0,build_runtime=build_runtime,seeds=instance.seeds,workers=instance.solver_config.workers,solver_config=instance.solver_config,assignments=assignments,actions=actions,resource_reservations=reservations,terminal_states=terminals,converted_data=built.converted,model_statistics={'variables':len(built.model.proto.variables),'constraints':len(built.model.proto.constraints)},diagnostics=diagnostics,solver_invoked=outcome.invoked,effective_solver_time_limit=outcome.allowance_seconds)
