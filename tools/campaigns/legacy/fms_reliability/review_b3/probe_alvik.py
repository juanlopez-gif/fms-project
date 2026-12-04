from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
from math import atan2, ceil, dist, hypot, pi
from pathlib import Path
import sys
from time import monotonic

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.routing import parallel, portfolio, portfolio_pickups
from fms.simulation.spacetime_replay import reproduce_executable_bundle, verify_bundle


ROOT = Path.cwd()
BASE = ROOT.parent
OLDER = BASE.parent / 'fms_optimization/evidence/alvik_final'
OUTPUT = Path(__file__).resolve().parent / sys.argv[1]
EPS = 1e-8


def read(path):
    return json.loads(path.read_bytes())


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def canonical_digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def motion_data(plan):
    return {key: plan[key] for key in ('actions', 'assignments', 'resource_reservations', 'trajectories', 'vehicle_timeline',
                                      'vehicle_sequences', 'vehicle_terminal_states', 'vehicle_reservations')}


def angle(a, b):
    return (a - b + pi) % (2 * pi) - pi


def link(row):
    return row['action_id'] or 'timeline/' + row['id']


def for_action(plan, action):
    return sorted((s for s in plan['trajectories'] if s['action_id'] == action), key=lambda s: s['start'])


def position_at(segment, tick):
    a, b = segment['start_position'], segment['end_position']
    q = (tick - segment['start']) / (segment['end'] - segment['start'])
    return a[0] + q * (b[0] - a[0]), a[1] + q * (b[1] - a[1])


def closest(left, right, lo, hi):
    p, q = position_at(left, lo), position_at(right, lo)
    r, s = position_at(left, hi), position_at(right, hi)
    x, y = p[0] - q[0], p[1] - q[1]
    dx, dy = r[0] - s[0] - x, r[1] - s[1] - y
    energy = dx * dx + dy * dy
    ratio = min(1, max(0, -(x * dx + y * dy) / energy)) if energy else 0
    return hypot(x + ratio * dx, y + ratio * dy), lo + ratio * (hi - lo)


def physical(bundle):
    plan, instance, trace = bundle['plan'], bundle['instance'], bundle['trace']
    trajectories = bundle['trajectories']['segments']
    assert trajectories == plan['trajectories']
    park = {row['id']: row for row in instance['parking_slots']}
    events = trace['events']
    assert [row['event_index'] for row in events] == list(range(len(events)))
    assert [row['timestamp'] for row in events] == sorted(row['timestamp'] for row in events)
    by_event = {(row['type'], row['action']['id']): row for row in events}
    assert len(by_event) == len(events)
    for row in plan['actions']:
        assert by_event['START', row['id']]['action'] == by_event['END', row['id']]['action'] == row
        assert (by_event['START', row['id']]['timestamp'], by_event['END', row['id']]['timestamp']) == (row['start'], row['end'])
    for entry in plan['vehicle_timeline']:
        if entry['type'] != 'EMPTY_MOVE':
            continue
        start, end = by_event['START', link(entry)], by_event['END', link(entry)]
        assert start['timestamp'] == entry['start'] and end['timestamp'] == entry['end']
        for field in ('type', 'vehicle_id', 'start', 'end', 'origin', 'destination', 'mission_id'):
            assert start['action'][field] == end['action'][field] == entry[field]
    groups = defaultdict(list)
    for segment in trajectories:
        groups[segment['vehicle_id']].append(segment)
    unit = instance['time_unit']['seconds_per_tick']
    parking = {}
    for vehicle in instance['vehicles']:
        identifier, profile = vehicle['id'], vehicle['profile']
        pieces = groups[identifier] = sorted(groups[identifier], key=lambda s: s['start'])
        assert pieces[0]['start'] == 0 and pieces[-1]['end'] == instance['horizon']
        assert pieces[0]['start_position'] == vehicle['initial_position']
        assert abs(angle(pieces[0]['start_yaw'], vehicle['initial_yaw'])) < EPS
        for segment in pieces:
            start, end = segment['start_position'], segment['end_position']
            duration = (segment['end']-segment['start']) * unit
            displacement = dist(start, end)
            rotation = abs(angle(segment['end_yaw'], segment['start_yaw']))
            assert duration > 0 and displacement <= profile['speed'] * duration + EPS
            if segment['type'] == 'TURN':
                assert displacement < EPS and rotation > EPS
                assert rotation * profile['turn_seconds'] / (pi / 2) <= duration + EPS
            else:
                assert rotation < EPS
            if displacement > EPS:
                assert abs(angle(atan2(end[1]-start[1], end[0]-start[0]), segment['start_yaw'])) < EPS
        for previous, current in zip(pieces, pieces[1:]):
            assert previous['end'] == current['start']
            assert previous['end_position'] == current['start_position']
            assert abs(angle(previous['end_yaw'], current['start_yaw'])) < EPS
        terminal = next(row for row in plan['vehicle_terminal_states'] if row['vehicle_id'] == identifier)
        place = park[vehicle['terminal_parking_id']]
        assert terminal['location'] == {'kind': 'parking', 'id': place['id']}
        assert terminal['end'] == instance['horizon'] and pieces[-1]['end_position'] == place['position']
        assert profile['radius'] + profile['margin'] <= place['radius']
        if place['yaw'] is not None:
            assert abs(angle(pieces[-1]['end_yaw'], place['yaw'])) <= place['yaw_tolerance'] + EPS
        final_run = next(row for row in plan['vehicle_timeline'] if row['vehicle_id'] == identifier
                         and row['type'] == 'EMPTY_MOVE' and row['end'] == terminal['start'])
        assert final_run['destination'] == terminal['location'] and not final_run['loaded']
        for segment in pieces:
            if segment['start'] >= terminal['start']:
                assert segment['type'] == 'WAIT' and not segment['loaded']
                assert segment['end_position'] == place['position']
        final_snapshot = trace['snapshots'][-1]
        assert final_snapshot['timestamp'] == instance['horizon']
        assert final_snapshot['vehicles'][identifier]['location'] == terminal['location']
        assert final_snapshot['vehicles'][identifier]['cargo'] is None
        parking[identifier] = [final_run['start'], final_run['end'], terminal['end']]
    gaps = []
    for a, b in combinations(instance['vehicles'], 2):
        gap, tick = min(closest(left, right, max(left['start'], right['start']), min(left['end'], right['end']))
                        for left in groups[a['id']] for right in groups[b['id']]
                        if max(left['start'], right['start']) <= min(left['end'], right['end']))
        floor = sum(v['profile']['radius'] + v['profile']['margin'] for v in (a, b))
        assert gap > floor + instance['spatial_config']['tolerance']
        gaps.append(dict(vehicles=[a['id'], b['id']], distance=gap, sum_radii_and_margins=floor, tick=tick))
    move = sum(row['end'] - row['start'] for row in trajectories if row['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'})
    turns = sum(row['end'] - row['start'] for row in trajectories if row['type'] == 'TURN')
    makespan = max(row['end'] for row in plan['actions'] if row['type'] == 'D_sink')
    assert (makespan, move) == (plan['objective'], plan['movement_objective'])
    return dict(makespan=makespan, movement=move, turn_ticks=turns, parking=parking, minimum_clearances=gaps)


def waits(bundle):
    plan, instance = bundle['plan'], bundle['instance']
    timeline = plan['vehicle_timeline']
    arm_limit = {row['id']: row['capacity'] for row in instance['arms']}
    berth_limit = {row['id']: row['capacity'] for row in instance['docks']}
    dock_positions = {row['id']: row['position'] for row in instance['docks']}
    releases = {row['id']: ceil(row['release'] / instance['time_unit']['seconds_per_tick']) for row in instance['jobs']}
    pending_arm = defaultdict(set)
    staged_sum = 0
    rows = {}
    for action in plan['actions']:
        if action['type'] not in {'C_source', 'C'}:
            continue
        assigned = {res['kind']: res['id'] for res in action['resources']}
        vid, dock, arm = assigned['vehicle'], assigned['dock'], assigned['arm']
        ready = releases[action['job_id']]
        if action['type'] == 'C':
            [precedent] = [row for row in plan['actions'] if row['job_id'] == action['job_id']
                           and row['operation_id'] == action['operation_id'] and row['type'] == 'U']
            ready = precedent['end']
        enter = action['start']
        by_end = {row['end']: row for row in timeline if row['vehicle_id'] == vid and row['end'] > row['start']}
        while enter in by_end:
            earlier = by_end[enter]
            if earlier['type'] != 'WAIT' or earlier['loaded'] or earlier['origin'] != {'kind': 'dock', 'id': dock}:
                break
            enter = earlier['start']
        for tick in range(enter, action['start']):
            segment = next(row for row in plan['trajectories']
                           if row['vehicle_id'] == vid and row['start'] <= tick < row['end'])
            assert not segment['loaded'] and segment['type'] == 'WAIT'
            assert segment['start_position'] == segment['end_position'] == dock_positions[dock]
        staged_sum += action['start'] - enter
        ticks = []
        for tick in range(ready, enter):
            arm_uses = sum({'kind': 'arm', 'id': arm} in other['resources'] and other['start'] <= tick < other['end']
                           for other in plan['actions'])
            other_berths = sum(r['demand'] for r in plan['vehicle_reservations'] if r['kind'] == 'dock'
                               and r['vehicle_id'] != vid and r['resource_id'] == dock and r['start'] <= tick < r['end'])
            if arm_uses < arm_limit[arm] and other_berths < berth_limit[dock]:
                pending_arm[arm].add(tick)
                ticks.append(tick)
        rows[action['mission_id']] = dict(ready=ready, staged_from=enter, pickup=action['start'], arm_wait_ticks=ticks)
    return dict(arm_ready_missing_vehicle=sum(map(len, pending_arm.values())), amr_staged_dwell=staged_sum, pickups=rows)


def pickup_turn(before, after, evidence):
    mission, vid = evidence['mission_id'], evidence['vehicle_id']
    def select(p):
        events = [row for row in p['vehicle_timeline'] if row['vehicle_id'] == vid and row['mission_id'] == mission]
        inbound = next(row for row in events if row['type'] == 'EMPTY_MOVE')
        pickup = next(row for row in events if row['type'] in {'C_source', 'C'})
        loaded = next(row for row in events if row['type'] == 'MOVE')
        return inbound, pickup, loaded
    first, load_before, move_before = select(before)
    second, load_after, move_after = select(after)
    prior = for_action(before, link(move_before))[0]
    turn = for_action(after, link(second))[-1]
    service = for_action(after, link(load_after))[0]
    driving = for_action(after, link(move_after))[0]
    expected_shift = evidence['turn_ticks']
    assert first['start'] - second['start'] == expected_shift == prior['end'] - prior['start']
    assert first['end'] == second['end'] == turn['end'] == load_after['start'] == evidence['arrival_tick']
    assert (load_before['start'], load_before['end']) == (load_after['start'], load_after['end'])
    assert prior['type'] == turn['type'] == 'TURN' and prior['loaded'] and not turn['loaded']
    assert prior['start_position'] == prior['end_position'] == turn['start_position'] == turn['end_position']
    assert turn['end'] - turn['start'] == expected_shift
    assert abs(angle(prior['start_yaw'], turn['start_yaw'])) < EPS
    assert abs(angle(prior['end_yaw'], turn['end_yaw'])) < EPS
    assert service['type'] == 'SERVICE' and not service['loaded']
    assert driving['type'] == 'MOVE' and driving['loaded']
    assert abs(angle(turn['end_yaw'], service['start_yaw'])) < EPS
    assert abs(angle(turn['end_yaw'], driving['start_yaw'])) < EPS
    assert move_before['end'] - move_after['end'] == expected_shift
    return dict(vehicle=vid, mission=mission, empty_turn=[turn['start'], turn['end']],
                load=[load_after['start'], load_after['end']], end_of_loaded_move=[move_before['end'], move_after['end']])


def check_mutations(bundle):
    instance = Instance.model_validate(bundle['instance'])
    for key in ('trajectories', 'trace'):
        edited = json.loads(json.dumps(bundle))
        if key == 'trajectories':
            edited[key]['segments'][-1]['end_position'][0] += 0.25
            report = verify_bundle(instance, edited['plan'], edited['trajectories'])['report']
            assert not report['executable']
            assert 'TRAJECTORY_LINK' in {row['code'] for row in report['diagnostics']}
        else:
            edited[key]['snapshots'][-1]['timestamp'] -= 1
            try:
                reproduce_executable_bundle(edited)
            except ValueError as exc:
                assert 'trace_hash' in str(exc)
            else:
                raise AssertionError('trace copy could change without being detected')
    edited = deepcopy(bundle['plan'])
    end = edited['trajectories'][-1]
    end['end_position'][0] += 0.25
    report = verify_bundle(instance, edited)['report']
    assert not report['executable'] and 'TERMINAL_PARKING' in {row['code'] for row in report['diagnostics']}


def check_case(mode, frozen):
    directory = BASE / 'alvik' / f'product_v1_{mode}'
    previous = read(OLDER / f'final_alvik_{mode}_portfolio/bundle.json')
    product = read(directory / 'bundle.json')
    result = read(directory / 'result.json')
    assert sha256((directory / 'bundle.json').read_bytes()).hexdigest() == result['bundle_sha256']
    assert product['plan'] == read(directory / 'plan.json') and product['instance'] == read(directory / 'instance.json')
    checkpoint = read(directory / 'incumbent.json')
    assert checkpoint == read(directory / 'incumbents/002.json')
    assert motion_data(checkpoint) == motion_data(product['plan'])
    assert product['instance'] == previous['instance']
    for saved in (previous, product):
        replay = reproduce_executable_bundle(saved)
        assert replay['trace'] == saved['trace']
        assert canonical_digest(saved['plan']) == saved['report']['plan_hash']
        assert canonical_digest(saved['trace']) == saved['report']['trace_hash']
        assert canonical_digest(saved['trace']) == saved['trajectories']['trace_hash']
        assert saved['plan']['instance_hash'] == saved['report']['instance_hash'] == result['instance_hash']
    instance = Instance.model_validate(product['instance'])
    base = SpatialSolution.model_validate(previous['plan'])
    base_copy = base.model_dump(mode='json')
    sample, evidence = next(portfolio_pickups.advance_pickup_heading(instance, base, monotonic() + 3))
    search = parallel._Search(instance, frozen, 3, None)
    candidate = search.to_plan(sample)
    assert verify_bundle(instance, candidate, code_snapshot=frozen)['report']['executable']
    assert base.model_dump(mode='json') == base_copy
    assert (candidate.objective, candidate.movement_objective) == (base.objective, base.movement_objective)
    geometry = pickup_turn(base_copy, candidate.model_dump(mode='json'), evidence)

    limited = deepcopy(product['instance'])
    vid = evidence['vehicle_id']
    next(row for row in limited['vehicles'] if row['id'] == vid)['availability'] = evidence['approach_start_before'] * instance.time_unit.seconds_per_tick
    limited = Instance.model_validate(limited)
    limited_base = SpatialSolution.model_validate({**base_copy, 'instance_hash': limited.content_hash()})
    assert verify_bundle(limited, limited_base)['report']['executable']
    assert evidence['mission_id'] not in {row['mission_id'] for _, row in
        portfolio_pickups.advance_pickup_heading(limited, limited_base, monotonic() + 3)}
    fixed = deepcopy(product['instance'])
    dock = next(row for row in fixed['docks'] if row['id'] == evidence['dock_id'])
    dock.update(yaw=0.0, yaw_tolerance=pi)
    fixed = Instance.model_validate(fixed)
    fixed_base = SpatialSolution.model_validate({**base_copy, 'instance_hash': fixed.content_hash()})
    assert verify_bundle(fixed, fixed_base)['report']['executable']
    assert evidence['dock_id'] not in {row['dock_id'] for _, row in
        portfolio_pickups.advance_pickup_heading(fixed, fixed_base, monotonic() + 3)}
    assert not list(portfolio_pickups.advance_pickup_heading(instance, base, monotonic() - 1))

    outcome = portfolio.solve(instance, frozen, root=ROOT, max_seconds=15, max_iterations=3, warm_start=base)
    assert not outcome.lexicographic_optimal and outcome.code_snapshot == frozen
    replay = dict(instance=instance.model_dump(mode='json'), **verify_bundle(instance, outcome, code_snapshot=frozen))
    assert replay['report']['executable'] and all(replay[field]['code_snapshot'] == frozen for field in ('trace', 'report', 'trajectories'))
    assert motion_data(replay['plan']) == motion_data(product['plan'])
    assert any(row['stage'] == 'pickup_heading_timing' and row['retained'] for row in outcome.metadata['search_attempts'])
    assert pickup_turn(previous['plan'], replay['plan'], evidence) == geometry
    check_mutations(replay)
    old_physical, new_physical = physical(previous), physical(replay)
    old_wait, new_wait = waits(previous), waits(replay)
    expected = {'one': (197, 196, 194, 205, 204), 'two': (99, 98, 199, 114, 112)}[mode]
    assert (old_physical['makespan'], new_physical['makespan'], new_physical['movement'],
            old_wait['arm_ready_missing_vehicle'], new_wait['arm_ready_missing_vehicle']) == expected
    assert old_physical['movement'] == new_physical['movement']
    assert old_physical['turn_ticks'] == new_physical['turn_ticks']
    assert old_wait['amr_staged_dwell'] == new_wait['amr_staged_dwell'] == 0
    if mode == 'two':
        j1 = new_wait['pickups']['J1/mission/0']
        assert (j1['ready'], j1['pickup'], j1['arm_wait_ticks']) == (12, 15, [13, 14])
    dump(OUTPUT / f'{mode}_frozen_bundle.json', replay)
    return dict(earlier_run_snapshot=product['report']['code_snapshot'], previous=old_physical, final=new_physical,
                previous_wait=old_wait, final_wait=new_wait, transferred_turn=geometry,
                final_plan_hash=replay['report']['plan_hash'], final_trace_hash=replay['report']['trace_hash'],
                replay_and_copy_checks='passed', start_availability_fixed_dock_and_expiry='passed')


if __name__ == '__main__':
    OUTPUT.mkdir()
    frozen = (BASE / 'release_snapshot.txt').read_text().strip()
    assert snapshot(ROOT) == frozen
    outcomes = {mode: check_case(mode, frozen) for mode in ('one', 'two')}
    example = read(BASE.parent / 'alvik_bottleneck/demostracion/two/spatial_bundle.json')
    assert reproduce_executable_bundle(example)['report']['executable']
    control = waits(example)
    assert control['amr_staged_dwell'] == 20
    dump(OUTPUT / 'outcomes.json', dict(snapshot=frozen, cases=outcomes, positive_staged_dwell_control=control))
    print(json.dumps({'snapshot': frozen, 'staged_dwell_control': control['amr_staged_dwell'],
                      'cases': {mode: dict(before=row['previous']['makespan'], after=row['final']['makespan'],
                                          movement=row['final']['movement'], arm_before=row['previous_wait']['arm_ready_missing_vehicle'],
                                          arm_after=row['final_wait']['arm_ready_missing_vehicle'],
                                          minimum_clearances=row['final']['minimum_clearances']) for mode,row in outcomes.items()}}, indent=2))
