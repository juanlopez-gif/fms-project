"""D-04 S2 local repair: the affected set of a trigger (rules 1-2: P13-T07f1; PATH_BLOCKED and rule 3: P13-T07f2).

``affected_set(plan, trigger, started=..., instance=...)`` is a pure, deterministic function: it does not modify the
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
- ``PATH_BLOCKED`` ``{kind, center, radius, start, end}`` (optional ``index`` ignored): not-started actions
  of type ``MOVE``/``EMPTY_MOVE`` whose planned start is ``< end`` (strict) and with some own segment of
  ``plan['trajectories']`` whose straight line ``start_position -> end_position`` is within
  ``radius + 1e-9`` of ``center`` (the criterion of ``perturbations.blocking``); ``bound = end``.
- any other kind: ``ValueError``.

Rule 2 (closure, one pass in global order): one sequence per resource ``(kind, id)`` and one per piece
``('job', job_id)``, each in global order. For each not-started action ``y``: ``lo = bound(y)`` if it is a
seed; for each sequence containing ``y`` and each affected ``p`` before ``y`` in it with
``start(y) < est_end(p)`` (strict), ``lo = max(lo, est_end(p))``. If ``lo`` exists, ``y`` is affected with
``estimated_start(y) = max(start(y), lo)`` and ``est_end(y) = estimated_start(y) + (end(y) - start(y))``.

Rule 3 (only with ``instance``; one pass after rule 2, no propagation): the segments of every affected
action ``y`` with ``d = estimated_start(y) - start(y) > 0`` are shifted ``d`` ticks. A not-started, not
affected action ``x`` of type ``MOVE``/``EMPTY_MOVE`` is added to ``affected`` (with
``estimated_start(x) = start(x)``; it is not a seed) if some shifted segment ``s`` and some own segment
``u`` of ``x`` belong to different vehicles, their closed time intervals meet (``lo <= hi``) and the
minimum distance of the linearly interpolated positions on ``[lo, hi]`` is
``<= r(s.vehicle) + r(u.vehicle) + tol``, with ``r(v) = profile.radius + profile.margin`` and
``tol = max(1e-8, spatial_config.tolerance)`` (the ``VEHICLE_COLLISION`` criterion of the spatial
validator). Rule 3 only marks repairable actions; it does not move them.
"""
import math

MOVES = ('MOVE', 'EMPTY_MOVE')
MIN_TOLERANCE = 1e-8
UNAVAILABILITY_KINDS = {'MACHINE_UNAVAILABLE': 'machine', 'AMR_UNAVAILABLE': 'vehicle'}
DEVIATION_RESOURCE_KINDS = ('machine', 'vehicle')


def _resources(action):
    return {(r['kind'], r['id']) for r in action.get('resources', ())}


def _segments(plan, action_id):
    """Segments of ``plan['trajectories']`` of the action, in ``(start, end)`` order."""
    return sorted((s for s in plan.get('trajectories') or () if s.get('action_id') == action_id),
                  key=lambda s: (s['start'], s['end']))


def _point_segment(c, a, b):
    """Euclidean distance from point c to the straight segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    u = 0.0 if length == 0 else max(0.0, min(1.0, ((c[0] - a[0]) * dx + (c[1] - a[1]) * dy) / length))
    return math.hypot(a[0] + u * dx - c[0], a[1] + u * dy - c[1])


def _position(segment, t):
    if segment['end'] == segment['start']:
        return segment['start_position']
    u = (t - segment['start']) / (segment['end'] - segment['start'])
    return [(1 - u) * p + u * q for p, q in zip(segment['start_position'], segment['end_position'])]


def _min_separation(s, u):
    """Minimum distance of two segments on their closed common interval, or None if it is empty."""
    lo, hi = max(s['start'], u['start']), min(s['end'], u['end'])
    if lo > hi:
        return None
    p0 = [a - b for a, b in zip(_position(s, lo), _position(u, lo))]
    p1 = [a - b for a, b in zip(_position(s, hi), _position(u, hi))]
    return _point_segment((0.0, 0.0), p0, p1)


def _seed_bounds(plan, ordered, by_id, trigger, started):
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
        center, reach, end = trigger['center'], trigger['radius'] + 1e-9, trigger['end']
        return {a['id']: end for a in pending if a.get('type') in MOVES and a['start'] < end and any(
            _point_segment(center, s['start_position'], s['end_position']) <= reach
            for s in _segments(plan, a['id']))}
    raise ValueError(f'unknown trigger kind {kind!r}')


def _rule3(plan, instance, started, estimated_start, by_id):
    """Rule 3: ``{action_id: start}`` of the moves in conflict with a shifted affected trajectory."""
    reach = {v.id: v.profile.radius + v.profile.margin for v in instance.vehicles}
    tolerance = getattr(getattr(instance, 'spatial_config', None), 'tolerance', None)
    tolerance = max(MIN_TOLERANCE, tolerance if tolerance is not None else MIN_TOLERANCE)
    shifted = []
    for aid, est in estimated_start.items():
        delta = est - by_id[aid]['start']
        if delta > 0:
            shifted += [dict(s, start=s['start'] + delta, end=s['end'] + delta) for s in _segments(plan, aid)]
    added = {}
    for action in plan['actions']:
        aid = action['id']
        if aid in started or aid in estimated_start or action.get('type') not in MOVES:
            continue
        for u in _segments(plan, aid):
            if any(s['vehicle_id'] != u['vehicle_id'] and _conflict(s, u, reach, tolerance) for s in shifted):
                added[aid] = action['start']
                break
    return added


def _conflict(s, u, reach, tolerance):
    separation = _min_separation(s, u)
    return separation is not None and separation <= reach[s['vehicle_id']] + reach[u['vehicle_id']] + tolerance


def affected_set(plan, trigger, *, started=(), instance=None):
    """Affected set of ``trigger`` on ``plan`` (D-04 §S2 rules 1-3, amendments P13-T07f1 and P13-T07f2).

    ``instance`` (optional) is read only through ``vehicles[].id``, ``vehicles[].profile.radius/.margin``
    and ``spatial_config.tolerance``; without it rule 3 is not applied.

    Returns ``{'seeds': [ids], 'affected': [ids], 'estimated_start': {id: int}}``, lists and keys sorted by id.
    """
    started = frozenset(started)
    actions = plan['actions']
    ordered = sorted(actions, key=lambda a: (a['start'], a['end'], a['id']))
    by_id = {a['id']: a for a in actions}
    bounds = _seed_bounds(plan, ordered, by_id, trigger, started)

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

    estimated_start = {aid: est_end[aid] - (by_id[aid]['end'] - by_id[aid]['start']) for aid in est_end}
    if instance is not None:
        estimated_start.update(_rule3(plan, instance, started, estimated_start, by_id))
    affected = sorted(estimated_start)
    return {
        'seeds': sorted(bounds),
        'affected': affected,
        'estimated_start': {aid: estimated_start[aid] for aid in affected},
    }
