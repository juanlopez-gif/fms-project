"""Measure pickup waits in linked, executable Alvik bundles."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance
from fms.domain.units import ticks
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import reproduce_executable_bundle


def merge(intervals):
    unions = []
    for start, end in sorted(intervals):
        if unions and start <= unions[-1][1]:
            unions[-1][1] = max(end, unions[-1][1])
        else:
            unions.append([start, end])
    return unions


def duration(intervals):
    return sum(end - start for start, end in intervals)


def dock_wait_begin(timeline, pickup, dock):
    """Find the uninterrupted empty dwell immediately before the pickup."""
    at = pickup['start']
    for row in reversed(timeline):
        if row['end'] > pickup['start'] or row['start'] == row['end']:
            continue
        if (row['end'] != at or row['type'] != 'WAIT' or row['loaded']
                or row['origin'] != {'kind': 'dock', 'id': dock}):
            break
        at = row['start']
    return at


def analyse(bundle):
    """Use actual arm events, dock reservations, and the assigned AMR timeline."""
    regenerated = reproduce_executable_bundle(bundle)
    instance = Instance.model_validate(bundle['instance'])
    plan, trace = regenerated['plan'], regenerated['trace']
    unit = instance.time_unit.seconds_per_tick
    actions = [event['action'] for event in trace['events'] if event['type'] == 'START']
    unload = {(row['job_id'], row['operation_id']): row['end']
              for row in actions if row['type'] == 'U'}
    releases = {job.id: ticks(job.release, unit) for job in instance.jobs}
    arm_capacity = {arm.id: arm.capacity for arm in instance.arms}
    dock_capacity = {dock.id: dock.capacity for dock in instance.docks}
    service = defaultdict(list)
    for row in actions:
        for resource in row['resources']:
            if resource['kind'] == 'arm':
                service[resource['id']].append(row)
    berth = defaultdict(list)
    for row in plan['vehicle_reservations']:
        if row['kind'] == 'dock':
            berth[row['resource_id']].append(row)
    fleet = defaultdict(list)
    for row in plan['vehicle_timeline']:
        fleet[row['vehicle_id']].append(row)
    for rows in fleet.values():
        rows.sort(key=lambda row: (row['start'], row['end']))

    pickups = []
    totals = defaultdict(list)
    for pickup in sorted((row for row in actions if row['type'] in {'C', 'C_source'}),
                         key=lambda row: (row['start'], row['id'])):
        ready = (releases[pickup['job_id']] if pickup['type'] == 'C_source'
                 else unload[pickup['job_id'], pickup['operation_id']])
        assigned = {row['kind']: row['id'] for row in pickup['resources']}
        arm, dock, vehicle = (assigned[kind] for kind in ('arm', 'dock', 'vehicle'))
        start = pickup['start']
        staged = dock_wait_begin(fleet[vehicle], pickup, dock)
        others = [row for row in berth[dock] if row['vehicle_id'] != vehicle]
        fragments = defaultdict(list)
        left = min(ready, staged)
        boundaries = {left, ready, staged, start}
        for row in (*service[arm], *others, *fleet[vehicle]):
            boundaries.update(t for t in (row['start'], row['end']) if left < t < start)
        boundaries = sorted(boundaries)
        for t, end in zip(boundaries, boundaries[1:]):
            if t == end or t >= start:
                continue
            arm_busy = sum(row['start'] <= t < row['end'] for row in service[arm]) >= arm_capacity[arm]
            dock_busy = sum(row['demand'] for row in others if row['start'] <= t < row['end']) >= dock_capacity[dock]
            current = next(row for row in fleet[vehicle] if row['start'] <= t < row['end'])
            interval = (t, end)
            if t >= ready:
                if arm_busy:
                    cause = 'assigned_arm_in_service'
                elif dock_busy:
                    cause = 'assigned_dock_full'
                elif t < staged:
                    cause = 'amr_on_another_activity'
                    if current['type'] == 'EMPTY_MOVE':
                        cause = ('amr_approaching' if current['mission_id'] == pickup['mission_id']
                                 else 'amr_moving_empty_for_another_activity')
                    elif current['type'] == 'WAIT':
                        cause = 'amr_holding_other_cargo' if current['loaded'] else 'amr_waiting_elsewhere'
                    totals[arm].append(interval)
                else:
                    cause = 'all_observed_pickup_inputs_ready'
                fragments[cause].append(interval)
            if t >= staged:
                cause = ('piece_not_ready' if t < ready else
                         'arm_in_service' if arm_busy else
                         'all_observed_pickup_inputs_ready')
                fragments[f'amr_wait__{cause}'].append(interval)

        assert ready <= start and staged <= start
        merged = {key: merge(values) for key, values in fragments.items()}
        assert sum(duration(values) for key, values in merged.items()
                   if not key.startswith('amr_wait__')) == start - ready
        assert sum(duration(values) for key, values in merged.items()
                   if key.startswith('amr_wait__')) == start - staged
        pickups.append(dict(job=pickup['job_id'], action_id=pickup['id'], mission=pickup['mission_id'],
                            arm=arm, dock=dock, vehicle=vehicle, production_ready=ready,
                            empty_dwell_begin=staged, pickup=start, intervals=merged,
                            category_ticks={key: duration(values) for key, values in merged.items()}))

    by_arm = {arm: merge(totals[arm]) for arm in arm_capacity}
    return dict(instance_hash=instance.content_hash(), plan_hash=regenerated['report']['plan_hash'],
                trace_hash=regenerated['report']['trace_hash'], makespan=plan['objective'],
                movement=plan['movement_objective'], seconds_per_tick=unit,
                arm_ready_but_assigned_amr_unavailable_intervals=by_arm,
                arm_ready_but_assigned_amr_unavailable_ticks=sum(map(duration, by_arm.values())),
                amr_staged_dwell_ticks=sum(row['pickup'] - row['empty_dwell_begin'] for row in pickups),
                pickups=pickups)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--bundle', nargs=2, action='append', required=True, metavar=('CASE', 'PATH'))
    args = parser.parse_args()
    cases = {}
    for case, path in args.bundle:
        payload = Path(path).read_bytes()
        evidence = analyse(json.loads(payload))
        cases[case] = dict(bundle=str(Path(path).resolve()), sha256=sha256(payload).hexdigest(), **evidence)
    atomic_json(args.output, dict(cases=cases))
