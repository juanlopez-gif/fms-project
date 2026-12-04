from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from math import dist, remainder, tau
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance
from fms.domain.units import ticks
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, portfolio, portfolio_pickups, portfolio_routes
from fms.routing.parallel_collision_cache import CollisionCache
from fms.simulation.spacetime_replay import reproduce_executable_bundle, verify_bundle


OUT = Path(__file__).resolve().parent
BASE = OUT.parent
OLDER = BASE.parent / 'fms_optimization/evidence/alvik_final'
DATA = BASE / 'alvik'
ROOT = Path.cwd()
MOVE = {'MOVE', 'EMPTY_MOVE', 'TURN'}
PICKUPS = {'C_source', 'C'}


def read(path):
    return json.loads(path.read_text())


def match_yaw(left, right):
    return abs(remainder(left - right, tau)) < 1e-8


def trajectory_by_vehicle(plan, vehicle_id):
    return sorted((s for s in plan['trajectories'] if s['vehicle_id'] == vehicle_id), key=lambda s: s['start'])


def minimum_pair_separation(plan, left, right):
    def point(row, tick):
        weight = (tick-row['start']) / (row['end']-row['start'])
        return [a + weight*(b-a) for a, b in zip(row['start_position'], row['end_position'])]

    smallest = (float('inf'), None)
    for first in trajectory_by_vehicle(plan, left):
        for second in trajectory_by_vehicle(plan, right):
            lo = max(first['start'], second['start'])
            hi = min(first['end'], second['end'])
            if lo > hi:
                continue
            rel_lo = [a-b for a, b in zip(point(first, lo), point(second, lo))]
            rel_hi = [a-b for a, b in zip(point(first, hi), point(second, hi))]
            direction = [b-a for a, b in zip(rel_lo, rel_hi)]
            norm = sum(delta*delta for delta in direction)
            if norm:
                interior = max(0, min(1, -sum(a*b for a, b in zip(rel_lo, direction))/norm))
            else:
                interior = 0
            delta = [a + interior*b for a, b in zip(rel_lo, direction)]
            gap = dist(delta, [0, 0])
            if gap < smallest[0]:
                smallest = gap, lo + interior*(hi-lo)
    return smallest


def check_poses(instance, plan):
    per_vehicle = defaultdict(list)
    for row in plan['vehicle_timeline']:
        per_vehicle[row['vehicle_id']].append(row)
    for vehicle in instance.vehicles:
        path = trajectory_by_vehicle(plan, vehicle.id)
        assert path[0]['start'] == 0 and path[-1]['end'] == instance.horizon
        assert dist(path[0]['start_position'], vehicle.initial_position) < 1e-8
        assert match_yaw(path[0]['start_yaw'], vehicle.initial_yaw)
        for first, second in zip(path, path[1:]):
            assert first['end'] == second['start']
            assert dist(first['end_position'], second['start_position']) < 1e-8
            assert match_yaw(first['end_yaw'], second['start_yaw'])
        parking = next(row for row in instance.parking_slots if row.id == vehicle.terminal_parking_id)
        assert dist(path[-1]['end_position'], parking.position) < 1e-8 and not path[-1]['loaded']
        terminal = next(row for row in plan['vehicle_terminal_states'] if row['vehicle_id'] == vehicle.id)
        ret = [row for row in per_vehicle[vehicle.id] if row['type'] != 'WAIT'][-1]
        assert ret['type'] == 'EMPTY_MOVE' and ret['mission_id'] is None and not ret['loaded']
        assert ret['destination'] == terminal['location'] == {'kind': 'parking', 'id': parking.id}
        assert ret['end'] == terminal['start'] and terminal['end'] == instance.horizon
        if ret['end'] < instance.horizon:
            assert path[-1]['type'] == 'WAIT' and path[-1]['start'] == ret['end']
    assert max(row['end'] for row in plan['actions'] if row['type'] == 'D_sink') == plan['objective']
    assert sum(row['end']-row['start'] for row in plan['trajectories'] if row['type'] in MOVE) == plan['movement_objective']


def independent_waits(instance, plan):
    """Count arm and AMR availability via per-tick sets over linked plan records."""
    arm_count = defaultdict(int)
    dock_count = defaultdict(int)
    ready = {}
    for row in plan['actions']:
        if row['type'] == 'U':
            ready[row['job_id'], row['operation_id']] = row['end']
        for resource in row['resources']:
            if resource['kind'] == 'arm':
                for tick in range(row['start'], row['end']):
                    arm_count[resource['id'], tick] += 1
    for row in plan['vehicle_reservations']:
        if row['kind'] == 'dock':
            for tick in range(row['start'], row['end']):
                dock_count[row['resource_id'], row['vehicle_id'], tick] += row['demand']
    arms = {row.id: row.capacity for row in instance.arms}
    docks = {row.id: row.capacity for row in instance.docks}
    vehicles = {row.id for row in instance.vehicles}
    releases = {job.id: ticks(job.release, instance.time_unit.seconds_per_tick) for job in instance.jobs}
    wait_pose = defaultdict(dict)
    for row in plan['vehicle_timeline']:
        if row['type'] == 'WAIT' and not row['loaded'] and row['origin']['kind'] == 'dock':
            for tick in range(row['start'], row['end']):
                wait_pose[row['vehicle_id']][tick] = row['origin']['id']
    free_arm_ticks = set()
    staged_ticks = 0
    observed = {}
    for row in plan['actions']:
        if row['type'] not in PICKUPS:
            continue
        resources = {r['kind']: r['id'] for r in row['resources']}
        arm, vehicle, dock = (resources[key] for key in ('arm', 'vehicle', 'dock'))
        ready_tick = releases[row['job_id']] if row['type'] == 'C_source' else ready[row['job_id'], row['operation_id']]
        dwell_start = row['start']
        while dwell_start > 0 and wait_pose[vehicle].get(dwell_start - 1) == dock:
            dwell_start -= 1
        for tick in range(ready_tick, dwell_start):
            others = sum(dock_count[dock, other, tick] for other in vehicles - {vehicle})
            if arm_count[arm, tick] < arms[arm] and others < docks[dock]:
                free_arm_ticks.add((arm, tick))
        staged_ticks += row['start'] - dwell_start
        observed[row['id']] = (ready_tick, dwell_start, row['start'])
    return len(free_arm_ticks), staged_ticks, observed


def compare_case(fleet, metrics, released):
    before_file = OLDER / f'final_alvik_{fleet}_portfolio/bundle.json'
    after_dir = DATA / f'product_v1_{fleet}'
    after_file = after_dir / 'bundle.json'
    before = read(before_file)
    after = read(after_file)
    result = read(after_dir / 'result.json')
    assert after['plan'] == read(after_dir / 'plan.json')
    assert after['instance'] == before['instance']
    assert after['plan']['assignments'] == before['plan']['assignments']
    assert after['plan']['vehicle_sequences'] == before['plan']['vehicle_sequences']
    assert after['report']['code_snapshot'] == result['source_snapshot'] == released
    assert result['last_validated_by_cutoff'] and result['executable']
    assert result['bundle_sha256'] == sha256(after_file.read_bytes()).hexdigest()
    instance = Instance.model_validate(after['instance'])
    output = {}
    for label, raw, file, metric_key in [('baseline', before, before_file, f'base_{fleet}'),
                                         ('product', after, after_file, f'product_{fleet}')]:
        replayed = reproduce_executable_bundle(raw)
        assert raw['trace'] == replayed['trace']
        assert replayed['report']['executable']
        check_poses(instance, raw['plan'])
        arm, amr, pickups = independent_waits(instance, raw['plan'])
        metric = metrics[metric_key]
        assert metric['sha256'] == sha256(file.read_bytes()).hexdigest()
        assert metric['plan_hash'] == replayed['report']['plan_hash']
        assert metric['trace_hash'] == replayed['report']['trace_hash']
        assert arm == metric['arm_ready_but_assigned_amr_unavailable_ticks']
        assert amr == metric['amr_staged_dwell_ticks']
        for row in metric['pickups']:
            assert pickups[row['action_id']] == (row['production_ready'], row['empty_dwell_begin'], row['pickup'])
        output[label] = dict(objective=raw['plan']['objective'], movement=raw['plan']['movement_objective'],
                             arm_ready_wait=arm, staged_amr_wait=amr,
                             plan_hash=metric['plan_hash'], trace_hash=metric['trace_hash'])

    first_mission = 'J0/mission/0'
    before_plans = before['plan'], after['plan']
    picks = [next(a for a in plan['actions'] if a['mission_id'] == first_mission and a['type'] == 'C_source')
             for plan in before_plans]
    old, new = picks
    assert (old['id'], old['start'], old['end'], old['vehicle_id']) == (new['id'], new['start'], new['end'], new['vehicle_id'])
    vehicle = new['vehicle_id']
    left, right = [trajectory_by_vehicle(plan, vehicle) for plan in before_plans]
    loaded_turn = next(s for s in left if s['type'] == 'TURN' and s['loaded'] and s['start'] == old['end'])
    empty_turn = next(s for s in right if s['type'] == 'TURN' and not s['loaded'] and s['end'] == new['start'])
    assert loaded_turn['start_position'] == empty_turn['start_position'] == empty_turn['end_position']
    assert loaded_turn['end_position'] == empty_turn['end_position']
    assert match_yaw(loaded_turn['start_yaw'], empty_turn['start_yaw']) and match_yaw(loaded_turn['end_yaw'], empty_turn['end_yaw'])
    assert loaded_turn['end']-loaded_turn['start'] == empty_turn['end']-empty_turn['start']
    assert output['product']['objective'] == output['baseline']['objective']-1
    assert output['product']['movement'] == output['baseline']['movement']
    assert (result['objective'], result['movement']) == (output['product']['objective'], output['product']['movement'])
    output['physical_turn'] = dict(before=[loaded_turn['start'], loaded_turn['end']], after=[empty_turn['start'], empty_turn['end']],
                                   initial_yaw=empty_turn['start_yaw'], departure_yaw=empty_turn['end_yaw'],
                                   service=[new['start'], new['end']])
    return output, instance, before, after


def shift(row, delta):
    return {**row, 'start': row['start'] + delta, 'end': row['end'] + delta}


def rebuild(instance, raw):
    search = parallel._Search(instance, snapshot(ROOT), 12, None, method=portfolio.PORTFOLIO_SEARCH_METHOD)
    search.root = ROOT
    data = portfolio_routes._with_waits(instance, raw)
    assert data is not None
    return search, search.to_plan(data)


def proposals(instance, plan):
    return list(portfolio_pickups.advance_pickup_heading(instance, plan, monotonic()+8))


def take_j0(candidates):
    return next(item for item in candidates if item[1]['mission_id'] == 'J0/mission/0')


def pick_yaw_control(instance, bundle):
    instance_data = instance.model_dump(mode='json')
    raw = deepcopy(bundle['plan'])
    instance_data['jobs'] = [job for job in instance_data['jobs'] if job['id'] == 'J0']
    instance_data['vehicles'] = [vehicle for vehicle in instance_data['vehicles'] if vehicle['id'] == 'Alvik0']
    raw['actions'] = [row for row in raw['actions'] if row['job_id'] == 'J0']
    raw['assignments'] = [row for row in raw['assignments'] if row['operation_id'] == 'J0_op']
    raw['vehicle_sequences'] = [row for row in raw['vehicle_sequences'] if row['vehicle_id'] == 'Alvik0']
    raw['vehicle_sequences'][0]['mission_ids'] = ['J0/mission/0', 'J0/mission/1']
    events = [row for row in raw['vehicle_timeline'] if row['vehicle_id'] == 'Alvik0' and row['type'] != 'WAIT']
    ret = events[-1]
    assert ret['mission_id'] is None and ret['type'] == 'EMPTY_MOVE'
    last_unload = next(row for row in raw['actions'] if row['type'] == 'D_sink')
    delta = last_unload['end'] - ret['start']
    kept = [row for row in events if row['mission_id'] in {'J0/mission/0', 'J0/mission/1'}]
    assert ret['origin'] == kept[-1]['destination']
    raw['vehicle_timeline'] = kept + [shift(ret, delta)]
    links = {row['action_id'] or f"timeline/{row['id']}" for row in kept}
    ret_link = f"timeline/{ret['id']}"
    raw['trajectories'] = [row for row in raw['trajectories'] if row['action_id'] in links] + [
        shift(row, delta) for row in raw['trajectories'] if row['action_id'] == ret_link]
    load = next(row for row in raw['actions'] if row['type'] == 'C_source')
    service = next(row for row in raw['trajectories'] if row['action_id'] == load['id'])
    for dock in instance_data['docks']:
        if dock['id'] == 'source_dock':
            dock['yaw'] = service['start_yaw']
            dock['yaw_tolerance'] = 0.0
    locked = Instance.model_validate(instance_data)
    search, baseline = rebuild(locked, raw)
    assert verify_bundle(locked, baseline)['report']['executable']
    assert all(row[1]['dock_id'] != 'source_dock' for row in proposals(locked, baseline))
    open_data = deepcopy(instance_data)
    next(dock for dock in open_data['docks'] if dock['id'] == 'source_dock')['yaw'] = None
    unlocked = Instance.model_validate(open_data)
    _, unlocked_plan = rebuild(unlocked, raw)
    candidate, moved = take_j0(proposals(unlocked, unlocked_plan))
    assert verify_bundle(unlocked, rebuild(unlocked, candidate)[1])['report']['executable']
    invalid = verify_bundle(locked, search.to_plan(candidate))['report']
    assert not invalid['executable'] and any(row.get('code') == 'SERVICE_YAW' for row in invalid['diagnostics'])
    return dict(locked_yaw=service['start_yaw'], unlocked_turn=moved, forced_diagnostics=invalid['diagnostics'])


def occupied_control(instance, bundle):
    # J1 clears the source berth just before J0 in the shifted legal seed.
    # Make J0's legal loaded turn slower so the pre-load turn can overlap
    # a positive-length interval of J1's ordinary dock reservation.
    offsets = {'Alvik0': 4, 'Alvik1': -3}
    raw = deepcopy(bundle['plan'])
    loaded = next(row for row in raw['actions'] if row['mission_id'] == 'J0/mission/0' and row['type'] == 'MOVE')
    start, move_id = loaded['start'], loaded['id']
    for key, entries in [('action_id', raw['vehicle_timeline']), ('id', raw['actions'])]:
        for index, row in enumerate(entries):
            if row.get('type') == 'WAIT' or not (row.get('vehicle_id') == 'Alvik0' or row.get('job_id') in {'J0', 'J2'}):
                continue
            if row[key] == move_id:
                row['end'] += 2
            elif row['start'] > start:
                entries[index] = shift(row, 2)
    for index, row in enumerate(raw['trajectories']):
        if row['vehicle_id'] == 'Alvik0' and row['action_id']:
            if row['action_id'] == move_id and row['start'] == start:
                row['end'] += 2
            elif row['start'] > start:
                raw['trajectories'][index] = shift(row, 2)
    raw['actions'] = [shift(row, offsets['Alvik0' if row['job_id'] in {'J0', 'J2'} else 'Alvik1'])
                      for row in raw['actions']]
    raw['vehicle_timeline'] = [shift(row, offsets[row['vehicle_id']]) for row in raw['vehicle_timeline'] if row['type'] != 'WAIT']
    raw['trajectories'] = [shift(row, offsets[row['vehicle_id']]) for row in raw['trajectories'] if row['action_id']]
    # The ordering change also needs room at the sink. Wait at M1 before
    # J3's last pickup and leave Alvik1's original return route intact.
    later = {row['id'] for row in raw['actions'] if row['mission_id'] == 'J3/mission/1'}
    raw['actions'] = [shift(row, 35) if row['id'] in later else row for row in raw['actions']]
    for field in ('vehicle_timeline', 'trajectories'):
        raw[field] = [shift(row, 35) if row['action_id'] in later else row for row in raw[field]]
    search, incumbent = rebuild(instance, raw)
    seed = verify_bundle(instance, incumbent)['report']
    assert seed['executable'], seed['diagnostics']
    data, moved = take_j0(proposals(instance, incumbent))
    assert moved['turn_ticks'] == 3
    raw_candidate = search.to_plan(data)
    approach_end = moved['arrival_tick']
    other_dock = next(row for row in incumbent.vehicle_reservations if row.resource_id == 'source_dock'
                      and row.vehicle_id == 'Alvik1' and row.start < approach_end)
    assert max(other_dock.start, approach_end-moved['turn_ticks']) < min(other_dock.end, approach_end)
    invalid = verify_bundle(instance, raw_candidate)['report']
    issue = [row for row in invalid['diagnostics'] if row.get('code') == 'VEHICLE_COLLISION']
    assert not invalid['executable'] and any(row['action_id'] == 'timeline/missions/timeline/0' for row in issue)
    baseline_gap = minimum_pair_separation(incumbent.model_dump(mode='json'), 'Alvik0', 'Alvik1')
    invalid_gap = minimum_pair_separation(raw_candidate.model_dump(mode='json'), 'Alvik0', 'Alvik1')
    safety_distance = sum(vehicle.profile.radius + vehicle.profile.margin for vehicle in instance.vehicles)
    assert baseline_gap[0] > safety_distance and invalid_gap[0] < safety_distance
    assert search.evaluate(incumbent, 'control_seed', {})
    assert not search.evaluate(raw_candidate, 'forced_occupied_approach', {}, validate_for_repair=True)
    assert search.incumbent == incumbent
    portfolio._prepare_pickup_headings(search, CollisionCache(), monotonic()+4)
    final = search.incumbent
    assert verify_bundle(instance, final)['report']['executable']
    assert final.trajectories != raw_candidate.trajectories
    atomic_json(OUT / 'occupied_seed.json', incumbent.model_dump(mode='json'))
    atomic_json(OUT / 'occupied_rejected.json', raw_candidate.model_dump(mode='json'))
    return dict(shift=offsets, proposal=moved, reserved_dock=other_dock.model_dump(mode='json'),
                collision=issue, independent_pair_clearance=dict(incumbent=baseline_gap, invalid=invalid_gap,
                                                               required=safety_distance),
                incumbent=[incumbent.objective, incumbent.movement_objective],
                retained=[final.objective, final.movement_objective], repair=[
                    {key: row[key] for key in ('stage', 'status', 'retained') if key in row} for row in search.attempts])


def main():
    source = snapshot(ROOT)
    assert source == (BASE / 'release_snapshot.txt').read_text().strip()
    released = (BASE / 'candidate_snapshot.txt').read_text().strip()
    metrics = read(DATA / 'product_metrics_v1.json')['cases']
    one, _, _, _ = compare_case('one', metrics, released)
    two, instance, before, after = compare_case('two', metrics, released)
    yaw = pick_yaw_control(instance, before)
    occupied = occupied_control(instance, before)

    eager = Instance.model_validate(before['instance'])
    next(v for v in eager.vehicles if v.id == 'Alvik0').availability = 9
    _, release_plan = rebuild(eager, before['plan'])
    assert verify_bundle(eager, release_plan)['report']['executable']
    assert all(row[1]['mission_id'] != 'J0/mission/0' for row in proposals(eager, release_plan))
    next(v for v in eager.vehicles if v.id == 'Alvik0').availability = 8
    _, exact_release_plan = rebuild(eager, before['plan'])
    modified_trajectory, moved = take_j0(proposals(eager, exact_release_plan))
    assert moved['approach_start_after'] == 8
    assert verify_bundle(eager, rebuild(eager, modified_trajectory)[1])['report']['executable']
    assert not list(portfolio_pickups.advance_pickup_heading(eager, exact_release_plan, monotonic()-1))
    j2_approach = next(row for row in exact_release_plan.vehicle_timeline if row.mission_id == 'J2/mission/0'
                       and row.type == 'EMPTY_MOVE')
    preceding = next(row for row in exact_release_plan.vehicle_timeline if row.mission_id == 'J0/mission/0'
                     and row.type == 'D')
    j2_move = next(row for row in exact_release_plan.actions if row.mission_id == 'J2/mission/0' and row.type == 'MOVE')
    assert j2_approach.start == preceding.end
    assert any(row.action_id == j2_move.id and row.start == j2_move.start and row.type == 'TURN'
               for row in exact_release_plan.trajectories)
    assert all(row[1]['mission_id'] != 'J2/mission/0' for row in proposals(eager, exact_release_plan))

    raw = deepcopy(after['plan'])
    turn = next(row for row in raw['trajectories'] if row['vehicle_id'] == 'Alvik0' and row['type'] == 'TURN' and row['end'] == 12)
    turn['end_yaw'] += 0.04
    broken = verify_bundle(instance, raw)['report']
    assert not broken['executable'] and any(s['code'] == 'CONTINUITY' for s in broken['diagnostics'])
    stale = {**after, 'plan': raw}
    try:
        reproduce_executable_bundle(stale)
    except ValueError as error:
        assert 'plan_hash' in str(error)
    else:
        raise AssertionError('stale certificate retained after trajectory mutation')
    raw = deepcopy(after['plan'])
    last = trajectory_by_vehicle(raw, 'Alvik0')[-1]
    last['end_position'][0] += 0.25
    invalid_terminal = verify_bundle(instance, raw)['report']
    assert not invalid_terminal['executable']
    assert any(row.get('code') == 'TERMINAL_PARKING' for row in invalid_terminal['diagnostics'])

    reproduced = {}
    for fleet, case in [('one', one), ('two', two)]:
        baseline = read(OLDER / f'final_alvik_{fleet}_portfolio/bundle.json')
        plan = portfolio.solve(Instance.model_validate(baseline['instance']), root=ROOT, warm_start=baseline['plan'],
                               max_seconds=18, max_iterations=1)
        score = plan.objective, plan.movement_objective
        assert score <= (case['product']['objective'], case['product']['movement'])
        assert plan.code_snapshot == source and verify_bundle(Instance.model_validate(baseline['instance']), plan)['report']['executable']
        retained = [row for row in plan.metadata['search_attempts'] if row['stage'] == 'pickup_heading_timing' and row.get('retained')]
        assert retained and retained[0]['mission_id'] == 'J0/mission/0'
        reproduced[fleet] = dict(score=score, attempts=retained)
    atomic_json(OUT / 'alvik_result.json', dict(source_snapshot=source, input_archive_snapshot=released, one=one, two=two,
                re_solved=reproduced, fixed_yaw=yaw, occupied_approach=occupied, availability=dict(blocked_at=9, permitted_at=8),
                preceding_activity_fence=j2_approach.start, expired_deadline=True,
                discontinuous_yaw=broken['diagnostics'], stale_bundle_rejected=True,
                invalid_terminal=invalid_terminal['diagnostics']))
    print('Alvik snapshots, occupancy, release, yaw, replay and terminal position verified.')


if __name__ == '__main__':
    main()
