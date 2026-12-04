"""Retiming controls for the archived Expanded arm conflict."""

import argparse
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_events
from fms.routing.parallel_collision_cache import CollisionCache
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--grow', action='store_true')
    args = parser.parse_args()
    saved = json.loads(args.bundle.read_text())
    inst = Instance.model_validate(saved['instance'])
    raw = saved['plan']
    search = parallel._Search(inst, snapshot(Path.cwd()), 65, None)
    cache = CollisionCache()
    args.out.mkdir(parents=True)
    attempts, seen = [], set()
    for row in raw['metadata']['search_attempts']:
        candidate = row.get('candidate')
        if not candidate or not search.available():
            continue
        conflicts = [issue for issue in row.get('diagnostics', [])
                     if isinstance(issue, dict) and issue.get('code') == 'ARM_CAPACITY']
        if not conflicts:
            continue
        conflict = conflicts[0]
        arm, tick = conflict['resource_id'], conflict['timestamp']
        touching = [action for action in candidate['actions'] if action['start'] <= tick < action['end']
                    and {'kind': 'arm', 'id': arm} in action['resources']]
        jobs = sorted({action['job_id'] for action in touching})
        identity = (arm, tick, tuple(jobs))
        if len(jobs) < 2 or identity in seen:
            continue
        seen.add(identity)
        variants = [(candidate, 'rejected', 3, jobs), (candidate, 'rejected', 10, jobs),
                    (raw, 'validated', 10, jobs), (raw, 'validated', 20, jobs)]
        if args.grow:
            late = [a['job_id'] for a in sorted(raw['actions'], key=lambda a: -a['end']) if a['type'] == 'D_sink']
            ordered = list(dict.fromkeys([*jobs, *late]))
            variants = [(raw, 'validated', width, ordered[:size])
                        for size in (3, 4, 6, len(ordered)) for width in (10, 20)]
        for template, origin, window, free_jobs in variants:
            if not search.available():
                break
            ceiling = candidate['objective']
            repaired, detail = parallel_events.repair_mission_pattern(
                inst, template, min(search.deadline, monotonic()+6), root=Path.cwd(), jobs=free_jobs,
                max_objective=ceiling, max_shift=window, collision_cache=cache,
            )
            result = dict(arm=arm, tick=tick, actions=[a['id'] for a in touching], jobs=jobs,
                          ceiling=ceiling, template=origin, **detail)
            if repaired is not None:
                plan = search.to_plan(repaired)
                bundle = verify_bundle(inst, plan)
                result.update(executable=bundle['report']['executable'],
                              score=[plan.objective, plan.movement_objective], plan_hash=digest(plan))
                if result['executable']:
                    atomic_json(args.out/f'bundle_{len(attempts)}.json', dict(instance=inst.model_dump(), **bundle))
            attempts.append(result)
            atomic_json(args.out/'attempts.json', attempts)
        if args.grow:
            break
    print(attempts)


if __name__ == '__main__':
    main()
