"""Try earlier empty approaches and direct accesses, keeping required returns."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_events, portfolio_routes
from fms.routing.parallel_collision_cache import CollisionCache
from fms.routing.parallel_routes import _link
from fms.routing.parallel_timing import shifted
from fms.simulation.spacetime_replay import verify_bundle

from measure_pickups import analyse


def rating(measured):
    return (measured['makespan'], measured['movement'],
            measured['arm_ready_but_assigned_amr_unavailable_ticks'], measured['amr_staged_dwell_ticks'])


def access_leg(plan, pickup):
    current = next(row for row in plan['vehicle_timeline'] if row['action_id'] == pickup['action_id'])
    preceding = [row for row in plan['vehicle_timeline']
                 if row['vehicle_id'] == pickup['vehicle'] and row['type'] != 'WAIT'
                 and row['id'] != current['id'] and row['end'] <= current['start']]
    if not preceding:
        return None, 0
    preceding.sort(key=lambda row: (row['start'], row['end']))
    leg = preceding[-1]
    if leg['type'] != 'EMPTY_MOVE' or leg['end'] <= leg['start'] or leg['destination'] != current['origin']:
        return None, 0
    prior_end = preceding[-2]['end'] if len(preceding) >= 2 else 0
    return leg, leg['start'] - prior_end


def prepare_departure_before_loading(instance, raw, pickup):
    """Move a required dock turn into an empty approach with available slack."""
    dock = next(dock for dock in instance.docks if dock.id == pickup['dock'])
    if dock.yaw is not None:
        return None
    leg, slack = access_leg(raw, pickup)
    if leg is None:
        return None
    move = next(row for row in raw['actions'] if row['mission_id'] == pickup['mission'] and row['type'] == 'MOVE')
    path = sorted((s for s in raw['trajectories'] if s['action_id'] == move['id']),
                  key=lambda s: (s['start'], s['end']))
    service = [s for s in raw['trajectories'] if s['action_id'] == pickup['action_id']]
    if len(path) < 2 or path[0]['type'] != 'TURN' or len(service) != 1:
        return None
    first = path[0]
    angle = first['end_yaw']
    turn_duration = int(first['end'] - first['start'])
    if turn_duration <= 0 or turn_duration > slack or first['start'] != move['start']:
        return None
    original_inbound = sorted((s for s in raw['trajectories'] if s['action_id'] == _link(leg)),
                              key=lambda s: (s['start'], s['end']))
    if (not original_inbound or first['start_position'] != original_inbound[-1]['end_position']
            or first['start_yaw'] != original_inbound[-1]['end_yaw']):
        return None
    trajectory = [s for s in raw['trajectories']
                  if s['action_id'] not in {_link(leg), move['id'], pickup['action_id']}]
    trajectory.extend(shifted(s, -turn_duration) for s in original_inbound)
    trajectory.append({**first, 'start': leg['end']-turn_duration, 'end': leg['end'], 'loaded': False,
                       'action_id': _link(leg), 'job_id': original_inbound[-1]['job_id']})
    trajectory.append({**service[0], 'start_yaw': angle, 'end_yaw': angle})
    trajectory.extend(shifted(s, -turn_duration) for s in path[1:])
    events = [
        {**row, 'start': row['start']-turn_duration} if row['id'] == leg['id']
        else {**row, 'end': row['end']-turn_duration} if row['action_id'] == move['id'] else row
        for row in raw['vehicle_timeline']
    ]
    actions = [{**row, 'end': row['end']-turn_duration} if row['id'] == move['id'] else row
               for row in raw['actions']]
    return portfolio_routes._with_waits(
        instance, {**raw, 'actions': actions, 'vehicle_timeline': events, 'trajectories': trajectory}
    )


def attempt(path, output, limit):
    source = path.read_bytes()
    best = json.loads(source)
    original = analyse(best)
    current = original
    instance = Instance.model_validate(best['instance'])
    code = snapshot(Path.cwd())
    search = parallel._Search(instance, code, limit, None)
    deadline = search.deadline
    graph_cache = {}
    collision_cache = CollisionCache()
    evidence = []
    movements = Counter()
    output.mkdir(parents=True)

    def submit(data, technique, **context):
        nonlocal best, current
        if data is None or monotonic() >= deadline:
            return
        plan = search.to_plan(data)
        outcome = verify_bundle(instance, plan)
        row = {**context, 'technique': technique, 'makespan': plan.objective,
               'movement': plan.movement_objective, 'validation': outcome['report']['status'],
               'elapsed_seconds': search.elapsed()}
        if not outcome['report']['executable']:
            row['diagnostic_codes'] = sorted({d['code'] for d in outcome['report']['diagnostics']})
        else:
            bundle = {'instance': instance.model_dump(), **outcome}
            measured = analyse(bundle)
            score = rating(measured)
            row['score'] = score
            if score < rating(current):
                current, best = measured, bundle
                row['accepted'] = True
                atomic_json(output/'incumbent.json', best)
        evidence.append(row)
        atomic_json(output/'attempts.json', evidence)

    def repair(raw, technique, seconds, **context):
        if monotonic() >= deadline:
            return
        data, status = parallel_events.repair_mission_pattern(
            instance, raw, min(deadline, monotonic()+seconds), root=Path.cwd(),
            max_objective=current['makespan'], collision_cache=collision_cache, max_shift=10,
        )
        evidence.append({**context, 'technique': technique, 'repair': status})
        submit(data, technique, **context)

    for iteration in range(3):
        if monotonic() >= deadline:
            break
        before = rating(current)
        for pickup in current['pickups']:
            if monotonic() >= deadline:
                break
            raw = best['plan']
            ready_to_depart = prepare_departure_before_loading(instance, raw, pickup)
            if ready_to_depart is not None:
                context = dict(iteration=iteration, job=pickup['job'], mission=pickup['mission'])
                submit(ready_to_depart, 'prepare_heading_before_pickup', **context)
                repair(ready_to_depart, 'prepare_heading_and_retime', 3, **context)
                raw = best['plan']
            leg, slack = access_leg(raw, pickup)
            if leg is None or not slack or pickup['production_ready'] >= pickup['pickup']:
                continue
            for advance in sorted({min(3, slack), min(8, slack), 1}):
                until = min(deadline, monotonic()+0.9)
                paths = portfolio_routes.alternate_leg(
                    instance, raw, leg, until, graph_cache, movements, compact=True, delay=-advance,
                )
                for data in paths:
                    moved = next(r for r in data['vehicle_timeline'] if r['id'] == leg['id'])
                    if moved['end'] >= leg['end']:
                        continue
                    context = dict(iteration=iteration, job=pickup['job'], old_arrival=leg['end'],
                                   new_arrival=moved['end'], access=leg['id'])
                    submit(data, 'early_empty_approach', **context)
                    repair(data, 'early_approach_retimed', 3, **context)
        # Use the existing reservation-aware direct link for any intermediate parking.
        raw = best['plan']
        for stop in portfolio_routes.intermediate_parking(raw):
            data = portfolio_routes.bypass_parking(instance, raw, stop, graph_cache,
                                                   min(deadline, monotonic()+0.8), movements)
            submit(data, 'bypass_intermediate_parking', iteration=iteration)
            if data is not None:
                repair(data, 'direct_link_retimed', 3, iteration=iteration)
        # A viable approach is useful only if the associated queue can move.
        for pickup in sorted(current['pickups'], key=lambda item: (
                item['production_ready'] - item['pickup'], item['action_id'])):
            if monotonic() >= deadline or pickup['production_ready'] >= pickup['pickup']:
                continue
            for advance in (1, 2, 4):
                data, _ = portfolio_routes.advance_job(instance, best['plan'], pickup['job'], advance,
                                                       from_tick=pickup['pickup'])
                submit(data, 'advance_pickup_suffix', iteration=iteration, job=pickup['job'], advance=advance)
        repair(best['plan'], 'coordinate_queue', 5, iteration=iteration)
        if rating(current) == before:
            break

    atomic_json(output/'bundle.json', best)
    atomic_json(output/'attempts.json', evidence)
    atomic_json(output/'result.json', dict(input=str(path.resolve()), input_sha256=sha256(source).hexdigest(),
                code_snapshot=code, original=original, best=current, original_score=rating(original),
                best_score=rating(current), routing_attempts=dict(movements)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=24)
    args = parser.parse_args()
    attempt(args.bundle, args.out, args.seconds)
