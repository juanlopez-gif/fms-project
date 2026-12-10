"""D-04 S2 local repair, part 1 (P13-T07f1): the affected set of a trigger (rules 1 and 2).

``affected_set(plan, trigger, started=...)`` is a pure, deterministic function: it does not modify the
plan or the trigger, its result does not depend on the order of ``started`` and it uses neither the wall
clock nor randomness.

Universe: ``plan['actions']`` (the ``EMPTY_MOVE`` entries of ``vehicle_timeline`` do not enter). Global
order: ``(start, end, id)``. Resources of an action: ``{(r['kind'], r['id']) for r in a['resources']}``.
``started`` = ids already started (completed or in progress): never seeds, never affected, never propagate.

Rule 1 (seeds, each with a lower start bound ``bound``):

- ``MACHINE_UNAVAILABLE`` / ``AMR_UNAVAILABLE`` ``{kind, resource_id, start, end}``: not-started actions
  using ``('machine'|'vehicle', resource_id)`` whose planned start is ``< end`` (strict); ``bound = end``.
- ``DEVIATION`` ``{kind, action_id, estimated_end}``: ``action_id`` must exist and be started (otherwise
  ``ValueError``); seeds = not-started actions sharing a machine or vehicle resource with it whose planned
  start is ``< estimated_end``; ``bound = estimated_end``.
- ``JOB_CANCELLED`` ``{kind, job_id}``: every not-started action of the job; ``bound`` = its planned start.
- ``NEW_JOB``: no seed.
- ``PATH_BLOCKED``: ``NotImplementedError`` (rule 3 and PATH_BLOCKED arrive in P13-T07f2).
- any other kind: ``ValueError``.

Rule 2 (closure, one pass in global order): one sequence per resource ``(kind, id)`` and one per piece
``('job', job_id)``, each in global order. For each not-started action ``y``: ``lo = bound(y)`` if it is a
seed; for each sequence containing ``y`` and each affected ``p`` before ``y`` in it with
``start(y) < est_end(p)`` (strict), ``lo = max(lo, est_end(p))``. If ``lo`` exists, ``y`` is affected with
``estimated_start(y) = max(start(y), lo)`` and ``est_end(y) = estimated_start(y) + (end(y) - start(y))``.
"""

UNAVAILABILITY_KINDS = {'MACHINE_UNAVAILABLE': 'machine', 'AMR_UNAVAILABLE': 'vehicle'}
DEVIATION_RESOURCE_KINDS = ('machine', 'vehicle')


def _resources(action):
    return {(r['kind'], r['id']) for r in action.get('resources', ())}


def _seed_bounds(ordered, by_id, trigger, started):
    """Rule 1: ``{action_id: lower start bound}`` of the seeds of ``trigger``."""
    kind = trigger.get('kind')
    pending = [a for a in ordered if a['id'] not in started]
    if kind in UNAVAILABILITY_KINDS:
        resource, end = (UNAVAILABILITY_KINDS[kind], trigger['resource_id']), trigger['end']
        return {a['id']: end for a in pending if resource in _resources(a) and a['start'] < end}
    if kind == 'DEVIATION':
        action = by_id.get(trigger.get('action_id'))
        if action is None or action['id'] not in started:
            raise ValueError(f"DEVIATION of an unknown or not started action: {trigger.get('action_id')!r}")
        shared = {r for r in _resources(action) if r[0] in DEVIATION_RESOURCE_KINDS}
        end = trigger['estimated_end']
        return {a['id']: end for a in pending if shared & _resources(a) and a['start'] < end}
    if kind == 'JOB_CANCELLED':
        return {a['id']: a['start'] for a in pending if a.get('job_id') == trigger['job_id']}
    if kind == 'NEW_JOB':
        return {}
    if kind == 'PATH_BLOCKED':
        raise NotImplementedError('PATH_BLOCKED (geometric rule 3) arrives in P13-T07f2')
    raise ValueError(f'unknown trigger kind {kind!r}')


def affected_set(plan, trigger, *, started=()):
    """Affected set of ``trigger`` on ``plan`` (D-04 §S2 rules 1-2, P13-T07f1 amendment).

    Returns ``{'seeds': [ids], 'affected': [ids], 'estimated_start': {id: int}}``, lists and keys sorted by id.
    """
    started = frozenset(started)
    actions = plan['actions']
    ordered = sorted(actions, key=lambda a: (a['start'], a['end'], a['id']))
    by_id = {a['id']: a for a in actions}
    bounds = _seed_bounds(ordered, by_id, trigger, started)

    # Sequences: per resource and per piece; walking the global order, the members already seen of each
    # sequence containing y are exactly its predecessors in that sequence.
    affected_by_seq = {}
    est_end = {}
    for action in ordered:
        keys = _resources(action)
        if action.get('job_id') is not None:
            keys.add(('job', action['job_id']))
        aid = action['id']
        if aid in started:
            continue
        lo = bounds.get(aid)
        for key in keys:
            for pred in affected_by_seq.get(key, ()):
                if action['start'] < est_end[pred]:
                    lo = est_end[pred] if lo is None else max(lo, est_end[pred])
        if lo is None:
            continue
        est_end[aid] = max(action['start'], lo) + (action['end'] - action['start'])
        for key in keys:
            affected_by_seq.setdefault(key, []).append(aid)

    affected = sorted(est_end)
    return {
        'seeds': sorted(bounds),
        'affected': affected,
        'estimated_start': {aid: est_end[aid] - (by_id[aid]['end'] - by_id[aid]['start']) for aid in affected},
    }
