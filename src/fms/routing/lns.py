"""Large neighbourhood search (LNS) over a validated spatial-portfolio incumbent (P15-T06b).

Each step frees the jobs of one zone of the incumbent plan (a dock queue, a
machine queue, a time window or a vehicle), freezes the times of every other
job and re-solves the mission-order timing model with the incumbent objective
as ceiling. Every candidate goes through ``search.evaluate`` (independent
replay with ``verify_bundle``; only strict lexicographic improvements are
retained). Zone choice depends only on the incumbent, the instance and a
``random.Random`` seeded with ``instance.solver_config.random_seed``; budgets
use the deterministic work clock.
"""
from collections import defaultdict
from random import Random

from fms.routing.work_budget import now

KINDS = ('dock_queue', 'machine_queue', 'time_window', 'vehicle')
QUEUE_LENGTH = 4       # consecutive uses of one dock or machine that form a queue
WINDOW_PARTS = 4       # a time window spans 1/WINDOW_PARTS of the incumbent makespan, half-overlapping
MIN_STEP_SECONDS = 1.0   # floor of one step's work-clock budget
STEP_SHARE = 0.125       # first step budget: this share of the remaining budget


def _resource_queues(actions, kind):
    uses = defaultdict(list)
    for row in actions:
        for resource in row['resources']:
            if resource['kind'] == kind:
                uses[resource['id']].append((row['start'], row['end'], row['job_id']))
    zones = []
    for resource in sorted(uses):
        jobs = [job for _, _, job in sorted(uses[resource])]
        # Collapse consecutive uses of the same job into one queue position.
        order = [job for index, job in enumerate(jobs) if index == 0 or jobs[index-1] != job]
        for begin in range(max(1, len(order)-QUEUE_LENGTH+1)):
            members = sorted(set(order[begin:begin+QUEUE_LENGTH]))
            zones.append((f'{resource}@{begin}', tuple(members)))
    return zones


def _time_windows(actions, makespan):
    width = max(1, makespan // WINDOW_PARTS)
    step = max(1, width // 2)
    zones = []
    for begin in range(0, max(1, makespan), step):
        end = begin + width
        members = sorted({row['job_id'] for row in actions if row['start'] < end and row['end'] > begin})
        if members:
            zones.append((f'[{begin},{end})', tuple(members)))
    return zones


def _vehicles(actions):
    served = defaultdict(set)
    for row in actions:
        if row.get('vehicle_id'):
            served[row['vehicle_id']].add(row['job_id'])
    return [(vehicle, tuple(sorted(served[vehicle]))) for vehicle in sorted(served) if served[vehicle]]


def neighborhoods(plan, rng):
    """Return (kind, zone, jobs) for one incumbent: kinds interleaved, zones shuffled within a kind."""
    raw = plan.model_dump(mode='json')
    actions = raw['actions']
    by_kind = {
        'dock_queue': _resource_queues(actions, 'dock'),
        'machine_queue': _resource_queues(actions, 'machine'),
        'time_window': _time_windows(actions, plan.objective),
        'vehicle': _vehicles(actions),
    }
    queues = []
    for kind in KINDS:
        seen, zones = set(), []
        for zone, jobs in by_kind[kind]:
            # Equal job sets of one kind are one zone (a one-job plan has only the whole plan as zone).
            if jobs not in seen:
                seen.add(jobs)
                zones.append((kind, zone, jobs))
        rng.shuffle(zones)
        queues.append(zones)
    order = []
    while any(queues):
        for zones in queues:
            if zones:
                order.append(zones.pop(0))
    return order


def search(state, cache, repair):
    """Run LNS on ``state`` (a seeded parallel._Search) until the budget or the neighbourhoods run out.

    ``repair`` is portfolio._repair. Stop rule: the deterministic budget is
    spent, or one full pass over the neighbourhoods of the current incumbent
    retains nothing. After each retained improvement the neighbourhoods are
    rebuilt from the new incumbent.
    """
    rng = Random(state.instance.solver_config.random_seed)
    steps = 0
    step = max(MIN_STEP_SECONDS, state.available() * STEP_SHARE)
    while state.available() > 0:
        improved = False
        zones = neighborhoods(state.incumbent, rng)
        for kind, zone, jobs in zones:
            available = state.available()
            if available <= 0:
                break
            local = now() + min(available, step)
            previous, tried = len(state.history), len(state.attempts)
            raw = state.incumbent.model_dump(mode='json')
            evidence = {'neighborhood': kind, 'zone': zone, 'lns_step': steps}
            repair(state, raw, f'lns_{kind}', local, cache, evidence, jobs=list(jobs))
            steps += 1
            if len(state.attempts) > tried and state.attempts[-1].get('status') == 'BUDGET_EXHAUSTED':
                # The model did not fit in its budget: later steps get twice as much.
                step *= 2
            if len(state.history) > previous:
                improved = True
                break
        if not improved and state.available() > 0:
            return 'NEIGHBORHOODS_EXHAUSTED'
    return 'BUDGET_EXHAUSTED'
