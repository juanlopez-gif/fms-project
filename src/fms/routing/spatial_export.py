"""Construct redundant export evidence from actual actions and fleet timelines."""
import math
from fms.domain.spatial_solution import SpatialSolution
from fms.domain.units import ticks


def assemble(instance,actions,assignments,vehicle_sequences,vehicle_timeline,trajectories,**result):
    actions=[dict(a) for a in actions]
    for a in actions:a.setdefault('vehicle_id',None)
    machines={m.id:m for m in instance.machines}
    reservations=[];terminals=[];vehicle_res=[];vehicle_terms=[]
    for job in instance.jobs:
        ja=[a for a in actions if a['job_id']==job.id]
        for op in job.operations:
            row={a['type']:a for a in ja if a.get('operation_id')==op.id}
            machine=machines[row['PROCESS']['machine_id']]
            for kind,rid,s,e in [('machine',machine.id,row['L']['start'],row['U']['end']),('buffer',machine.in_buffer,row['D']['start'],row['L']['end']),('buffer',machine.out_buffer,row['U']['start'],row['C']['end'])]:
                reservations.append(dict(kind=kind,resource_id=rid,job_id=job.id,operation_id=op.id,mission_id=None,start=s,end=e,demand=1))
        sink=next(a for a in ja if a['type']=='D_sink')
        terminals.append(dict(job_id=job.id,end=sink['end'],location=dict(kind='sink',id='sink')))
    for seq in vehicle_sequences:
        vid=seq['vehicle_id'];v=next(v for v in instance.vehicles if v.id==vid)
        entries=[e for e in vehicle_timeline if e['vehicle_id']==vid]
        for mid in seq['mission_ids']:
            ma=[a for a in actions if a.get('mission_id')==mid]
            load=next(a for a in ma if a['type'] in {'C','C_source'});unload=next(a for a in ma if a['type'] in {'D','D_sink'})
            vehicle_res.append(dict(kind='vehicle',resource_id=vid,vehicle_id=vid,mission_id=mid,start=load['start'],end=unload['end'],demand=1))
        dwell=[]
        for e in entries:
            if e['type'] in {'MOVE','EMPTY_MOVE'} or e['end']==e['start']:continue
            loc=e['origin']
            if loc['kind'] not in {'dock','parking'}:continue
            if dwell and dwell[-1]['kind']==loc['kind'] and dwell[-1]['resource_id']==loc['id'] and dwell[-1]['end']==e['start']:dwell[-1]['end']=e['end']
            else:dwell.append(dict(kind=loc['kind'],resource_id=loc['id'],vehicle_id=vid,mission_id=None,start=e['start'],end=e['end'],demand=1))
        vehicle_res.extend(dwell)
        terminal_start=next((e['end'] for e in reversed(entries) if e['type']!='WAIT'),0)
        vehicle_terms.append(dict(vehicle_id=vid,location=entries[-1]['destination'],start=terminal_start,end=instance.horizon,loaded=False))
    converted=[dict(kind='handling',arm_id=r.id,original_seconds=r.service_duration,ticks=ticks(r.service_duration,instance.time_unit.seconds_per_tick)) for r in instance.arms]
    converted += [dict(kind='process',operation_id=o.id,machine_id=a.machine_id,original_seconds=a.duration,ticks=ticks(a.duration,instance.time_unit.seconds_per_tick)) for j in instance.jobs for o in j.operations for a in o.alternatives]
    converted += [dict(kind='release',job_id=j.id,original_seconds=j.release,ticks=ticks(j.release,instance.time_unit.seconds_per_tick)) for j in instance.jobs]
    movement=sum(int(s['end']-s['start']) for s in trajectories if s['type'] in {'MOVE','EMPTY_MOVE','TURN'})
    defaults=dict(instance_hash=instance.content_hash(),omitted_constraints=['full_arm_kinematics'],time_unit=instance.time_unit,horizon=instance.horizon,seeds=instance.seeds,workers=instance.solver_config.workers,solver_config=instance.solver_config,converted_data=converted,model_statistics={},diagnostics=[])
    defaults.update(result)
    defaults['metadata']=dict(defaults.get('metadata',{}),trajectory_metrics=dict(translation_distance=sum(math.dist(s['start_position'],s['end_position']) for s in trajectories if s['type'] in {'MOVE','EMPTY_MOVE'}),turn_ticks=sum(s['end']-s['start'] for s in trajectories if s['type']=='TURN'),translation_ticks=sum(s['end']-s['start'] for s in trajectories if s['type'] in {'MOVE','EMPTY_MOVE'}),wait_ticks=sum(s['end']-s['start'] for s in trajectories if s['type']=='WAIT')))
    return SpatialSolution(**defaults,actions=actions,assignments=assignments,resource_reservations=reservations,terminal_states=terminals,vehicle_sequences=vehicle_sequences,vehicle_timeline=vehicle_timeline,vehicle_reservations=vehicle_res,vehicle_terminal_states=vehicle_terms,trajectories=trajectories,movement_objective=movement)
