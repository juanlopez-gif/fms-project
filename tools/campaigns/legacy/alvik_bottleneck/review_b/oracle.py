"""Independent checks on the archived Alvik geometry and event streams."""

import json
from collections import defaultdict
from itertools import combinations
from math import atan2, cos, dist, hypot, pi, sin
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent
PILOT = ROOT.parent / 'pilot'
CASES = {'one': 'spatial_bundle.json', 'two': 'spatial_bundle.json', 'reactive': 'perturbation_bundle.json'}
EPS = 1e-8


def load(path):
    return json.loads(path.read_text())


def angle_difference(origin, target):
    return abs(atan2(sin(target - origin), cos(target - origin)))


def position(segment, t):
    start, end = segment['start'], segment['end']
    progress = (t - start) / (end - start)
    return tuple(a + progress * (b - a) for a, b in zip(segment['start_position'], segment['end_position']))


def point_to_segment(origin, target, point):
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    d2 = dx * dx + dy * dy
    fraction = ((point[0] - origin[0]) * dx + (point[1] - origin[1]) * dy) / d2 if d2 else 0
    fraction = max(0, min(1, fraction))
    return hypot(origin[0] + fraction * dx - point[0], origin[1] + fraction * dy - point[1])


def min_mobile_gap(first, second):
    result = None
    for a in first:
        for b in second:
            start = max(a['start'], b['start'])
            end = min(a['end'], b['end'])
            if start > end:
                continue
            p0, q0 = position(a, start), position(b, start)
            p1, q1 = position(a, end), position(b, end)
            delta0 = tuple(x-y for x, y in zip(p0, q0))
            delta1 = tuple(x-y for x, y in zip(p1, q1))
            separation = point_to_segment(delta0, delta1, (0, 0))
            if result is None or separation < result['distance']:
                result = {'distance': separation, 'overlap': [start, end],
                          'actions': [a['action_id'], b['action_id']]}
    return result


def audit_case(name, bundle):
    instance = bundle['instance']
    layout = instance['layout']
    horizon = instance['horizon']
    seconds = instance['time_unit']['seconds_per_tick']
    vehicles = {vehicle['id']: vehicle for vehicle in instance['vehicles']}
    stations = {station['id']: station for group in ('docks', 'parking_slots') for station in instance[group]}
    arms = {arm['id']: arm for arm in instance['arms']}
    fixtures = instance['machines'] + instance['arms'] + instance['buffers']
    groups = defaultdict(list)
    for segment in bundle['trajectories']['segments']:
        groups[segment['vehicle_id']].append(segment)
    actions = [event['action'] for event in bundle['trace']['events'] if event['type'] == 'START']
    assert bundle['trace']['status'] == 'COMPLETED'
    makespan = max(action['end'] for action in actions if action['type'] == 'D_sink')
    assert makespan == bundle['plan']['objective']

    turns, movement, utilization = 0, 0, {}
    min_static_clearance = float('inf')
    for vehicle_id, vehicle in vehicles.items():
        rows = sorted(groups[vehicle_id], key=lambda row: row['start'])
        profile = vehicle['profile']
        footprint = profile['radius'] + profile['margin']
        previous_t, previous_pos, previous_yaw = 0, vehicle['initial_position'], vehicle['initial_yaw']
        busy = 0
        for row in rows:
            p, q = row['start_position'], row['end_position']
            yaw_a, yaw_b = row['start_yaw'], row['end_yaw']
            length, duration = dist(p, q), row['end'] - row['start']
            assert previous_t == row['start'] and duration > 0
            assert dist(p, previous_pos) <= EPS and angle_difference(previous_yaw, yaw_a) <= EPS
            if row['type'] in ('MOVE', 'EMPTY_MOVE'):
                assert length <= duration * profile['speed'] * seconds + EPS
                assert length > EPS and angle_difference(yaw_a, atan2(q[1]-p[1], q[0]-p[0])) <= EPS
                assert angle_difference(yaw_a, yaw_b) <= EPS
            else:
                assert length <= EPS
                if row['type'] == 'TURN':
                    turns += 1
                    assert angle_difference(yaw_a, yaw_b) * profile['turn_seconds'] <= duration * seconds * pi / 2 + EPS
                else:
                    assert angle_difference(yaw_a, yaw_b) <= EPS
            for x, y in (p, q):
                assert footprint < x < layout['width'] - footprint
                assert footprint < y < layout['height'] - footprint
            for fixed in fixtures:
                clearance = point_to_segment(p, q, fixed['position']) - footprint - fixed['radius']
                min_static_clearance = min(min_static_clearance, clearance)
                assert clearance > EPS
            if row['type'] != 'WAIT':
                busy += max(0, min(row['end'], makespan) - row['start'])
            if row['type'] in ('TURN', 'MOVE', 'EMPTY_MOVE'):
                movement += duration
            previous_t, previous_pos, previous_yaw = row['end'], q, yaw_b
        assert previous_t == horizon
        assert dist(previous_pos, stations[vehicle['terminal_parking_id']]['position']) <= EPS
        utilization[vehicle_id] = busy
    assert movement == bundle['plan']['movement_objective']

    pairs = []
    for va, vb in combinations(vehicles, 2):
        result = min_mobile_gap(groups[va], groups[vb])
        threshold = sum(vehicles[v]['profile']['radius'] + vehicles[v]['profile']['margin'] for v in (va, vb))
        assert result['distance'] > threshold + EPS
        result.update(vehicle_ids=[va, vb], minimum_clearance=result['distance']-threshold)
        pairs.append(result)

    exclusive = defaultdict(list)
    for action in actions:
        for resource in action['resources']:
            if resource['kind'] in ('arm', 'dock', 'vehicle') and action['end'] > action['start']:
                exclusive[resource['id']].append((action['start'], action['end']))
    for times in exclusive.values():
        times.sort()
        assert all(finish <= next_start for (_, finish), (next_start, _) in zip(times, times[1:]))

    first = min((row for row in actions if row['type'] == 'C_source'), key=lambda row: row['start'])
    used = {row['kind']: row['id'] for row in first['resources']}
    berth = stations[used['dock']]['position']
    assert dist(arms[used['arm']]['position'], berth) <= arms[used['arm']]['reach']
    assert dist(arms[used['arm']]['position'], layout['source']) <= arms[used['arm']]['reach']
    assert exclusive[used['arm']][0] == (first['start'], first['end'])
    inbound = max((row for row in actions if row['type'] == 'EMPTY_MOVE'
                   and row['vehicle_id'] == used['vehicle'] and row['end'] <= first['start']
                   and row['destination']['id'] == used['dock']), key=lambda row: row['end'])
    service, = [row for row in groups[used['vehicle']] if row['type'] == 'SERVICE' and row['action_id'] == first['id']]
    assert service['start'] == first['start'] and service['end'] == first['end']
    assert dist(service['start_position'], berth) <= EPS
    release = next(job['release']/seconds for job in instance['jobs'] if job['id'] == first['job_id'])
    assert first['start'] >= release

    html = (PILOT / name / 'animation.html').read_text()
    supplied = json.loads(html.split('<script id="fms-data" type="application/json">', 1)[1].split('</script>', 1)[0])
    assert supplied['trajectories'] == bundle['trajectories'] and supplied['trace'] == bundle['trace']
    svg = ElementTree.parse(PILOT / name / 'gantt.svg').getroot()
    bells = [node.text for node in svg.iter('{http://www.w3.org/2000/svg}title')]
    assert f'C_source [{first["start"]},{first["end"]})' in bells
    assert f'EMPTY_MOVE [{inbound["start"]},{inbound["end"]})' in bells

    archived = bundle['report']
    report = load(ROOT / f'cli_{name}.json')
    assert report['executable'] and archived['executable'] and report['plan_hash'] == archived['plan_hash']
    return {'makespan': makespan, 'movement': movement, 'horizon_checked': horizon,
            'activity_before_last_delivery': utilization, 'turns': turns,
            'minimum_fixed_clearance': min_static_clearance, 'pair_clearance': pairs,
            'first_loading': {'arm': used['arm'], 'vehicle': used['vehicle'], 'release': release,
                              'pick_up': [first['start'], first['end']], 'approach': [inbound['start'], inbound['end']],
                              'after_release_wait': first['start']-release, 'before_service_dock_wait': first['start']-inbound['end']},
            'archived_trace_hash': archived['trace_hash'], 'replayed_trace_hash': report['trace_hash'],
            'gantt_caption': next(svg.iter('{http://www.w3.org/2000/svg}text')).text}


if __name__ == '__main__':
    cases = {name: load(PILOT / name / path) for name, path in CASES.items()}
    cases_two = dict(cases['two']['instance'])
    vehicles = cases_two.pop('vehicles')
    cases_one = dict(cases['one']['instance'])
    first_vehicle, = cases_one.pop('vehicles')
    assert cases_one == cases_two and vehicles[0] == first_vehicle and len(vehicles) == 2
    results = {name: audit_case(name, bundle) for name, bundle in cases.items()}
    (ROOT / 'independent_metrics.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results))
