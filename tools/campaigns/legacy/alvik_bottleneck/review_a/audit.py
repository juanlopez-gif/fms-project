"""Independent arithmetic and END-event audit of the Alvik capacity study."""

from fractions import Fraction
from hashlib import sha256
import json
from math import isqrt, sqrt
from pathlib import Path


PILOT = Path(__file__).resolve().parents[1] / 'pilot'


def load(case, filename):
    blob = (PILOT / case / filename).read_bytes()
    bundle = json.loads(blob)
    assert bundle['report']['executable'] and bundle['trace']['status'] == 'COMPLETED'
    return bundle, sha256(blob).hexdigest()


def audit_events(bundle):
    completed = [entry['action'] for entry in bundle['trace']['events'] if entry['type'] == 'END']
    assert len({action['id'] for action in completed}) == len(completed)
    deliveries = [action for action in completed if action['type'] == 'D_sink']
    assert {action['job_id'] for action in deliveries} == {job['id'] for job in bundle['instance']['jobs']}
    assert len(deliveries) == len(bundle['instance']['jobs'])
    first_pickup = min((row for row in completed if row['type'] == 'C_source'), key=lambda row: row['start'])
    source_dock = bundle['instance']['layout']['source_dock_id']
    arm, = [row['id'] for row in first_pickup['resources'] if row['kind'] == 'arm']
    job = first_pickup['job_id']
    release = next(row['release'] for row in bundle['instance']['jobs'] if row['id'] == job)
    arrival = max((row for row in completed if row['type'] == 'EMPTY_MOVE' and row['end'] <= first_pickup['start']
                   and row['destination']['id'] == source_dock and row['vehicle_id'] == first_pickup['vehicle_id']),
                  key=lambda row: row['end'])
    assert arrival['origin']['kind'] == 'parking' and first_pickup['start'] >= release
    resources_during_approach = {'arm': arm, 'dock': source_dock}
    between_release_and_arrival = [row['id'] for row in completed if max(row['start'], release) < min(row['end'], arrival['end'])
                                   and any(resources_during_approach.get(r['kind']) == r['id'] for r in row['resources'])]
    access_ids = {arrival['id'], 'timeline/' + arrival['id']}
    approach_segments = [{'type': row['type'], 'window': [row['start'], row['end']]}
                         for row in bundle['trajectories']['segments'] if row.get('action_id') in access_ids]
    assert {row['type'] for row in approach_segments} >= {'TURN', 'EMPTY_MOVE'}
    workload = {}
    for label in ('arm', 'machine'):
        for row in completed:
            if label == 'machine' and row['type'] != 'PROCESS':
                continue
            for resource in row['resources']:
                if resource['kind'] == label:
                    key = resource['id']
                    workload[key] = workload.get(key, 0) + row['end'] - row['start']
    return {
        'makespan': max(action['end'] for action in deliveries),
        'first_delivered_to_arm': job,
        'vehicle': first_pickup['vehicle_id'],
        'first_release': release,
        'access_action': arrival['id'],
        'access': [arrival['start'], arrival['end']],
        'access_segments': approach_segments,
        'first_pickup_action': first_pickup['id'],
        'pickup': [first_pickup['start'], first_pickup['end']],
        'occupied_source_or_arm_during_post_release_access': between_release_and_arrival,
        'arm_and_effective_machine_work': workload,
    }


def one_vehicle_bound(instance):
    assert len(instance['vehicles']) == 1 and instance['vehicles'][0]['capacity'] == 1
    speed = Fraction(str(instance['vehicles'][0]['profile']['speed']))
    unit = Fraction(str(instance['time_unit']['seconds_per_tick']))
    assert speed == unit == 1
    assert all(arm['service_duration'] == 1 for arm in instance['arms'])
    docks = {dock['id']: tuple(map(Fraction, dock['position'])) for dock in instance['docks']}
    machines = {machine['id']: machine['dock'] for machine in instance['machines']}
    source, sink = (docks[instance['layout'][key]] for key in ('source_dock_id', 'sink_dock_id'))
    minima, continuous = {}, []
    for job in instance['jobs']:
        assert len(job['operations']) == len(job['operations'][0]['alternatives']) == 1
        middle = docks[machines[job['operations'][0]['alternatives'][0]['machine_id']]]
        routes = (source, middle, sink)
        squared = [sum((b-a)**2 for a,b in zip(start, end, strict=True)) for start, end in zip(routes, routes[1:])]
        assert all(value.denominator == 1 for value in squared)
        floors = [isqrt(int(value)) for value in squared]
        ceils = [value + int(value**2 < squared[i]) for i, value in enumerate(floors)]
        minima[job['id']] = {'squared_leg_lengths': list(map(int, squared)), 'rounded_leg_durations': ceils,
                            'pickup_and_delivery_services': 4, 'load_and_service_bound': sum(ceils) + 4}
        continuous.append(sum(sqrt(value) for value in squared) + 4)
    first = min(job['release'] for job in instance['jobs'])
    return {'per_job': minima, 'release': first, 'integer_lower_bound': first + sum(
        row['load_and_service_bound'] for row in minima.values()), 'continuous_lower_bound': first + sum(continuous)}


def main():
    variants = {'one': 'spatial_bundle.json', 'two': 'spatial_bundle.json', 'reactive': 'perturbation_bundle.json'}
    raw = {case: load(case, filename) for case, filename in variants.items()}
    first, second = (raw[case][0]['instance'] for case in ('one', 'two'))
    assert first == raw['reactive'][0]['instance']
    assert {k: v for k, v in first.items() if k != 'vehicles'} == {k: v for k, v in second.items() if k != 'vehicles'}
    assert first['vehicles'] == second['vehicles'][:1] and len(second['vehicles']) == 2
    a, b = second['vehicles']
    assert a['profile'] == b['profile'] and a['compatible_load_classes'] == b['compatible_load_classes']
    results = {case: audit_events(bundle) | {'bundle_sha256': digest} for case, (bundle, digest) in raw.items()}
    bound = one_vehicle_bound(first)
    assert results['two']['makespan'] < bound['continuous_lower_bound'] < bound['integer_lower_bound']
    assert results['one']['access'] == [9, 12] and results['one']['pickup'] == [12, 13]
    assert results['reactive']['access'] == [12, 15] and results['reactive']['pickup'] == [15, 16]
    assert results['reactive']['occupied_source_or_arm_during_post_release_access'] == []
    report = {'verdict': 'pass', 'paired_instance_difference': 'one additional compatible Alvik at the already existing park1',
              'bound_scope': 'physical distance/speed before rotation, empty trips, buffers and contention',
              'one_vehicle_bounds': bound, 'results': results}
    path = Path(__file__).with_name('evidence.json')
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
