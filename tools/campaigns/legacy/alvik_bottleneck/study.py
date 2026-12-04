"""Build the capacity comparison and measure the first loading appointment."""

import argparse
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.domain.units import ticks, travel_ticks
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle


def add_vehicle(instance):
    raw = instance.model_dump()
    assert len(raw['vehicles']) == 1
    parking = next(slot for slot in instance.parking_slots if slot.id == 'park1')
    vehicle = deepcopy(raw['vehicles'][0])
    vehicle.update(id='Alvik1', initial_position=parking.position,
                   initial_location_ref={'kind': 'parking', 'id': parking.id}, terminal_parking_id=parking.id)
    raw['vehicles'].append(vehicle)
    return Instance.model_validate(raw)


def capacity_floor(instance):
    vehicle, = instance.vehicles
    unit = instance.time_unit.seconds_per_tick
    machines = {machine.id: machine for machine in instance.machines}
    docks = {dock.id: dock.position for dock in instance.docks}
    source, sink = (docks[key] for key in (instance.layout.source_dock_id, instance.layout.sink_dock_id))
    shortest_service = min(ticks(arm.service_duration, unit) for arm in instance.arms)
    first_release = min(ticks(job.release, unit) for job in instance.jobs)
    rows = {}
    for job in instance.jobs:
        operation, = job.operations
        mode, = operation.alternatives
        dock = docks[machines[mode.machine_id].dock]
        first = travel_ticks(source, dock, vehicle.profile.speed, unit)
        second = travel_ticks(dock, sink, vehicle.profile.speed, unit)
        rows[job.id] = dict(loaded_inbound=first, loaded_outbound=second, four_services=4 * shortest_service,
                            nonoverlapping_ticks=first + second + 4 * shortest_service)
    return dict(first_release=first_release, per_job=rows,
                makespan_lower_bound=first_release + sum(row['nonoverlapping_ticks'] for row in rows.values()))


def activity(bundle, instance):
    report = verify_bundle(instance, bundle['plan'])['report']
    assert report['executable'] and bundle['report']['executable']
    assert Instance.model_validate(bundle['instance']).content_hash() == instance.content_hash()
    trace = bundle['trace']
    assert trace['status'] == 'COMPLETED'
    events = [event['action'] for event in trace['events'] if event['type'] == 'START']
    makespan = max(row['end'] for row in events if row['type'] == 'D_sink')
    first = min((row for row in events if row['type'] == 'C_source'), key=lambda row: row['start'])
    source, = [resource['id'] for resource in first['resources'] if resource['kind'] == 'dock']
    arm, = [resource['id'] for resource in first['resources'] if resource['kind'] == 'arm']
    assert not any(row['start'] < first['start'] and any(
        r['id'] in (source, arm) for r in row['resources']) for row in events if row['type'] != 'EMPTY_MOVE')
    release = ticks(next(job.release for job in instance.jobs if job.id == first['job_id']),
                    instance.time_unit.seconds_per_tick)
    access = max((row for row in events if row['type'] == 'EMPTY_MOVE' and row['destination']['id'] == source
                  and row['vehicle_id'] == first['vehicle_id'] and row['end'] <= first['start']),
                 key=lambda row: row['end'])
    active = defaultdict(float)
    for segment in bundle['trajectories']['segments']:
        if segment['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN', 'SERVICE'}:
            active[segment['vehicle_id']] += max(0, min(segment['end'], makespan) - segment['start'])
    occupied = defaultdict(int)
    for row in events:
        for resource in row['resources']:
            if (resource['kind'] == 'machine' and row['type'] == 'PROCESS') or resource['kind'] == 'arm':
                occupied[resource['id']] += row['end'] - row['start']
    unloaded_at = {(row['job_id'], row['operation_id']): row['end'] for row in events if row['type'] == 'U'}
    access_by_mission = defaultdict(list)
    for row in bundle['plan']['vehicle_timeline']:
        if row['type'] == 'EMPTY_MOVE' and row['mission_id'] and row['start'] < row['end']:
            access_by_mission[row['mission_id']].append(row)
    staged_pickups = []
    for pickup in (row for row in events if row['type'] == 'C'):
        ready = unloaded_at[pickup['job_id'], pickup['operation_id']]
        prior = [row for row in access_by_mission[pickup['mission_id']]
                 if row['vehicle_id'] == pickup['vehicle_id'] and row['end'] <= pickup['start']]
        if not prior:
            continue
        arrival = max(prior, key=lambda row: row['end'])
        if arrival['start'] < ready and arrival['end'] <= ready:
            staged_pickups.append(dict(job=pickup['job_id'], vehicle=pickup['vehicle_id'], ready=ready,
                                       departure=arrival['start'], arrival=arrival['end'], pickup=pickup['start']))
    return dict(replay_validated=True, makespan=makespan, movement=bundle['plan']['movement_objective'],
                production_window=[0, makespan], vehicle_active_ticks=dict(active), machine_or_arm_work_ticks=dict(occupied),
                trace_hash=bundle['report']['trace_hash'], plan_hash=bundle['report']['plan_hash'], staged_pickups=staged_pickups,
                first_loading=dict(job=first['job_id'], vehicle=first['vehicle_id'], arm=arm,
                                   departure=access['start'], arrival=access['end'], release=release,
                                   loading=[first['start'], first['end']],
                                   transport_delay_after_release=max(0, access['end'] - release),
                                   early_dock_wait=first['start'] - access['end']))


def measure(instance, output):
    two = load_instance(output / 'two_alvik.json')
    assert two.content_hash() == add_vehicle(instance).content_hash()
    cases = {'one': (instance, 'spatial_bundle.json'), 'two': (two, 'spatial_bundle.json'),
             'reactive': (instance, 'perturbation_bundle.json')}
    evidence = {}
    for case, (variant, name) in cases.items():
        path = output / case / name
        blob = path.read_bytes()
        evidence[case] = activity(json.loads(blob), variant)
        evidence[case]['bundle_sha256'] = sha256(blob).hexdigest()
    floor = capacity_floor(instance)
    assert evidence['two']['makespan'] < floor['makespan_lower_bound'] <= evidence['one']['makespan']
    one, reactive = (evidence[key]['first_loading'] for key in ('one', 'reactive'))
    assert one['departure'] < one['release'] == one['arrival'] == one['loading'][0]
    assert reactive['departure'] == reactive['release'] < reactive['arrival'] == reactive['loading'][0]
    atomic_json(output / 'measurements.json', dict(cases=evidence, one_vehicle_bound=floor))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'measure'))
    parser.add_argument('instance', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    instance = load_instance(args.instance)
    if args.stage == 'prepare':
        atomic_json(args.output / 'two_alvik.json', add_vehicle(instance).model_dump(mode='json'))
        ledger = args.output / 'solver_budget.json'
        if not ledger.exists():
            atomic_json(ledger, dict(schema_version='1', limit_seconds=30.0, legacy_charge_seconds=0.0,
                                     measured_seconds=0.0, leases={}, denied_calls=0))
    else:
        measure(instance, args.output)


if __name__ == '__main__':
    main()
