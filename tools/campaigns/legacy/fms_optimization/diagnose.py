"""Replay incumbent archives and describe scheduled constraints and search telemetry."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from fms.domain.schemas import Instance
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest


def clock(rows, fields):
    return sum(next((row[k] for k in fields if isinstance(row.get(k), (int, float))), 0.0)
               for row in rows)


def attempts(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['stage']].append(row)
    return {
        stage: {
            'observations': len(entries),
            'recorded_status': dict(Counter(str(row.get('status')) for row in entries)),
            'replay': dict(Counter(str(row.get('validation')) for row in entries)),
            'retained': sum(row.get('retained', False) for row in entries),
            'build_seconds': clock(entries, ('build_seconds',)),
            'solver_seconds': clock(entries, ('solver_seconds',)),
            'route_seconds': clock(entries, ('route_seconds', 'routing_seconds')),
            'validation_seconds': clock(entries, ('validation_seconds',)),
            'product_nested': [attempts(row['search_attempts']) for row in entries if row.get('search_attempts')],
            'diagnostics': [row['reason'] for row in entries if isinstance(row.get('reason'), str)],
        }
        for stage, entries in sorted(grouped.items())
    }


def row_summary(row):
    return {key: row.get(key) for key in
            ('id', 'type', 'job_id', 'mission_id', 'vehicle_id', 'start', 'end', 'origin', 'destination')}


def analyse(path):
    bundle = json.loads(path.read_text())
    instance = Instance.model_validate(bundle['instance'])
    plan = bundle['plan']
    start = perf_counter()
    rebuilt = verify_bundle(instance, plan)
    attest_seconds = perf_counter() - start
    assert rebuilt['report']['executable'], path
    assert rebuilt['trace'] == bundle['trace'], path
    assert rebuilt['trajectories'] == bundle['trajectories'], path
    actions = plan['actions']
    deliveries = sorted((row for row in actions if row['type'] == 'D_sink'),
                        key=lambda row: (row['end'], row['job_id']))
    finishes = []
    reservations = [r for r in plan['resource_reservations'] if r['end'] > r['start']]
    for delivery in deliveries:
        job, vehicle = delivery['job_id'], delivery['vehicle_id']
        chain = sorted((row for row in actions if row['job_id'] == job), key=lambda row: (row['start'], row['end']))
        gaps = [dict(after=left['id'], before=right['id'], start=left['end'], end=right['start'],
                     resources=right['resources'],
                     overlapping_reservations=[
                         r for r in reservations if r.get('job_id') != job
                         and any((r['kind'], r['resource_id']) == (s['kind'], s['id']) for s in right['resources'])
                         and max(r['start'], left['end']) < min(r['end'], right['start'])
                     ])
                for left, right in zip(chain, chain[1:]) if left['end'] < right['start']]
        pickup = chain[0]
        first_vehicle = pickup['vehicle_id']
        pre_pickup = sorted((row for row in plan['vehicle_timeline']
                             if row['vehicle_id'] == first_vehicle and row['end'] <= pickup['start']),
                            key=lambda row: (row['start'], row['end']))
        finishes.append(dict(job=job, pickup=pickup['start'], sink=delivery['end'], final_vehicle=vehicle,
                             chain=[row_summary(row) for row in chain], waits=gaps,
                             prior_vehicle_events=[row_summary(row) for row in pre_pickup[-8:]]))
    moves = Counter()
    wait = Counter()
    max_end = 0
    for segment in bundle['trajectories']['segments']:
        kind = segment['type']
        duration = segment['end'] - segment['start']
        if kind in {'MOVE', 'EMPTY_MOVE', 'TURN'}:
            moves['loaded' if segment['loaded'] else 'empty'] += duration
        if kind != 'WAIT':
            max_end = max(max_end, segment['end'])
    for segment in bundle['trajectories']['segments']:
        if segment['type'] == 'WAIT':
            wait[segment['vehicle_id']] += max(0, min(max_end, segment['end']) - segment['start'])
    metadata = plan['metadata']
    occupancy = Counter()
    for row in reservations:
        start, end = row['start'], min(row['end'], plan['objective'])
        occupancy[row['kind'] + ':' + row['resource_id']] += max(0, end - start)
    operation_alternatives = [len(op.alternatives) for job in instance.jobs for op in job.operations]
    return dict(bundle=str(path), bundle_sha256=sha256(path.read_bytes()).hexdigest(),
                plan_hash=digest(plan), trace_hash=digest(bundle['trace']),
                exact_replay_match=True, replay_seconds=attest_seconds,
                objective=[plan['objective'], plan['movement_objective']],
                time_unit=instance.time_unit.model_dump(), horizon=instance.horizon,
                operational_end=max(max_end, plan['objective']), final_jobs=finishes,
                moving_ticks=dict(moves), vehicle_wait_ticks_until_operational_end=dict(wait),
                resource_occupation_ticks_until_makespan=dict(occupancy),
                operations_by_number_of_alternatives=dict(Counter(operation_alternatives)),
                plan_seconds=plan['runtime'], model_construction_seconds=plan['build_runtime'],
                solver_seconds=metadata.get('cp_seconds'), search=attempts(metadata.get('search_attempts', [])),
                progress=metadata.get('incumbent_history', []))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('bundles', nargs='+', type=Path)
    args = parser.parse_args()
    atomic_json(args.out, {path.parent.name: analyse(path) for path in args.bundles})


if __name__ == '__main__':
    main()
