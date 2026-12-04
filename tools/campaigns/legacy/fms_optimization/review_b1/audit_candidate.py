"""Challenge the candidate's warm checkpoint gate and geometric cache."""

from copy import deepcopy
import json
from random import Random
from time import monotonic
from types import SimpleNamespace
from pathlib import Path

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.routing.parallel_collision_cache import CollisionCache
from fms.routing.portfolio import solve
from fms.simulation.spacetime_replay import verify_bundle

from audit_plans import f, nearest_squared, point_at, sub
from export_cases import PHASE, REVIEW, EXPECTED_SNAPSHOT, read


def trial_gate(file):
    bundle = read(file)
    instance = Instance.model_validate(bundle['instance'])
    old = bundle['plan']
    retained, events = [], []
    warm = solve(instance, root=Path.cwd(), max_seconds=0, warm_start=old,
                 on_incumbent=retained.append, progress=events.append)
    assert not warm.solver_invoked and warm.status == 'FEASIBLE'
    assert (warm.objective,warm.movement_objective)==(old['objective'],old['movement_objective'])
    assert len(retained)==1 and len(events)==1
    assert warm.model_dump(mode='json')['trajectories']==old['trajectories']
    assert warm.model_dump(mode='json')['actions']==old['actions']
    assert verify_bundle(instance, warm)['report']['executable']
    # Keep provenance and scores fixed but splice away from the next pose.
    bad = deepcopy(old)
    corrupted = next(row for row in bad['trajectories'] if row['type']=='MOVE')
    corrupted['end_position'][0] += 0.25
    rejects = []
    for value, label in [(bad,'malformed_geometry'),
                         ({**old, 'movement_objective':old['movement_objective']-1},'forged_movement'),
                         ({**old, 'instance_hash':'1'*64},'other_instance')]:
        event_log = []
        try:
            solve(instance, root=Path.cwd(), max_seconds=0, warm_start=value, on_incumbent=event_log.append)
        except ValueError as error:
            assert not event_log
            rejects.append({'case':label,'diagnostic':str(error)})
        else:
            raise AssertionError(label)
    return dict(kept=[warm.objective,warm.movement_objective], event=events[0],
                emitted_plans=len(retained), rejects=rejects)


def oracle(left, right, threshold, first, last):
    answer = set()
    for shift in range(first,last+1):
        for a in left:
            for b0 in right:
                b = dict(b0,start=b0['start']+shift,end=b0['end']+shift)
                lo, hi = max(a['start'],b['start']),min(a['end'],b['end'])
                if lo <= hi:
                    squared, _ = nearest_squared(sub(point_at(a,f(lo)),point_at(b,f(lo))),
                                                 sub(point_at(a,f(hi)),point_at(b,f(hi))))
                    if squared <= f(threshold)**2:
                        answer.add(shift)
    return answer


def segment(start,end,a,b):
    return dict(start=start,end=end,start_position=a,end_position=b)


def trial_cache():
    cache = CollisionCache(max_entries=1000)
    rng = Random(1601)
    checked = 0
    # Moving disks cross between samples, touch at a closed endpoint,
    # move against a stationary disk, and exceed the duration cache limit.
    cores = [
        ([segment(0,1,(0,0),(2,0))], [segment(0,1,(1,-1),(1,1))], .45),
        ([segment(0,2,(0,0),(2,0))], [segment(2,3,(2,.5),(1,.5))], .5),
        ([segment(1,5,(0,0),(2,0))], [segment(0,75,(1,.25),(1,.25))], .5),
        ([segment(0,150,(0,0),(2,0))], [segment(0,7,(0,2),(2,0))], .75),
        ([segment(0.25,0.75,(0,0),(2,0))], [segment(0.25,1.75,(0,2),(2,0))], 1.25),
    ]
    deadline = monotonic()+5
    for n in range(110):
        left0,right0,t = cores[n % len(cores)]
        a, b = rng.randrange(0,90), rng.randrange(0,90)
        left = [dict(row,start=row['start']+a,end=row['end']+a) for row in left0]
        right = [dict(row,start=row['start']+b,end=row['end']+b) for row in right0]
        first,last = a-b-4-n%7,a-b+4+n%7
        got = cache.forbidden_differences(SimpleNamespace(segments=left),SimpleNamespace(segments=right),
                                          t,first,last,deadline)
        want = oracle(left,right,t,first,last)
        assert got==want,(n,got,want)
        checked+=1
    stats = cache.statistics()
    assert stats['segment_pairs']['hits']>0 and stats['legacy_pairs']>0
    return dict(trials=checked, rational_oracle_matches=checked, stats=stats)


def main():
    assert snapshot(Path.cwd()) == EXPECTED_SNAPSHOT
    result = {
        'snapshot': EXPECTED_SNAPSHOT,
        'controls': {
            'cell': trial_gate(PHASE/'evidence/operational_v3_cell_cold/bundle.json'),
            'expanded': trial_gate(PHASE/'evidence/operational_v4_expanded_warm/bundle.json'),
            'cache': trial_cache()
        },
    }
    (REVIEW/'candidate_challenges.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__=='__main__':
    main()
