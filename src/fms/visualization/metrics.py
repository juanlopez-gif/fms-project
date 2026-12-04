"""Integrals from events, with physical motion derived from linked segments."""
from collections import defaultdict
import hashlib
import json


def bundle_metrics(bundle):
    """Failed spatial plans have unavailable motion, never a zero-cost score."""
    if not bundle['report'].get('executable'):
        return dict(schema_version='1',status=bundle['report']['status'],geometry_validated=False,
            movement_source='unavailable_invalid_spatial_plan',loaded_movement=None,empty_movement=None,
            diagnostics=bundle['report'].get('diagnostics',[]))
    return {**metrics(bundle['trace'],bundle['trajectories']),'geometry_validated':bundle['report']['geometry_validated']}

def metrics(trace,trajectories=None):
    tr=trace.model_dump() if hasattr(trace,'model_dump') else trace
    actions=[e['action'] for e in tr['events'] if e['type']=='END']
    final=[a for a in actions if a['type']=='D_sink'];makespan=max((a['end'] for a in final),default=0)
    end=max((s['timestamp'] for s in tr['snapshots']),default=0);den=max(1,end)
    used=defaultdict(int);waiting=defaultdict(int);occupied=defaultdict(int);blocked=defaultdict(int)
    process=defaultdict(int)
    for mid in tr['initial_state']['machines']:occupied[mid]=0;blocked[mid]=0;process[mid]=0
    for kind in ['source','buffer','machine','vehicle']:waiting[kind]=0
    for vid in tr['initial_state']['vehicles']:used['vehicle:'+vid]=0
    for a in actions:
        for r in a.get('resources',[]):used[r['kind']+':'+r['id']]+=a['end']-a['start']
        if a['type']=='PROCESS':process[a['machine_id']]+=a['end']-a['start']
    snapshots=[tr['initial_state']]+tr['snapshots']
    for s,n in zip(snapshots,snapshots[1:]):
        dt=n['timestamp']-s['timestamp']
        for jid,p in s['pieces'].items():
            active=any(a.get('job_id')==jid for a in s['active'].values())
            if not active and p['stage']!='DONE':waiting[p['location']['kind']]+=dt
            if p['stage']=='U' and not active:blocked[p['machine']]+=dt
        for mid,owner in s['machines'].items():
            if owner is not None:occupied[mid]+=dt
    vehicle_occupied=defaultdict(int)
    for s,n in zip(snapshots,snapshots[1:]):
        for vid,v in s['vehicles'].items():
            if v['mission'] is not None:vehicle_occupied[vid]+=n['timestamp']-s['timestamp']
    loaded=sum(a['end']-a['start'] for a in actions if a['type']=='MOVE')
    empty=sum(a['end']-a['start'] for a in actions if a['type']=='EMPTY_MOVE')
    extra=dict(movement_source='temporal_action_intervals')
    if tr.get('model_profile')=='FLEET_SPATIAL' and trajectories is None:
        raise ValueError('FLEET_SPATIAL movement metrics require linked physical trajectories')
    if trajectories is not None:
        data=trajectories.model_dump() if hasattr(trajectories,'model_dump') else trajectories
        if not isinstance(data,dict):raise ValueError('trajectory export must include identities and segments')
        identity=hashlib.sha256(json.dumps(tr,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if data.get('instance_hash')!=tr['instance_hash'] or data.get('plan_hash')!=tr['plan_hash'] or data.get('trace_hash')!=identity or data.get('code_snapshot')!=tr['code_snapshot']:
            raise ValueError('movement metrics trajectory/trace identities differ')
        if data.get('horizon')!=end:raise ValueError('movement metrics require the full trace horizon')
        segments=data['segments'];vehicles=set(tr['initial_state']['vehicles'])
        if any(s['vehicle_id'] not in vehicles or s['end']<=s['start'] for s in segments):raise ValueError('invalid motion metric segments')
        for vid in vehicles:
            rows=sorted((s for s in segments if s['vehicle_id']==vid),key=lambda s:s['start'])
            if not rows or rows[0]['start']!=0 or rows[-1]['end']!=end or any(a['end']!=b['start'] for a,b in zip(rows,rows[1:])):
                raise ValueError('movement metric trajectory coverage differs')
            used['vehicle:'+vid]=sum(s['end']-s['start'] for s in rows if s['type']!='WAIT')
        loaded=sum(s['end']-s['start'] for s in segments if s['type'] in {'MOVE','TURN'} and s['loaded'])
        empty=sum(s['end']-s['start'] for s in segments if s['type'] in {'EMPTY_MOVE','TURN'} and not s['loaded'])
        moving_ids={a['id'] for a in actions if a['type'] in {'MOVE','EMPTY_MOVE'}}
        waiting['vehicle']+=sum(s['end']-s['start'] for s in segments if s['type']=='WAIT' and s['loaded'] and s.get('action_id') in moving_ids)
        extra=dict(movement_source='physical_trajectory_segments',turn_movement=sum(s['end']-s['start'] for s in segments if s['type']=='TURN'),
            loaded_translation=sum(s['end']-s['start'] for s in segments if s['type']=='MOVE'),
            empty_translation=sum(s['end']-s['start'] for s in segments if s['type']=='EMPTY_MOVE'),
            vehicle_wait_ticks=sum(s['end']-s['start'] for s in segments if s['type']=='WAIT'))
    unit = tr['time_unit']['seconds_per_tick']
    production = makespan if len(final) == len(tr['initial_state']['pieces']) else None
    def window(ticks):
        return dict(ticks=ticks, seconds=ticks*unit if ticks is not None else None,
                    pieces_per_tick=len(final)/ticks if ticks else None,
                    pieces_per_second=len(final)/(ticks*unit) if ticks else None)
    return dict(schema_version='1',status=tr['status'],denominator_ticks=end,
                productivity=dict(production=window(production), observation=window(end), seconds_per_tick=unit),
                makespan=makespan if len(final)==len(tr['initial_state']['pieces']) else None,completed=len(final),throughput_per_tick=len(final)/den,loaded_movement=loaded,empty_movement=empty,waiting_by_location=dict(sorted(waiting.items())),machine_occupation=dict(sorted(occupied.items())),machine_processing=dict(sorted(process.items())),machine_blocking=dict(sorted(blocked.items())),vehicle_mission_occupation=dict(sorted(vehicle_occupied.items())),active_resource_ticks=dict(sorted(used.items())),active_resource_utilization={k:v/den for k,v in sorted(used.items())},geometry_validated=False,**extra)
