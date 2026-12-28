"""Operation metrics computed by the independent checker from an executed trace (P17-T05).

The metrics are derived only from the recorded START/END trace and, for mission changes and
decision time, from the nominal plan and the replanning records. The production engine and the
producers are neither imported nor named.

Rule v1 (``SCHEMA = 'operation-metrics-v1'``), fixed before measuring:

* Intervals: ``trace['events']`` is walked in order; every action (by ``action['id']``) has one START
  and one END; its interval is ``[timestamp of START, timestamp of END)``. An id with two STARTs, an END
  without START or a START without END raises ``ValueError``. Actions keep the order of their STARTs in
  the trace. ``T_fin`` = largest END timestamp (0 if none). Events of other types are ignored.
* dock_wait (per vehicle): an arrival of vehicle ``v`` at dock ``X`` at ``t_a`` is the END of an action
  of ``v`` with type ``MOVE`` (``X = destination_dock_id``) or ``EMPTY_MOVE`` with
  ``destination.kind == 'dock'`` (``X = destination.id``). Its next service is the first later action
  of ``v`` (in START order) whose type is neither MOVE nor EMPTY_MOVE and whose start is ``>= t_a``. If
  that service has a resource of kind ``dock`` with id ``X``, the waiting window is
  ``[t_a, start of the service)``; otherwise there is no window. ``dock_wait[v]`` = sum over its windows
  of the measure of the part of the window in which ``X`` is occupied by some service action of ANOTHER
  vehicle (``vehicle_id`` not None and different from ``v``, type not MOVE/EMPTY_MOVE, with resource
  dock ``X``); overlapping occupation intervals count once (union). It counts what a vehicle waits at
  the dock while another one uses it; it ignores waits for an arm, a piece not ready or a buffer.
* machine_blocked (machine blocked by a full output buffer, per machine): occupation of buffer ``B``:
  every action with destination ``{kind 'buffer', id B}`` deposits the piece of its ``job_id`` at its
  START; the piece leaves at the END of the first action with origin ``{kind 'buffer', id B}``, the same
  ``job_id`` and start ``>=`` the deposit (or at ``T_fin`` if none); ``occupation(B, t)`` = number of
  pieces with ``deposit <= t < leave`` (reservation ``deposit_start_to_withdrawal_end``). For every
  PROCESS action with resource machine ``M`` and job ``j``, with ``t_e`` = its END: ``t_u`` = start of
  the first action with origin ``{kind 'machine', id M}``, job_id ``j`` and start ``>= t_e``; if none
  exists or ``t_u <= t_e`` nothing is added. ``machine_blocked[M] +=`` measure of
  ``{t in [t_e, t_u) : occupation(M.out_buffer, t) >= capacity of M.out_buffer}``.
* empty_trips: per vehicle, ``count`` = number of EMPTY_MOVE actions of ``v`` and ``time`` = sum of
  ``END - START`` of those actions; totals ``count`` and ``time``.
* mission_changes (with respect to the plan, per vehicle): only if ``plan`` is not None (else None).
  ``planned_v`` = non-None ``mission_id`` of ``plan['actions']`` with ``vehicle_id == v``, sorted by
  ``(start, end, id)``, without repetitions (first appearance); ``executed_v`` = the same with the
  actions of ``v`` in the trace in START order. ``changes[v]`` = number of positions ``i < max(len)``
  where ``planned_v[i] != executed_v[i]`` (a missing position counts as None). This counts
  reassignments and reorderings.
* decision_time (in simulated time): over ``replans`` (None = empty list), the records with
  ``decided_at`` and ``effective_at`` both not None: ``decisions`` = how many, ``ticks`` = sum of
  ``effective_at - decided_at``. No wall clock is used.

Output: ``{'schema', 'dock_wait': {'total', 'by_vehicle'}, 'machine_blocked': {'total', 'by_machine'},
'empty_trips': {'count', 'time', 'by_vehicle': {v: {'count', 'time'}}}, 'mission_changes': None |
{'total', 'by_vehicle'}, 'decision_time': {'decisions', 'ticks'}}`` with every vehicle and machine of
the instance present. Plain JSON, deterministic; the inputs are not modified.
"""

SCHEMA = 'operation-metrics-v1'
_MOVES = ('MOVE', 'EMPTY_MOVE')


def _intervals(trace):
    """Return [(start, end, action)] in START order and T_fin; raise ValueError on a broken protocol."""
    starts, order, ends = {}, [], {}
    for ev in trace.get('events', []):
        kind = ev.get('type')
        if kind not in ('START', 'END'):
            continue
        action = ev['action']
        aid = action['id']
        if kind == 'START':
            if aid in starts:
                raise ValueError(f'action {aid!r} started twice')
            starts[aid] = (ev['timestamp'], action)
            order.append(aid)
        else:
            if aid not in starts:
                raise ValueError(f'action {aid!r} ends without a START')
            if aid in ends:
                raise ValueError(f'action {aid!r} ended twice')
            ends[aid] = ev['timestamp']
    missing = [aid for aid in order if aid not in ends]
    if missing:
        raise ValueError(f'actions started but not finished: {missing}')
    acts = [(starts[aid][0], ends[aid], starts[aid][1]) for aid in order]
    t_fin = max(ends.values()) if ends else 0
    return acts, t_fin


def _place(action, key):
    p = action.get(key)
    return (p.get('kind'), p.get('id')) if isinstance(p, dict) else (None, None)


def _has(action, kind, rid):
    return any(r.get('kind') == kind and r.get('id') == rid for r in action.get('resources') or [])


def _union_overlap(a, b, intervals):
    """Measure of [a, b) intersected with the union of the given intervals."""
    clipped = sorted((max(a, s), min(b, e)) for s, e in intervals if min(b, e) > max(a, s))
    total, cur_s, cur_e = 0, None, None
    for s, e in clipped:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return total


def _dock_wait(acts, vehicles):
    out = {v: 0 for v in vehicles}
    for i, (_, t_a, a) in enumerate(acts):
        v = a.get('vehicle_id')
        if v is None:
            continue
        if a.get('type') == 'MOVE':
            dock = a.get('destination_dock_id')
        elif a.get('type') == 'EMPTY_MOVE' and _place(a, 'destination')[0] == 'dock':
            dock = _place(a, 'destination')[1]
        else:
            continue
        service, nxt = next(((s, b) for s, _, b in acts[i + 1:] if b.get('vehicle_id') == v
                             and b.get('type') not in _MOVES and s >= t_a), (None, None))
        if nxt is None or dock is None or not _has(nxt, 'dock', dock):
            continue
        busy = [(s, e) for s, e, b in acts if b.get('vehicle_id') is not None and b.get('vehicle_id') != v
                and b.get('type') not in _MOVES and _has(b, 'dock', dock)]
        out[v] = out.get(v, 0) + _union_overlap(t_a, service, busy)
    return out


def _pieces(acts, buffer_id, t_fin):
    """[(deposit, leave)] of the pieces deposited in buffer_id."""
    out = []
    for s, _, a in acts:
        if _place(a, 'destination') != ('buffer', buffer_id):
            continue
        leave = next((e for s2, e, b in acts if _place(b, 'origin') == ('buffer', buffer_id)
                      and b.get('job_id') == a.get('job_id') and s2 >= s), t_fin)
        out.append((s, leave))
    return out


def _full_measure(a, b, pieces, capacity):
    """Measure of {t in [a, b) : occupation(t) >= capacity}."""
    points = sorted({a, b} | {t for p in pieces for t in p if a < t < b})
    total = 0
    for s, e in zip(points, points[1:]):
        if sum(1 for d, l in pieces if d <= s < l) >= capacity:
            total += e - s
    return total


def _machine_blocked(acts, t_fin, instance):
    capacity = {b.id: b.capacity for b in instance.buffers}
    out = {}
    for m in instance.machines:
        out[m.id] = 0
        buf = getattr(m, 'out_buffer', None)
        if buf is None or buf not in capacity:
            continue
        pieces = _pieces(acts, buf, t_fin)
        for _, t_e, a in acts:
            if a.get('type') != 'PROCESS' or not _has(a, 'machine', m.id):
                continue
            t_u = next((s for s, _, b in acts if _place(b, 'origin') == ('machine', m.id)
                        and b.get('job_id') == a.get('job_id') and s >= t_e), None)
            if t_u is None or t_u <= t_e:
                continue
            out[m.id] += _full_measure(t_e, t_u, pieces, capacity[buf])
    return out


def _missions(actions):
    seen = []
    for a in actions:
        mid = a.get('mission_id')
        if mid is not None and mid not in seen:
            seen.append(mid)
    return seen


def _mission_changes(acts, plan, vehicles):
    if plan is None:
        return None
    planned_all = sorted(plan.get('actions', []), key=lambda a: (a['start'], a['end'], a['id']))
    by_vehicle = {}
    for v in vehicles:
        planned = _missions(a for a in planned_all if a.get('vehicle_id') == v)
        executed = _missions(a for _, _, a in acts if a.get('vehicle_id') == v)
        n = max(len(planned), len(executed))
        planned += [None] * (n - len(planned))
        executed += [None] * (n - len(executed))
        by_vehicle[v] = sum(1 for p, x in zip(planned, executed) if p != x)
    return {'total': sum(by_vehicle.values()), 'by_vehicle': by_vehicle}


def operation_metrics(instance, trace, plan=None, replans=None):
    """Five operation metrics of an executed trace (rule v1, see module docstring)."""
    acts, t_fin = _intervals(trace)
    vehicles = [v.id for v in instance.vehicles]
    dock = _dock_wait(acts, vehicles)
    dock = {v: dock[v] for v in vehicles}
    blocked = _machine_blocked(acts, t_fin, instance)
    empty = {v: {'count': 0, 'time': 0} for v in vehicles}
    for s, e, a in acts:
        if a.get('type') == 'EMPTY_MOVE' and a.get('vehicle_id') in empty:
            empty[a['vehicle_id']]['count'] += 1
            empty[a['vehicle_id']]['time'] += e - s
    decided = [r for r in (replans or []) if r.get('decided_at') is not None and r.get('effective_at') is not None]
    return {
        'schema': SCHEMA,
        'dock_wait': {'total': sum(dock.values()), 'by_vehicle': dock},
        'machine_blocked': {'total': sum(blocked.values()), 'by_machine': blocked},
        'empty_trips': {'count': sum(x['count'] for x in empty.values()),
                        'time': sum(x['time'] for x in empty.values()), 'by_vehicle': empty},
        'mission_changes': _mission_changes(acts, plan, vehicles),
        'decision_time': {'decisions': len(decided),
                          'ticks': sum(r['effective_at'] - r['decided_at'] for r in decided)},
    }
