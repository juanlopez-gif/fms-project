"""Independent reconstruction of the saved pickup and Expanded replay evidence."""

from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
from math import atan2, ceil, cos, dist, hypot, pi, sin
from pathlib import Path
import sys
from time import monotonic

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.routing.parallel import _Search
from fms.routing.portfolio import solve
from fms.routing.portfolio_pickups import advance_pickup_heading
from fms.domain.spatial_solution import SpatialSolution
from fms.simulation.spacetime_replay import reproduce_executable_bundle, verify_bundle


OUT = Path(__file__).resolve().parent
BASE = OUT.parent
ROOT = BASE.parent.parent
PRIOR = ROOT / 'artifacts/fms_optimization/evidence/alvik_final'
CODE = (BASE / 'candidate_snapshot.txt').read_text().strip()
EPS = 1e-8


def read(path):
    return json.loads(path.read_text())


def by_id(rows):
    return {r['id']: r for r in rows}


def digest(raw):
    return sha256(json.dumps(raw, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def link(event):
    return event['action_id'] or 'timeline/' + event['id']


def wrapped(yaw):
    return atan2(sin(yaw), cos(yaw))


def yaw_close(a, b, tolerance=EPS):
    return abs(wrapped(a - b)) <= tolerance


def score(plan):
    return plan['objective'], plan['movement_objective']


def position(s, t):
    p, q = s['start_position'], s['end_position']
    f = (t - s['start']) / (s['end'] - s['start'])
    return tuple(a + f * (b - a) for a, b in zip(p, q))


def nearest(a, b):
    norm = sum(v * v for v in b)
    if norm == 0:
        return 0.0
    return max(0.0, min(1.0, -sum(x * y for x, y in zip(a, b)) / norm))


def concurrent_minimum(a, b):
    best = (float('inf'), 0)
    i = j = 0
    while i < len(a) and j < len(b):
        x, y = a[i], b[j]
        lo, hi = max(x['start'], y['start']), min(x['end'], y['end'])
        if lo <= hi:
            r = [u - v for u, v in zip(position(x, lo), position(y, lo))]
            s = [u - v for u, v in zip(position(x, hi), position(y, hi))]
            offset = [v - u for u, v in zip(r, s)]
            f = nearest(r, offset)
            best = min(best, (hypot(*(u + f * v for u, v in zip(r, offset))), lo + f * (hi - lo)))
        i += x['end'] <= y['end']
        j += y['end'] <= x['end']
    return best


def park_check(instance, plan, paths):
    parks = by_id(instance['parking_slots'])
    vehicles = by_id(instance['vehicles'])
    terminals = {r['vehicle_id']: r for r in plan['vehicle_terminal_states']}
    returns = {}
    for vid, term in terminals.items():
        vehicle = vehicles[vid]
        rows = sorted((r for r in plan['vehicle_timeline'] if r['vehicle_id'] == vid),
                      key=lambda r: (r['start'], r['end']))
        activity = [r for r in rows if r['type'] != 'WAIT']
        assert term['end'] == instance['horizon'] and not term['loaded']
        if not activity:
            assert term['start'] == 0 and term['location'] == vehicle['initial_location_ref']
            assert all(s['type'] == 'WAIT' and not s['loaded'] for s in paths[vid])
            continue
        ret = activity[-1]
        park = parks[vehicle['terminal_parking_id']]
        assert ret['type'] == 'EMPTY_MOVE' and not ret['loaded']
        assert ret['destination'] == term['location'] == {'id': park['id'], 'kind': 'parking'}
        assert ret['end'] == term['start']
        assert dist(paths[vid][-1]['end_position'], park['position']) <= EPS
        if park['yaw'] is not None:
            assert yaw_close(paths[vid][-1]['end_yaw'], park['yaw'], park['yaw_tolerance'])
        for s in paths[vid]:
            if s['start'] >= ret['end']:
                assert s['type'] == 'WAIT' and not s['loaded']
                assert dist(s['start_position'], park['position']) <= EPS
                assert yaw_close(s['start_yaw'], paths[vid][-1]['end_yaw'])
        returns[vid] = [ret['start'], ret['end'], park['id'], paths[vid][-1]['end_yaw']]
    assert set(terminals) == set(vehicles)
    return returns


def arm_and_dock_occupancy(instance, plan, paths):
    arms, docks = by_id(instance['arms']), by_id(instance['docks'])
    arm_by_tick = defaultdict(Counter)
    dock_by_tick = defaultdict(lambda: defaultdict(set))
    for action in plan['actions']:
        for r in action['resources']:
            if r['kind'] == 'arm':
                for tick in range(action['start'], action['end']):
                    arm_by_tick[tick][r['id']] += 1
        if action['type'] not in {'C_source', 'C', 'D', 'D_sink'}:
            continue
        (dock,) = [r['id'] for r in action['resources'] if r['kind'] == 'dock']
        (arm,) = [r['id'] for r in action['resources'] if r['kind'] == 'arm']
        d, a = docks[dock], arms[arm]
        assert dist(d['position'], a['position']) <= a['reach'] + EPS
        service = [s for s in paths[action['vehicle_id']] if s['action_id'] == action['id']]
        assert service and service[0]['start'] == action['start'] and service[-1]['end'] == action['end']
        for s in service:
            assert s['type'] == 'SERVICE' and s['job_id'] == action['job_id']
            assert s['loaded'] == (action['type'] in {'D', 'D_sink'})
            assert all(dist(s[f'{k}_position'], d['position']) <= EPS for k in ('start', 'end'))
            if d['yaw'] is not None:
                assert all(yaw_close(s[f'{k}_yaw'], d['yaw'], d['yaw_tolerance']) for k in ('start', 'end'))
    for vid, segments in paths.items():
        for s in segments:
            if s['type'] not in {'WAIT', 'SERVICE', 'TURN'}:
                continue
            for dock, d in docks.items():
                if dist(s['start_position'], d['position']) <= EPS:
                    for tick in range(ceil(s['start'] - 0.5), ceil(s['end'] - 0.5)):
                        dock_by_tick[tick][dock].add(vid)
    for jobs in arm_by_tick.values():
        assert all(n <= arms[arm]['capacity'] for arm, n in jobs.items())
    for groups in dock_by_tick.values():
        assert all(len(present) <= docks[dock]['capacity'] for dock, present in groups.items())
    for r in plan['vehicle_reservations']:
        if r['kind'] == 'dock':
            assert all(r['vehicle_id'] in dock_by_tick[tick][r['resource_id']]
                       for tick in range(r['start'], r['end']))
    return arm_by_tick, dock_by_tick


def physical(bundle):
    plan, instance = bundle['plan'], bundle['instance']
    assert not instance['obstacles'], 'Independent fixed clearance assumes the archived open maps'
    actors = by_id(instance['vehicles'])
    paths = {vid: sorted((s for s in plan['trajectories'] if s['vehicle_id'] == vid),
                         key=lambda s: (s['start'], s['end'])) for vid in actors}
    solids = [r for k in ('arms', 'machines', 'buffers') for r in instance[k]]
    layout = instance['layout']
    epsilon = max(EPS, instance['spatial_config']['tolerance'])
    min_fixed_clearance = (float('inf'), None)
    footprint = {}
    for vid, segments in paths.items():
        v = actors[vid]
        profile = v['profile']
        radius = profile['radius'] + profile['margin']
        footprint[vid] = radius
        step = instance['time_unit']['seconds_per_tick']
        assert segments[0]['start'] == 0 and segments[-1]['end'] == instance['horizon']
        assert dist(segments[0]['start_position'], v['initial_position']) <= EPS
        assert yaw_close(segments[0]['start_yaw'], v['initial_yaw'])
        for a, b in zip(segments, segments[1:]):
            assert a['end'] == b['start'] and dist(a['end_position'], b['start_position']) <= EPS
            assert yaw_close(a['end_yaw'], b['start_yaw'])
        for s in segments:
            p, q = s['start_position'], s['end_position']
            assert s['end'] > s['start']
            seconds = (s['end'] - s['start']) * step
            delta = [b - a for a, b in zip(p, q)]
            displacement = hypot(*delta)
            yaw_change = abs(wrapped(s['end_yaw'] - s['start_yaw']))
            assert displacement <= seconds * profile['speed'] + EPS
            assert yaw_change * profile['turn_seconds'] / (pi / 2) <= seconds + EPS
            if s['type'] in {'WAIT', 'SERVICE', 'TURN'}:
                assert displacement <= EPS
            if s['type'] != 'TURN':
                assert yaw_change <= EPS
            if s['type'] in {'MOVE', 'EMPTY_MOVE'}:
                assert s['loaded'] == (s['type'] == 'MOVE')
            if profile['motion'] == 'differential' and displacement > EPS:
                assert yaw_close(s['start_yaw'], atan2(delta[1], delta[0]))
            if s['start'] * step < v['availability'] - EPS:
                assert s['type'] == 'WAIT' and p == v['initial_position']
            for point in (p, q):
                x, y = point
                clearance = min(x, y, layout['width'] - x, layout['height'] - y) - radius
                assert clearance > epsilon
                min_fixed_clearance = min(min_fixed_clearance, (clearance, 'border'))
            for solid in solids:
                relative = [x - y for x, y in zip(p, solid['position'])]
                f = nearest(relative, delta)
                clearance = hypot(*(x + f * y for x, y in zip(relative, delta))) - radius - solid['radius']
                assert clearance > epsilon, (vid, s, solid)
                min_fixed_clearance = min(min_fixed_clearance, (clearance, solid['id']))
    pairs = {}
    for vid, other in combinations(sorted(paths), 2):
        distance, tick = concurrent_minimum(paths[vid], paths[other])
        clearance = distance - footprint[vid] - footprint[other]
        assert clearance > epsilon, (vid, other, tick, distance)
        pairs[f'{vid}/{other}'] = dict(centre_distance=distance, clearance=clearance, tick=tick)
    assert score(plan) == (max(a['end'] for a in plan['actions'] if a['type'] == 'D_sink'),
                           sum(s['end'] - s['start'] for s in plan['trajectories']
                               if s['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'}))
    arms, docks = arm_and_dock_occupancy(instance, plan, paths)
    return paths, arms, docks, {'min_fixed_surface_clearance': min_fixed_clearance,
                               'pair_clearances': pairs, 'parking_returns': park_check(instance, plan, paths)}


def pickup_waits(bundle, paths, arm_by_tick, dock_by_tick):
    plan, instance = bundle['plan'], bundle['instance']
    jobs = by_id(instance['jobs'])
    docks = by_id(instance['docks'])
    arms = by_id(instance['arms'])
    unit = instance['time_unit']['seconds_per_tick']
    arm_idle = defaultdict(set)
    arm_idle_scheduled = defaultdict(set)
    scheduled_docks = defaultdict(lambda: defaultdict(Counter))
    for r in plan['vehicle_reservations']:
        if r['kind'] == 'dock':
            for tick in range(r['start'], r['end']):
                scheduled_docks[tick][r['resource_id']][r['vehicle_id']] += r['demand']
    empty_wait = 0
    prep_time = 0
    pickups = {}
    for a in sorted(plan['actions'], key=lambda a: (a['start'], a['job_id'])):
        if a['type'] not in {'C_source', 'C'}:
            continue
        vid, start, job = a['vehicle_id'], a['start'], a['job_id']
        (arm,) = [r['id'] for r in a['resources'] if r['kind'] == 'arm']
        (dock,) = [r['id'] for r in a['resources'] if r['kind'] == 'dock']
        if a['type'] == 'C_source':
            ready = ceil(jobs[job]['release'] / unit)
        else:
            (unload,) = [row for row in plan['actions'] if row['type'] == 'U' and row['job_id'] == job
                         and row['operation_id'] == a['operation_id'] and row['destination'] == a['origin']]
            ready = unload['end']
        staged = start
        preceding = sorted((e for e in plan['vehicle_timeline'] if e['vehicle_id'] == vid and e['end'] <= start
                            and e['end'] > e['start']), key=lambda e: e['end'], reverse=True)
        for e in preceding:
            if (e['end'] != staged or e['type'] != 'WAIT' or e['loaded']
                    or e['origin'] != {'id': dock, 'kind': 'dock'}):
                break
            staged = e['start']
        # Physical arrival precedes the tick at which the approach event ends
        # whenever an arrival turn is stationary at the dock.
        waiting, turning = 0, 0
        contact = start
        for s in reversed(paths[vid]):
            if s['end'] > start:
                continue
            if (s['end'] != contact or s['loaded'] or s['type'] not in {'WAIT', 'TURN'}
                    or dist(s['start_position'], docks[dock]['position']) > EPS):
                break
            contact = s['start']
            if s['type'] == 'WAIT':
                waiting += s['end'] - s['start']
            else:
                turning += s['end'] - s['start']
        free = []
        free_scheduled = []
        for tick in range(ready, start):
            if arm_by_tick[tick][arm] >= arms[arm]['capacity']:
                continue
            others = sum(n for assigned, n in scheduled_docks[tick][dock].items() if assigned != vid)
            if tick < staged and others < docks[dock]['capacity']:
                free_scheduled.append(tick)
                arm_idle_scheduled[arm].add(tick)
            present = dock_by_tick[tick][dock]
            if vid not in present and len(present) < docks[dock]['capacity']:
                free.append(tick)
                arm_idle[arm].add(tick)
        empty_wait += waiting
        prep_time += turning
        pickups[a['mission_id']] = dict(job=job, vehicle=vid, dock=dock, ready=ready, pickup=start,
                                       physically_at_dock=contact, free_arm_dock_missing_vehicle_ticks=free,
                                       event_reservation_free_arm_dock_missing_vehicle_ticks=free_scheduled,
                                       empty_wait_ticks=waiting, empty_turn_ticks=turning)
    return dict(arm_free_wait_ticks=sum(map(len, arm_idle.values())), amr_idle_empty_at_dock_ticks=empty_wait,
                event_reservation_arm_free_wait_ticks=sum(map(len, arm_idle_scheduled.values())),
                amr_empty_dock_preparation_ticks=prep_time, pickups=pickups)


def authenticate(path, *, receipt_id=None):
    bundle = read(path)
    original = bundle['report']
    replay = reproduce_executable_bundle(bundle)
    assert all(original[k] == replay['report'][k] for k in original), path
    assert original['trace_hash'] == digest(bundle['trace'])
    assert original['plan_hash'] == digest(bundle['plan'])
    assert replay['trace'] == bundle['trace'] and replay['trace']['status'] == 'COMPLETED'
    if receipt_id is not None:
        receipt = read(BASE / 'receipts' / (receipt_id + '.json'))
        assert receipt['status'] == 'finished' and receipt['exit_code'] == 0
        assert original['code_snapshot'] == receipt['source_snapshot'] == receipt['snapshot_after']
        assert sha256((BASE / receipt['log']).read_bytes()).hexdigest() == receipt['log_sha256']
        result = read(path.with_name('result.json'))
        assert result['source_snapshot'] == receipt['source_snapshot']
        assert result['bundle_sha256'] == sha256(path.read_bytes()).hexdigest()
        assert result['instance_sha256'] == sha256(path.with_name('instance.json').read_bytes()).hexdigest()
        assert score(bundle['plan']) == (result['objective'], result['movement'])
        assert bundle['plan'] == read(path.with_name('plan.json'))
        assert bundle['instance'] == read(path.with_name('instance.json'))
    return bundle, {k: original[k] for k in ('code_snapshot', 'plan_hash', 'trace_hash', 'instance_hash')}


def first_mission(plan):
    mission = [r for r in plan['vehicle_timeline'] if r['mission_id'] == 'J0/mission/0']
    legs = {r['type']: r for r in mission}
    assert set(legs) == {'EMPTY_MOVE', 'C_source', 'MOVE', 'D'}
    pieces = {k: sorted((s for s in plan['trajectories'] if s['action_id'] == link(r)),
                        key=lambda s: s['start']) for k, r in legs.items()}
    return legs, pieces


def compare_heading(before, after):
    old_legs, old = first_mission(before)
    new_legs, new = first_mission(after)
    old_turn, new_turn = old['MOVE'][0], new['EMPTY_MOVE'][-1]
    assert old_turn['loaded'] and not new_turn['loaded']
    assert old_turn['type'] == new_turn['type'] == 'TURN'
    assert old_turn['end'] - old_turn['start'] == new_turn['end'] - new_turn['start'] == 1
    for key in ('start_yaw', 'end_yaw', 'start_position', 'end_position'):
        assert old_turn[key] == new_turn[key]
    for key in ('start', 'end'):
        assert old_legs['C_source'][key] == new_legs['C_source'][key]
    assert new_legs['EMPTY_MOVE']['start'] == old_legs['EMPTY_MOVE']['start'] - 1
    assert new_legs['EMPTY_MOVE']['end'] == old_legs['EMPTY_MOVE']['end']
    assert new_legs['MOVE']['end'] == old_legs['MOVE']['end'] - 1
    assert new['C_source'][0]['start_yaw'] == new['C_source'][0]['end_yaw'] == new_turn['end_yaw']
    for previous, following in zip(old['EMPTY_MOVE'], new['EMPTY_MOVE'][:-1], strict=True):
        assert following == dict(previous, start=previous['start'] - 1, end=previous['end'] - 1)
    for previous, following in zip(old['MOVE'][1:], new['MOVE'], strict=True):
        assert following == dict(previous, start=previous['start'] - 1, end=previous['end'] - 1)
    assert before['vehicle_sequences'] == after['vehicle_sequences']
    return {'old_turn': old_turn, 'empty_turn': new_turn, 'old_events': old_legs, 'new_events': new_legs}


def guards_and_negative_controls(before, product):
    raw = before['instance']
    instance = Instance.model_validate(raw)
    seed = SpatialSolution.model_validate(before['plan'])

    def first(candidate_instance, limit=5):
        return [candidate for candidate, witness in advance_pickup_heading(
                candidate_instance, seed, monotonic() + limit) if witness['mission_id'] == 'J0/mission/0']

    (direct,) = first(instance)
    assert not first(instance, -1)
    changed = deepcopy(raw)
    changed['vehicles'][0]['availability'] = 9
    assert not first(Instance.model_validate(changed))
    changed = deepcopy(raw)
    changed['vehicles'][0]['profile']['motion'] = 'holonomic'
    assert not first(Instance.model_validate(changed))
    changed = deepcopy(raw)
    by_id(changed['docks'])['source_dock']['yaw'] = pi / 2
    assert not first(Instance.model_validate(changed))
    search = _Search(instance, CODE, 5, None)
    direct_plan = search.to_plan(direct)
    direct_replay = verify_bundle(instance, direct_plan, code_snapshot=CODE)
    assert direct_replay['report']['executable']
    direct_witness = compare_heading(before['plan'], direct_replay['plan'])
    assert score(direct_replay['plan']) == score(before['plan'])

    bad_plan = deepcopy(product['plan'])
    broken = next(s for s in bad_plan['trajectories'] if s['type'] == 'TURN' and s['start'] == 11)
    broken['end_yaw'] += 0.1
    bad = verify_bundle(instance, bad_plan, code_snapshot=CODE)
    assert not bad['report']['executable']
    assert 'CONTINUITY' in {f['code'] for f in bad['report']['diagnostics']}

    rehashed = deepcopy(product)
    rehashed['trace']['events'][0]['action']['id'] += '/forged'
    for location in ('report', 'trajectories'):
        rehashed[location]['trace_hash'] = digest(rehashed['trace'])
    try:
        reproduce_executable_bundle(rehashed)
    except ValueError as e:
        assert 'cannot reproduce' in str(e)
    else:
        raise AssertionError('altered event accepted despite recomputed evidence links')
    return dict(expired_deadline=True, exact_vehicle_availability_boundary=True, holonomic_excluded=True,
                fixed_dock_yaw_excluded=True, forged_yaw_rejected=True, rehashed_event_trace_rejected=True,
                direct_unretimed_one_alvik=direct_witness)


def main():
    assert snapshot(Path.cwd()) == CODE
    details = {'snapshot': CODE, 'alvik': {}, 'expanded': {}}
    for mode, expected in {'one': ((197, 194), (196, 194)), 'two': ((99, 199), (98, 199))}.items():
        reference_dir = PRIOR / f'final_alvik_{mode}_portfolio'
        before, before_links = authenticate(reference_dir / 'bundle.json')
        product_dir = BASE / f'alvik/product_v1_{mode}'
        instance = Instance.model_validate(before['instance'])
        if (product_dir / 'bundle.json').exists():
            product, product_links = authenticate(product_dir / 'bundle.json', receipt_id=f'alvik_product_v1_{mode}')
            result = read(product_dir / 'result.json')
            assert result['seed_file_sha256'] == sha256((reference_dir / 'plan.json').read_bytes()).hexdigest()
            assert read(reference_dir / 'plan.json') == before['plan']
            assert product_links['code_snapshot'] == CODE
        else:
            # Keep an independently run product sample even if the archived run is queued.
            product = product_links = None
        baseline = SpatialSolution.model_validate(before['plan'])
        updates = []
        generated = solve(instance, root=Path.cwd(), warm_start=baseline, max_seconds=30,
                          max_iterations=8, on_incumbent=updates.append)
        generated_bundle = verify_bundle(instance, generated, code_snapshot=CODE)
        assert generated_bundle['report']['executable'] and score(generated_bundle['plan']) == expected[1]
        for update in updates:
            assert verify_bundle(instance, update, code_snapshot=CODE)['report']['executable']
        if product is None:
            product = {**generated_bundle, 'instance': before['instance']}
            product_links = {k: product['report'][k]
                             for k in ('code_snapshot', 'plan_hash', 'trace_hash', 'instance_hash')}
        assert product['instance'] == before['instance']
        assert product['instance']['solver_config']['workers'] == 1
        assert (score(before['plan']), score(product['plan'])) == expected
        expected_action_digest = digest({'actions': product['plan']['actions'],
                                         'trajectory': product['plan']['trajectories']})
        assert expected_action_digest == digest({'actions': generated_bundle['plan']['actions'],
                                                'trajectory': generated_bundle['plan']['trajectories']})
        final_stage = generated.metadata['incumbent_history'][-1]
        assert final_stage['stage'] == 'pickup_heading_timing' and final_stage['action_trajectory_hash'] == expected_action_digest
        summary = {'reference_links': before_links, 'product_links': product_links,
                   'rerun_action_trajectory_hash': expected_action_digest, 'rerun_incumbents': len(updates),
                   'product_archive_present': (product_dir / 'bundle.json').exists(),
                   'heading_change': compare_heading(before['plan'], product['plan'])}
        for label, bundle in [('reference', before), ('product', product)]:
            paths, arms, docks, geometry = physical(bundle)
            summary[label] = dict(score=score(bundle['plan']), geometry=geometry,
                                  waits=pickup_waits(bundle, paths, arms, docks))
        waits = [summary[label]['waits'] for label in ('reference', 'product')]
        expected_waits = {'one': [(202, 205, 0, 0), (202, 204, 0, 1)],
                          'two': [(112, 114, 0, 0), (111, 112, 0, 1)]}
        assert [tuple(w[k] for k in ('arm_free_wait_ticks', 'event_reservation_arm_free_wait_ticks',
                                     'amr_idle_empty_at_dock_ticks', 'amr_empty_dock_preparation_ticks'))
                for w in waits] == expected_waits[mode]
        details['alvik'][mode] = summary
        if mode == 'one':
            details['negative_controls'] = guards_and_negative_controls(before, product)
    if '--expanded' in sys.argv:
        for label, expected in {'combined_reference_missions': (276, 791),
                                'combined_reference_portfolio': (283, 782),
                                'combined_arm_repair': (283, 782),
                                'combined_missions_first': (273, 781),
                                'combined_candidate_missions_v1': (272, 781)}.items():
            bundle, links = authenticate(BASE / label / 'bundle.json', receipt_id=label)
            assert score(bundle['plan']) == expected
            _, _, _, geometry = physical(bundle)
            details['expanded'][label] = {'score': expected, 'links': links, 'geometry': geometry}
        assert len({row['links']['instance_hash'] for row in details['expanded'].values()}) == 1
    target = OUT / 'checks.json'
    target.write_text(json.dumps(details, indent=2, sort_keys=True) + '\n')
    for mode, row in details['alvik'].items():
        for group in ('reference', 'product'):
            waits = row[group]['waits']
            print(mode, group, row[group]['score'], [waits[k] for k in (
                'arm_free_wait_ticks', 'event_reservation_arm_free_wait_ticks',
                'amr_idle_empty_at_dock_ticks', 'amr_empty_dock_preparation_ticks')])
    print('R3 scores', {key: row['score'] for key, row in details['expanded'].items()})
    print('Evidence', target.relative_to(ROOT))


if __name__ == '__main__':
    main()
