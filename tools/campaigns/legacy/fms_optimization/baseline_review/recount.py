"""Independent audit of the obstacle-free, fixed-dock baseline bundles."""

import argparse
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from math import ceil, dist, sqrt
from pathlib import Path


def vector(a, b):
    return tuple(y - x for x, y in zip(a, b, strict=True))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def min_square(a, v, duration):
    u = min(duration, max(0.0, -dot(a, v) / dot(v, v))) if dot(v, v) else 0.0
    p = tuple(x + u * dx for x, dx in zip(a, v, strict=True))
    return dot(p, p), u


def position_at(row, time):
    alpha = (time - row['start']) / (row['end'] - row['start'])
    return tuple(a + alpha * step for a, step in
                 zip(row['start_position'], vector(row['start_position'], row['end_position']), strict=True))


def velocity(row):
    return tuple(v / (row['end'] - row['start']) for v in vector(row['start_position'], row['end_position']))


def coupled(left, right):
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = left[i], right[j]
        start, end = max(a['start'], b['start']), min(a['end'], b['end'])
        if start <= end:
            p = vector(position_at(a, start), position_at(b, start))
            v = vector(velocity(a), velocity(b))
            square, delta = min_square(p, v, end - start)
            yield sqrt(square), start + delta, a, b
        if a['end'] < b['end']:
            i += 1
        else:
            j += 1


def recount_geometry(instance, by_vehicle):
    assert not instance['obstacles'], 'only the obstacle-free baselines were scoped'
    assert all(v['profile']['motion'] == 'holonomic' for v in instance['vehicles'])
    fixed = [item for key in ('machines', 'arms', 'buffers') for item in instance[key]]
    horizon = instance['horizon']
    tolerance = max(1e-8, instance['spatial_config']['tolerance'])
    parks = {p['id']: p['position'] for p in instance['parking_slots']}
    radii = {}
    violations = []
    for vehicle in instance['vehicles']:
        name = vehicle['id']
        profile = vehicle['profile']
        radii[name] = profile['radius'] + profile['margin']
        path = by_vehicle[name]
        assert path[0]['start'] == 0 and path[-1]['end'] == horizon
        assert path[0]['start_position'] == vehicle['initial_position']
        if vehicle['terminal_parking_id'] and any(r['action_id'] for r in path):
            assert path[-1]['end_position'] == parks[vehicle['terminal_parking_id']]
        for a, b in zip(path, path[1:]):
            assert (a['end'], a['end_position'], a['end_yaw']) == (b['start'], b['start_position'], b['start_yaw'])
        for row in path:
            a, b = row['start_position'], row['end_position']
            dt = row['end'] - row['start']
            assert dt > 0 and row['start_yaw'] == row['end_yaw']
            delta = vector(tuple(map(lambda x: Fraction(str(x)), a)), tuple(map(lambda x: Fraction(str(x)), b)))
            budget = Fraction(str(profile['speed'])) * Fraction(str(dt)) * Fraction(str(instance['time_unit']['seconds_per_tick']))
            assert dot(delta, delta) <= budget * budget
            if row['type'] in {'WAIT', 'SERVICE'}:
                assert a == b
            assert row['type'] in {'WAIT', 'SERVICE', 'MOVE', 'EMPTY_MOVE'}
            if row['type'] in {'MOVE', 'EMPTY_MOVE'}:
                assert row['loaded'] == (row['type'] == 'MOVE')
            width, height = instance['layout']['width'], instance['layout']['height']
            assert all(min(x, y, width - x, height - y) > radii[name] + tolerance for x, y in (a, b))
            for body in fixed:
                p = vector(body['position'], a)
                square, alpha = min_square(p, vector(a, b), 1.0)
                limit = radii[name] + body['radius'] + tolerance
                if square <= limit * limit:
                    violations.append({'kind': 'fixed', 'vehicle': name, 'body': body['id'], 'time': row['start'] + dt * alpha})
    minimum = None
    contacts = 0
    for a, b in combinations(sorted(by_vehicle), 2):
        limit = radii[a] + radii[b] + tolerance
        for distance, t, seg_a, seg_b in coupled(by_vehicle[a], by_vehicle[b]):
            contacts += 1
            row = dict(kind='mobile', vehicles=[a, b], distance=distance, time=t, limit=limit,
                       actions=[seg_a['action_id'], seg_b['action_id']])
            if distance <= limit:
                violations.append(row)
            if minimum is None or distance < minimum['distance']:
                minimum = row
    return dict(continuous_overlap_windows_checked=contacts, closest_mobile_approach=minimum, violations=violations)


def overlap(a, b):
    return max(a['start'], b['start']) < min(a['end'], b['end'])


def occupancy(instance, reservations):
    limits = {x['id']: x['capacity'] for key in ('docks', 'parking_slots', 'machines', 'buffers') for x in instance[key]}
    by_resource = defaultdict(lambda: defaultdict(int))
    for row in reservations:
        if row['start'] >= row['end']:
            continue
        resource = row['kind'], row['resource_id']
        by_resource[resource][row['start']] += row['demand']
        by_resource[resource][row['end']] -= row['demand']
    peak_demands = {}
    violations = []
    for (kind, name), changes in sorted(by_resource.items()):
        count = peak = 0
        for t, delta in sorted(changes.items()):
            count += delta
            if count > limits.get(name, 1):
                violations.append(dict(resource=name, kind=kind, time=t))
            peak = max(peak, count)
        assert count == 0
        peak_demands[kind + ':' + name] = peak
    return dict(peak_demands=peak_demands, violations=violations)


def exact_custody(instance, paths, actions):
    docks = {d['id']: tuple(d['position']) for d in instance['docks']}
    actors = {v['id']: v for v in instance['vehicles']}
    stages = {
        'C_source': 'load', 'C': 'load', 'MOVE': 'move',
        'D': 'unload', 'D_sink': 'unload',
    }
    groups = defaultdict(dict)
    for action in actions:
        stage = stages.get(action['type'])
        if stage:
            mission = groups[action['mission_id']]
            assert stage not in mission
            mission[stage] = action
    seen = defaultdict(list)
    for trip in groups.values():
        c, m, d = (trip[key] for key in ('load', 'move', 'unload'))
        vehicle = m['vehicle_id']
        assert c['vehicle_id'] == vehicle == d['vehicle_id']
        origin, destination = docks[m['origin_dock_id']], docks[m['destination_dock_id']]
        for time, pose in ((c['start'], origin), (m['start'], origin), (m['end'], destination), (d['end'], destination)):
            assert any(seg['start'] == time and tuple(seg['start_position']) == pose
                       or seg['end'] == time and tuple(seg['end_position']) == pose for seg in paths[vehicle])
        assert c['end'] <= m['start'] <= m['end'] <= d['start']
        seen[vehicle].append((c['start'], d['end'], origin, destination))
    unit = Fraction(str(instance['time_unit']['seconds_per_tick']))
    checked = 0
    roots = 0
    for vehicle, trips in seen.items():
        spec = actors[vehicle]
        ready = ceil(Fraction(str(spec['availability'])) / unit)
        previous = tuple(spec['initial_position'])
        for segment in paths[vehicle]:
            if segment['start'] <= ready <= segment['end']:
                assert position_at(segment, ready) == previous
                break
        roots += 1
        speed = Fraction(str(spec['profile']['speed'])) * unit
        for start, stop, dock, target in sorted(trips):
            assert stop > start >= ready
            delta = vector(tuple(Fraction(str(x)) for x in previous), tuple(Fraction(str(x)) for x in dock))
            assert dot(delta, delta) <= (speed * (start - ready))**2
            ready, previous = stop, target
            checked += 1
    return dict(roots=roots, missions=checked, successor_links=checked - roots)


def shifted_access(instance, path, before, pickup, access, delta, direct):
    """Change a final job's access and shift subsequent motion. Keep other paths fixed."""
    name = pickup['vehicle_id']
    arrivals = [r['end'] for r in access if r['type'] == 'EMPTY_MOVE' and r['destination']['kind'] == 'parking']
    if not direct and not arrivals:
        return None, {'no_intermediate_parking': True}
    start = before['end'] if direct else max(arrivals)
    pickup_start = pickup['start'] - delta
    join = next(r['end_position'] for r in path if r['end'] == start)
    source = next(d['position'] for d in instance['docks'] if d['id'] == instance['layout']['source_dock_id'])
    vehicle = next(v for v in instance['vehicles'] if v['id'] == name)
    speed = vehicle['profile']['speed'] * instance['time_unit']['seconds_per_tick']
    drive_time = ceil(dist(join, source) / speed)
    depart = pickup_start - drive_time
    if depart < start:
        return None, {'speed_precludes_this_advance': True}
    yaw = next(r['end_yaw'] for r in path if r['end'] == start)
    prefix = [r for r in path if r['end'] <= start]
    if depart > start:
        prefix.append(dict(start=start, end=depart, start_position=join, end_position=join, start_yaw=yaw, end_yaw=yaw,
                           vehicle_id=name, loaded=False, type='WAIT', action_id=None))
    prefix.append(dict(start=depart, end=pickup_start, start_position=join, end_position=source, start_yaw=yaw, end_yaw=yaw,
                       vehicle_id=name, loaded=False, type='EMPTY_MOVE', action_id='counterfactual/access'))
    for r in path:
        if r['start'] >= pickup['start']:
            end = r['end'] if r['end'] == instance['horizon'] else r['end'] - delta
            prefix.append({**r, 'start': r['start'] - delta, 'end': end})
    return prefix, dict(access_interval=[depart, pickup_start])


def geometry_ablation(instance, by_vehicle, before, pickup, access, delta, direct):
    name = pickup['vehicle_id']
    path, evidence = shifted_access(instance, by_vehicle[name], before, pickup, access, delta, direct)
    if path is None:
        return evidence
    try:
        geo = recount_geometry(instance, {**by_vehicle, name: path})
    except AssertionError:
        return dict(unsupported_join=True)
    points = geo['violations']
    return dict(**evidence, violation_count=len(points),
                first_violation=min(points, key=lambda p: p['time']) if points else None,
                closest=geo['closest_mobile_approach'])


def analyse(file):
    bundle = json.loads(file.read_text())
    instance, plan = bundle['instance'], bundle['plan']
    assert plan['trajectories'] == bundle['trajectories']['segments']
    by_vehicle = defaultdict(list)
    movement = defaultdict(float)
    for row in plan['trajectories']:
        by_vehicle[row['vehicle_id']].append(row)
        if row['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'}:
            movement['loaded' if row['loaded'] else 'empty'] += row['end'] - row['start']
    for path in by_vehicle.values():
        path.sort(key=lambda r: r['start'])
    actions = plan['actions']
    deliveries = sorted((a for a in actions if a['type'] == 'D_sink'), key=lambda a: a['end'])
    last = deliveries[-1]
    assert len(deliveries) == len(instance['jobs']) and last['end'] == plan['objective']
    assert sum(movement.values()) == plan['movement_objective']
    job = last['job_id']
    last_chain = sorted((a for a in actions if a['job_id'] == job), key=lambda a: a['start'])
    links = [(a['type'], a['start'], a['end'], a['machine_id']) for a in last_chain]
    gaps = [[a['end'], b['start'], b['type'], b['machine_id']]
            for a, b in zip(last_chain, last_chain[1:]) if a['end'] != b['start']]
    assert all(a['end'] <= b['start'] for a, b in zip(last_chain, last_chain[1:]))
    first = last_chain[0]
    assert first['type'] == 'C_source'
    vehicle = first['vehicle_id']
    before = max((a for a in deliveries if a['end'] <= first['start'] and a['vehicle_id'] == vehicle),
                 key=lambda a: a['end'], default=None)
    access = [r for r in plan['vehicle_timeline']
              if r['vehicle_id'] == vehicle and (before['end'] if before else 0) <= r['start'] < first['start']]
    assert all(r['end'] <= first['start'] for r in access)
    updated_cases = {}
    for direct in (False, True):
        trials = []
        for delta in range(0, 17):
            if before is None:
                break
            shrunk = geometry_ablation(instance, by_vehicle, before, first, access, delta, direct)
            shifted = [{**a, 'start': a['start'] - delta, 'end': a['end'] - delta} for a in last_chain]
            same_arm = []
            for a in shifted:
                arm = {r['id'] for r in a['resources'] if r['kind'] == 'arm'}
                for b in actions:
                    if b['job_id'] != job and overlap(a, b) and arm & {r['id'] for r in b['resources'] if r['kind'] == 'arm'}:
                        same_arm.append([a['id'], b['id']])
            trials.append({**shrunk, 'advance': delta, 'arm_conflicts': same_arm})
        updated_cases['bypass_parking' if direct else 'leave_parking_earlier'] = trials
    other_loaded = [a for a in actions if a['type'] == 'C_source' and a['job_id'] != job]
    source_service_blockages = [[a['job_id'], a['start'], a['end']] for a in sorted(other_loaded, key=lambda r: r['start'])]
    geometry = recount_geometry(instance, by_vehicle)
    custody = exact_custody(instance, by_vehicle, actions)
    reservations = occupancy(instance, plan['resource_reservations'])
    support = occupancy(instance, plan['vehicle_reservations'])
    assert not geometry['violations'] and not reservations['violations']
    assert not support['violations']
    return dict(path=str(file), sha256=sha256(file.read_bytes()).hexdigest(), instance_hash=plan['instance_hash'],
                objective=[plan['objective'], plan['movement_objective']], movement=movement, last_job=job, last_job_events=links,
                last_job_gaps=gaps, first_vehicle=vehicle, before_job=before['job_id'] if before else None,
                access_events=[[r['type'], r['start'], r['end'], r['origin']['id'], r['destination']['id']] for r in access],
                release=next(j['release'] for j in instance['jobs'] if j['id'] == job),
                second_last=[deliveries[-2]['job_id'], deliveries[-2]['end']],
                other_source_services=source_service_blockages, geometry=geometry, reservations=reservations,
                vehicle_reservations=support, exact_custody=custody,
                diagnostic_counterfactuals=updated_cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundles', nargs='+', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps([analyse(path) for path in args.bundles], sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    main()
