"""Independently recount the selected public Expanded warm-seed-31 plan."""
from bisect import bisect_right
from collections import Counter, defaultdict
from fractions import Fraction as F
from math import sqrt

from check_candidate import OUT, PHASE, SNAPSHOT, TREE, closest, independent_path, read, save, segment, sha
from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.simulation.spacetime_replay import reproduce_executable_bundle

SOURCE = PHASE/'evidence/public_final_v1/public_final_v1_expanded_warm_31_portfolio'


def path_order(plan):
    per_vehicle = defaultdict(list)
    for row in plan['trajectories']:
        per_vehicle[row['vehicle_id']].append(row)
    for rows in per_vehicle.values():
        rows.sort(key=lambda row: row['start'])
    return per_vehicle


def waits_and_parking(instance, plan, trace):
    windows = [trace['initial_state'], *trace['snapshots']]
    ticks = [state['timestamp'] for state in windows]
    assert ticks == sorted(ticks)
    parking = {park.id:park for park in instance.parking_slots}
    terminals = {row['vehicle_id']:row for row in plan['vehicle_terminal_states']}
    paths = path_order(plan)
    result = {}
    totals = Counter()
    for vehicle in instance.vehicles:
        rows = paths[vehicle.id]
        terminal = terminals[vehicle.id]
        lot = vehicle.terminal_parking_id
        assert terminal['location'] == {'kind':'parking','id':lot} and not terminal['loaded']
        terminal_start = terminal['start']
        assert terminal['end'] == instance.horizon
        final_segment = rows[-1]
        assert (final_segment['start'], final_segment['end'], final_segment['type']) == (terminal_start,instance.horizon,'WAIT')
        assert tuple(final_segment['end_position']) == tuple(parking[lot].position)
        assert rows[-2]['type'] == 'EMPTY_MOVE' and rows[-2]['end'] == terminal_start
        assert rows[-2]['action_id'].startswith('timeline/')
        park_move = next(entry for entry in plan['vehicle_timeline'] if 'timeline/'+entry['id']==rows[-2]['action_id'])
        assert park_move['type']=='EMPTY_MOVE' and park_move['vehicle_id']==vehicle.id
        assert park_move['destination']==terminal['location'] and park_move['end']==terminal_start
        assert windows[-1]['vehicles'][vehicle.id]['location'] == terminal['location']
        assert windows[-1]['vehicles'][vehicle.id]['cargo'] is None
        waiting = [row for row in rows if row['type']=='WAIT']
        for row in waiting:
            assert row['start_position']==row['end_position'] and row['start_yaw']==row['end_yaw']
            assert row['loaded']==(row['job_id'] is not None)
            first = bisect_right(ticks,row['start'])-1
            indices = [first, *(k for k in range(first+1,len(ticks)) if ticks[k]<row['end'])]
            for index in indices:
                assert windows[index]['vehicles'][vehicle.id]['cargo']==row['job_id'], (vehicle.id,row,index)
        preterminal = sum(row['end']-row['start'] for row in waiting[:-1])
        totals.update(intervals=len(waiting), preterminal_intervals=len(waiting)-1, preterminal_ticks=preterminal,
                      terminal_ticks=final_segment['end']-final_segment['start'])
        result[vehicle.id] = dict(id=lot,position=tuple(parking[lot].position),arrival=terminal_start,
                                  return_started=park_move['start'],preterminal_wait_ticks=preterminal)
    return dict(totals=dict(totals), parking=result, operational_end=max(row['arrival'] for row in result.values()))


def fixed_clearance(instance, plan):
    """Exact minimum against every circular fixed body and every wall."""
    assert not instance.obstacles
    fraction = lambda value: F(str(value))
    fixed = [body for group in (instance.machines,instance.arms,instance.buffers) for body in group]
    by_vehicle = {vehicle.id:vehicle for vehicle in instance.vehicles}
    tolerance = max(F('0.00000001'), fraction(instance.spatial_config.tolerance))
    box = [fraction(instance.layout.width),fraction(instance.layout.height)]
    body_margin = float('inf')
    border_margin = float('inf')
    witness = None
    for row in plan['trajectories']:
        vehicle = by_vehicle[row['vehicle_id']]
        radius = fraction(vehicle.profile.radius)+fraction(vehicle.profile.margin)
        for key in ('start_position','end_position'):
            for axis, value in enumerate(row[key]):
                point = fraction(value)
                distance = min(point, box[axis]-point)
                assert distance>radius+tolerance
                border_margin = min(border_margin, float(distance-radius))
        for body in fixed:
            hold = segment('fixed','WAIT',row['start'],row['end'],body.position,body.position)
            distance_squared, tick = closest(row,hold)
            combined = radius+fraction(body.radius)
            assert distance_squared>(combined+tolerance)**2, (row,body.id,tick)
            excess = sqrt(distance_squared)-float(combined)
            if excess < body_margin:
                body_margin = excess
                witness = dict(body=body.id, vehicle=row['vehicle_id'], tick=str(tick), distance_squared=str(distance_squared))
    return dict(min_margin_to_body_m=body_margin,min_margin_to_border_m=border_margin,body_witness=witness,
                body_checks=len(fixed)*len(plan['trajectories']))


def main():
    assert snapshot(TREE)==SNAPSHOT
    instance = load_instance(SOURCE/'instance.json')
    plan, bundle, result = (read(SOURCE/name) for name in ('plan.json','bundle.json','result.json'))
    assert plan == bundle['plan'] and bundle['instance']==instance.model_dump(mode='json')
    assert sha(SOURCE/'bundle.json')==result['bundle_sha256'] and plan['code_snapshot']==SNAPSHOT
    assert bundle['trajectories']['segments']==plan['trajectories']
    assert plan['seeds']['solver']==31 and plan['workers']==1 and result['start']=='warm'
    trace = bundle['trace']
    replay = reproduce_executable_bundle(bundle)
    assert replay['trace']==trace and replay['report']['executable']
    completed = [row for row in trace['events'] if row['type']=='END' and row['action']['type']=='D_sink']
    assert Counter(row['action']['job_id'] for row in completed) == Counter(job.id for job in instance.jobs)
    last = max(completed,key=lambda row:row['timestamp'])
    paths = independent_path(instance,plan)
    assert paths['objective']==last['timestamp']==270 and paths['movement']=={'loaded':462,'empty':320}
    assert result['last_validated_by_cutoff']['elapsed_seconds'] <= result['operator_wall_seconds'] == 120
    holds = waits_and_parking(instance,plan,trace)
    assert holds['operational_end'] == 278
    clearances = paths['clearances']
    closest_pair = min(clearances, key=lambda pair: F(pair['minimum_squared']))
    save(OUT/'supplement_expand_plan_checks.json',dict(commit='b5b89442a6e5d293bab030c6e7bb13e1f0b4928c',
         source_snapshot=SNAPSHOT, instance_sha256=sha(SOURCE/'instance.json'), plan_sha256=sha(SOURCE/'plan.json'),
         bundle_sha256=sha(SOURCE/'bundle.json'), geometry=paths, fixed_clearance=fixed_clearance(instance,plan),
         closest_pair=closest_pair | {'minimum_distance_m':sqrt(F(closest_pair['minimum_squared']))},
         waits_and_parking=holds, deliveries=len(completed), last_delivered=last['action']['job_id'],
         segments=len(plan['trajectories']), replay_status=replay['report']['status'], horizon=instance.horizon,
         cutoff_replay_seconds=result['last_validated_by_cutoff']['elapsed_seconds']))
    print('Expanded independently replayed and scored 270/782. Last parking 278.', flush=True)


if __name__ == '__main__':
    main()
