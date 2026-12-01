"""Bounded independent integer-start oracle for single-job, single-vehicle tiny cases.

Enumerates machine and arm choices and every non-dominated integer start; pruning
uses only a completed incumbent and nonnegative remaining durations. Multi-job
cases are explicitly outside this oracle, never silently labelled exhaustive.
"""
from itertools import product
from math import dist
from fms.validation.handling import _ticks


def enumerate_tiny(instance,max_nodes=200000):
    if len(instance.jobs)!=1 or len(instance.vehicles)!=1:raise ValueError('tiny oracle requires one job and one vehicle')
    if instance.fleet_transport is None:raise ValueError('fleet transport required')
    job=instance.jobs[0];vehicle=instance.vehicles[0];H=instance.horizon;unit=instance.time_unit.seconds_per_tick
    if job.load_class not in vehicle.compatible_load_classes:return dict(objective=None,movement=None,exhaustive=True,nodes=0)
    machines={m.id:m for m in instance.machines};buffers={b.id:b for b in instance.buffers};docks={d.id:d for d in instance.docks}
    travel={(t.mode,t.origin.kind,t.origin.id,t.destination.kind,t.destination.id):_ticks(t.duration,unit) for t in instance.fleet_transport.travel_times if t.vehicle_id==vehicle.id}
    init=vehicle.initial_location_ref.model_dump() if vehicle.initial_location_ref else dict(kind='initial',id=vehicle.id)
    source=instance.layout.source_dock_id;sink=instance.layout.sink_dock_id
    best=None;best_move=None;nodes=0;exhaustive=True
    def arms(points,permission):return [_ticks(a.service_duration,unit) for a in instance.arms if permission(a) and all(dist(a.position,p)<=a.reach+1e-9 for p in points)]
    for selected in product(*(o.alternatives for o in job.operations)):
        durations=[];machine_ranges=[];movement=travel['empty',init['kind'],init['id'],'dock',source];initial_arrival=_ticks(vehicle.availability,unit)+movement
        durations.append(arms([instance.layout.source,docks[source].position],lambda a:a.serves_source));previous=source
        for alt in selected:
            machine=machines[alt.machine_id];bi=buffers[machine.in_buffer];bo=buffers[machine.out_buffer];dock=docks[machine.dock]
            leg=travel['loaded','dock',previous,'dock',machine.dock];durations.append([leg]);movement+=leg
            permission=lambda a:machine.id in a.compatible_machines
            durations.append(arms([dock.position,bi.position],permission));start_index=len(durations)
            durations.append(arms([bi.position,machine.position],permission));durations.append([_ticks(alt.duration,unit)]);durations.append(arms([machine.position,bo.position],permission));end_index=len(durations)-1
            machine_ranges.append((start_index,end_index,machine))
            durations.append(arms([bo.position,dock.position],permission));previous=machine.dock
            # Consecutive missions join at this same machine dock, zero empty travel.
            if travel['empty','dock',previous,'dock',previous]!=0:raise ValueError('self empty travel must be zero')
        leg=travel['loaded','dock',previous,'dock',sink];durations.append([leg]);movement+=leg
        durations.append(arms([docks[sink].position,instance.layout.sink],lambda a:a.serves_sink))
        final=travel['empty','dock',sink,'parking',vehicle.terminal_parking_id] if vehicle.terminal_parking_id else 0;movement+=final
        for ds in product(*durations):
            suffix=[sum(ds[i:]) for i in range(len(ds)+1)]
            schedule=[]
            def visit(i,cursor):
                nonlocal nodes,best,best_move,exhaustive
                if nodes>=max_nodes:exhaustive=False;return
                nodes+=1
                if i==len(ds):
                    if cursor+final<=H and (best is None or (cursor,movement)<(best,best_move)):best,best_move=cursor,movement
                    return
                limit=min(H-final,best if best is not None else H)-suffix[i]
                for start in range(cursor,limit+1):
                    end=start+ds[i];schedule.append((start,end));valid=True
                    for first,last,machine in machine_ranges:
                        if i==last and any(schedule[first][0]<w.end and w.start<end for w in machine.calendar):valid=False
                    if valid:visit(i+1,end)
                    schedule.pop()
                    if not exhaustive:return
            visit(0,max(initial_arrival,_ticks(job.release,unit)))
            if not exhaustive:break
        if not exhaustive:break
    return dict(objective=best,movement=best_move,exhaustive=exhaustive,nodes=nodes)
