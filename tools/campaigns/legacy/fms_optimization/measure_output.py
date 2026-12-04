"""Measure concurrent activity and exact-bound coverage of validated plans."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from fms.domain.schemas import Instance
from fms.orchestration.state import atomic_json
from fms.routing.mission_dock_bounds import exact_closed_dock_witness
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest


def analyse(bundle_file):
    bundle = json.loads(bundle_file.read_text())
    instance = Instance.model_validate(bundle['instance'])
    plan = bundle['plan']
    rebuilt = verify_bundle(instance, plan)
    if (not rebuilt['report']['executable'] or rebuilt['trace'] != bundle['trace']
            or rebuilt['trajectories'] != bundle['trajectories']):
        raise ValueError(f'cannot measure inconsistent evidence: {bundle_file}')
    makespan = plan['objective']
    intervals = []

    def add(category, row, resource, job, action):
        start, end = max(0, row['start']), min(makespan, row['end'])
        if start < end:
            intervals.append((start, end, category, resource, job, action))

    for segment in bundle['trajectories']['segments']:
        cargo = segment['job_id'] if segment['loaded'] else None
        if segment['type'] in {'MOVE', 'EMPTY_MOVE'}:
            add('translation', segment, segment['vehicle_id'], cargo, segment['action_id'])
            add('loaded_translation' if segment['loaded'] else 'empty_translation',
                segment, segment['vehicle_id'], cargo, segment['action_id'])
        elif segment['type'] == 'TURN':
            add('turn', segment, segment['vehicle_id'], cargo, segment['action_id'])
    for action in plan['actions']:
        if action['type'] == 'PROCESS':
            add('processing', action, action['machine_id'], action['job_id'], action['id'])
        for resource in action['resources']:
            if resource['kind'] == 'arm':
                add('handling', action, resource['id'], action['job_id'], action['id'])
                if action['vehicle_id']:
                    add('on_vehicle_service', action, action['vehicle_id'], action['job_id'], action['id'])
    ticks = {0, makespan}
    for start, end, *_ in intervals:
        ticks.update((start, end))
    ticks = sorted(ticks)
    stats = defaultdict(lambda: {'maximum': 0, 'duration_multiple_ticks': 0, 'witness': None})
    cross = {'processing_with_translation_ticks': 0, 'processing_with_handling_ticks': 0}
    for start, end in zip(ticks, ticks[1:]):
        active = defaultdict(list)
        for a, z, category, resource, job, action in intervals:
            if a <= start < z:
                active[category].append([resource, job, action])
        all_jobs = {job for rows in active.values() for _, job, _ in rows if job is not None}
        active['distinct_jobs'] = [[job, job, None] for job in sorted(all_jobs)]
        duration = end-start
        for category, rows in active.items():
            size = len({r[0] for r in rows})
            group = stats[category]
            if size > group['maximum']:
                group.update(maximum=size, witness=dict(interval=[start, end], active=rows))
            if size >= 2:
                group['duration_multiple_ticks'] += duration
        for other in ('translation', 'handling'):
            if active['processing'] and active[other]:
                cross['processing_with_'+other+'_ticks'] += duration
    for group in stats.values():
        group['portion_of_makespan'] = group['duration_multiple_ticks']/makespan if makespan else 0
    horizon = instance.horizon
    operational = max([makespan] + [s['end'] for s in bundle['trajectories']['segments'] if s['type'] != 'WAIT'])
    physical = exact_closed_dock_witness(instance, plan)
    return dict(bundle=str(bundle_file.resolve()), plan_hash=digest(plan), trace_hash=digest(bundle['trace']),
                source_snapshot=plan['code_snapshot'], method=plan['method'], objective=[makespan, plan['movement_objective']],
                exact_closed_dock_scope=physical, horizon=horizon, operational_end=operational,
                seconds_per_tick=instance.time_unit.seconds_per_tick, cross_category=cross,
                concurrent_by_category=dict(stats))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--bundle', action='append', nargs=2, metavar=('LABEL', 'FILE'), required=True)
    arguments = parser.parse_args()
    atomic_json(arguments.out, {name: analyse(Path(path)) for name, path in arguments.bundle})
