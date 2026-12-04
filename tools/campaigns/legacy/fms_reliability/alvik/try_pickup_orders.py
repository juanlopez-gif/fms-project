"""Explore compatible mission reallocations around the observed Alvik queue."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_events, parallel_missions
from fms.routing.mission_patterns import MissionPatterns
from fms.routing.parallel_collision_cache import CollisionCache
from fms.simulation.spacetime_replay import verify_bundle

from measure_pickups import analyse
from try_pickup_access import rating


def experiment(path, out, seconds):
    source = path.read_bytes()
    best = json.loads(source)
    base = current = analyse(best)
    instance = Instance.model_validate(best['instance'])
    code = snapshot(Path.cwd())
    clock = parallel._Search(instance, code, seconds, None)
    routes = parallel_missions._RouteTemplates(instance)
    collision = CollisionCache()
    parts = MissionPatterns(instance, best['plan']['actions'])
    original = parts.from_plan(SpatialSolution.model_validate(best['plan']))
    evidence = []
    considered = {original}
    out.mkdir(parents=True)
    atomic_json(out/'incumbent.json', best)

    def neighbours(parents):
        for seed in parents:
            yield from (move.pattern for move in parts.insertions(seed))

    def ranked(parents):
        candidates = {}
        for plan in neighbours(parents):
            if monotonic() >= clock.deadline:
                break
            if plan in considered or plan in candidates:
                continue
            estimate = parts.estimate(plan)
            if estimate is not None and estimate[0] <= current['makespan']:
                candidates[plan] = estimate
        return [(estimate, plan) for plan, estimate in sorted(candidates.items(), key=lambda p: (p[1], p[0]))]

    def consider(guess, order):
        nonlocal best, current
        considered.add(order)
        raw = best['plan']
        local = min(clock.deadline, monotonic()+2)
        row = dict(order=order, estimate=guess)
        try:
            data = parallel_missions._itinerary(parts, order, raw['actions'], raw['assignments'], routes, local)
        except parallel_missions._RouteUnavailable as exc:
            row.update(status=exc.status, stage='ROUTE')
            return row
        try:
            data, diagnostics = parallel_events.repair_mission_pattern(
                instance, data, local, root=Path.cwd(), max_objective=current['makespan'],
                collision_cache=collision,
            )
        except IndexError as exc:
            if str(exc) != 'absl::container_internal::raw_hash_map<>::at':
                raise
            row.update(status='SOLVER_FAILURE', detail=str(exc))
            return row
        row.update(status=diagnostics['status'], retiming=diagnostics)
        if data is None:
            return row
        candidate = clock.to_plan(data)
        verified = verify_bundle(instance, candidate)
        row.update(score=[candidate.objective, candidate.movement_objective],
                   validation=verified['report']['status'])
        if verified['report']['executable']:
            bundle = {'instance': instance.model_dump(), **verified}
            measured = analyse(bundle)
            row['score'] = rating(measured)
            if rating(measured) < rating(current):
                best, current = bundle, measured
                row['accepted'] = True
                atomic_json(out/'incumbent.json', best)
        return row

    batch = ranked([original])
    for wave in range(2):
        for guess, order in batch[:64]:
            if monotonic() >= clock.deadline:
                break
            evidence.append({**consider(guess, order), 'wave': wave})
            atomic_json(out/'attempts.json', evidence)
        updated = parts.from_plan(SpatialSolution.model_validate(best['plan']))
        batch = ranked([updated, *(order for _, order in batch[:10])])
    atomic_json(out/'bundle.json', best)
    atomic_json(out/'result.json', dict(input=str(path.resolve()), input_sha256=sha256(source).hexdigest(),
                code_snapshot=code, original=base, best=current, original_score=rating(base),
                best_score=rating(current), attempted_orders=len(evidence), route_cache_hits=routes.hits))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=32)
    args = parser.parse_args()
    experiment(args.bundle, args.out, args.seconds)
