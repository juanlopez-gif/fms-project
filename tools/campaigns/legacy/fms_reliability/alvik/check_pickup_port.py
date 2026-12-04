"""Check the product neighborhood against unchanged, independently replayable inputs."""

import argparse
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_events, portfolio_pickups
from fms.routing.parallel_collision_cache import CollisionCache
from fms.simulation.spacetime_replay import verify_bundle

from measure_pickups import analyse


def j0_heading(instance, plan, end):
    return next(((data, info) for data, info in portfolio_pickups.advance_pickup_heading(instance, plan, end)
                 if info['mission_id'] == 'J0/mission/0'), None)


def classify_terminal(report):
    return sorted((terminal['vehicle_id'], terminal['location'], terminal['end'])
                  for terminal in report['plan']['vehicle_terminal_states'])


def score(report):
    return tuple(report['plan'][key] for key in ('objective', 'movement_objective'))


def check(source, output, target, repair):
    saved = json.loads(source.read_text())
    instance = Instance.model_validate(saved['instance'])
    plan = SpatialSolution.model_validate(saved['plan'])
    original = analyse(saved)
    search = parallel._Search(instance, snapshot(Path.cwd()), 15, None)
    assert not list(portfolio_pickups.advance_pickup_heading(instance, plan, monotonic()))
    data, evidence = j0_heading(instance, plan, search.deadline)
    duration = evidence['turn_ticks']
    assert duration == 1 and evidence['approach_start_before'] - evidence['approach_start_after'] == duration

    # Conditions tested as local generation guards. Only the unmodified instance
    # and its actual trajectory are used for complete execution claims below.
    fixed = instance.model_copy(update={'docks': [
        dock.model_copy(update={'yaw': 0.0}) if dock.id == evidence['dock_id'] else dock
        for dock in instance.docks
    ]})
    unavailable = instance.model_copy(update={'vehicles': [
        vehicle.model_copy(update={'availability': evidence['approach_start_before'] *
                                                   instance.time_unit.seconds_per_tick})
        if vehicle.id == evidence['vehicle_id'] else vehicle
        for vehicle in instance.vehicles
    ]})
    assert j0_heading(fixed, plan, search.deadline) is None
    assert j0_heading(unavailable, plan, search.deadline) is None

    vid = evidence['vehicle_id']
    arrival = evidence['arrival_tick']
    turn = next(segment for segment in data['trajectories']
                if segment['type'] == 'TURN' and segment['vehicle_id'] == vid
                and segment['start'] == arrival-duration and segment['end'] == arrival)
    assert not turn['loaded'] and turn['start_position'] == turn['end_position']
    service = next(action for action in data['actions']
                   if action['mission_id'] == evidence['mission_id'] and action['type'] == 'C_source')
    at_service, = (segment for segment in data['trajectories'] if segment['action_id'] == service['id'])
    assert at_service['start_yaw'] == at_service['end_yaw'] == turn['end_yaw']

    candidate = verify_bundle(instance, search.to_plan(data))
    assert candidate['report']['executable'], candidate['report']['diagnostics']
    assert classify_terminal(candidate) == classify_terminal(saved)
    assert score(candidate) == score(saved)

    report = dict(source_snapshot=search.code, source_bundle=str(source.resolve()),
                  baseline=score(saved), direct=score(candidate), heading=evidence,
                  direct_plan_hash=candidate['report']['plan_hash'],
                  direct_trace_hash=candidate['report']['trace_hash'],
                  checked_generation_guards=['expired_deadline', 'fixed_dock_yaw', 'vehicle_availability'],
                  terminal_occupancy_retained=True,
                  baseline_wait=original['arm_ready_but_assigned_amr_unavailable_ticks'])
    if repair:
        decoded, telemetry = parallel_events.repair_mission_pattern(
            instance, data, search.deadline, root=Path.cwd(), max_objective=plan.objective,
            collision_cache=CollisionCache(), max_shift=10,
        )
        assert decoded is not None, telemetry
        repaired = verify_bundle(instance, search.to_plan(decoded))
        assert repaired['report']['executable'], repaired['report']['diagnostics']
        assert classify_terminal(repaired) == classify_terminal(saved)
        assert score(repaired) == (target, plan.movement_objective)
        bundle = {'instance': instance.model_dump(), **repaired}
        checked = analyse(bundle)
        report.update(repaired=score(repaired), repair_telemetry=telemetry,
                      repaired_plan_hash=repaired['report']['plan_hash'],
                      repaired_trace_hash=repaired['report']['trace_hash'],
                      repaired_wait=checked['arm_ready_but_assigned_amr_unavailable_ticks'])
        atomic_json(output / 'bundle.json', bundle)
    atomic_json(output / 'result.json', report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--target', type=int, required=True)
    parser.add_argument('--repair', action='store_true')
    args = parser.parse_args()
    check(args.bundle, args.out, args.target, args.repair)
