"""Compare three fixed-template Cell counterfactuals before a production edit."""

import argparse
from itertools import combinations
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_events, parallel_missions
from fms.routing.mission_patterns import MissionPatterns
from fms.simulation.spacetime_replay import verify_bundle


def swap_jobs(pattern, patterns, left, right):
    replaced = {left: right, right: left}
    cursors = dict.fromkeys(replaced, 0)
    chains = []
    last_seen = {}
    for vehicle, missions in enumerate(pattern):
        chain = []
        for mission in missions:
            job = patterns.missions[mission].job
            if job not in replaced:
                chain.append(mission)
                continue
            if (job in last_seen and last_seen[job] != vehicle):
                return None  # Substitution is defined on uninterrupted job ownership.
            last_seen[job] = vehicle
            if cursors[job] == 0:
                chain.extend(patterns.chains[replaced[job]])
            cursors[job] += 1
        chains.append(tuple(chain))
    return tuple(chains)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--seconds', type=float, default=75)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    bundle = json.loads(args.bundle.read_text())
    instance = Instance.model_validate(bundle['instance'])
    plan = SpatialSolution.model_validate(bundle['plan'])
    code = snapshot(Path.cwd())
    search = parallel._Search(instance, code, args.seconds, None)
    search.root = Path.cwd()
    assert search.evaluate(plan, 'checkpoint_reference', {})
    raw = plan.model_dump(mode='json')
    patterns = MissionPatterns(instance, raw['actions'])
    order = patterns.from_plan(plan)
    jobs = [job.id for job in instance.jobs]
    routes = parallel_missions._RouteTemplates(instance)
    outcomes = []

    def inspect(stage, template, seconds, job_pair=None):
        limit = min(search.deadline, monotonic() + seconds)
        ceiling = search.incumbent.objective
        data, status = parallel_events.repair_mission_pattern(
            instance, template, limit, root=search.root, max_objective=ceiling,
        )
        record = dict(stage=stage, job_pair=job_pair, ceiling=ceiling, **{k: v for k, v in status.items() if k != 'stage'})
        if data is not None:
            candidate = search.to_plan(data)
            valid = search.evaluate(candidate, stage, status, validate_for_repair=True)
            record.update(objective=candidate.objective, movement=candidate.movement_objective, executable=valid)
            if search.incumbent is candidate:
                atomic_json(args.out / 'incumbent.json', candidate.model_dump(mode='json'))
        outcomes.append(record)
        atomic_json(args.out / 'attempts.json', outcomes)

    inspect('retime_all_keep_routes', raw, 15)
    if search.available():
        base = parallel_missions._itinerary(patterns, order, raw['actions'], raw['assignments'], routes, search.deadline)
        inspect('retime_all_rebuild_routes', base, 15)
    candidates = {}
    for left, right in combinations(jobs, 2):
        swapped = swap_jobs(order, patterns, left, right)
        if swapped is not None and swapped != order:
            score = patterns.estimate(swapped)
            if score is not None:
                candidates[swapped] = (score, (left, right))
    latest = max((a for a in plan.actions if a.type == 'D_sink'), key=lambda a: a.end).job_id
    ranked = sorted(candidates.items(), key=lambda x: (latest not in x[1][1], x[1]))
    for swapped, (_, pair) in ranked:
        if not search.available():
            break
        limit = min(search.deadline, monotonic() + 5)
        try:
            template = parallel_missions._itinerary(patterns, swapped, raw['actions'], raw['assignments'], routes, limit)
        except parallel_missions._RouteUnavailable as exc:
            outcomes.append(dict(stage='swap_whole_jobs', job_pair=pair, status=exc.status, route_failure=exc.evidence))
            continue
        inspect('swap_whole_jobs', template, max(0.0, limit - monotonic()), pair)
    final = search.finish('LOCAL_COUNTERFACTUAL')
    final_bundle = dict(instance=instance.model_dump(), **verify_bundle(instance, final))
    assert final_bundle['report']['executable']
    atomic_json(args.out / 'bundle.json', final_bundle)
    atomic_json(args.out / 'attempts.json', outcomes)
    atomic_json(args.out / 'result.json', dict(objective=[final.objective, final.movement_objective],
                                              observations=len(outcomes), progress=search.history))


if __name__ == '__main__':
    main()
