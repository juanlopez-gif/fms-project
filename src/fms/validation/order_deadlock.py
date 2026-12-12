"""Independent checkers of stop certificates (D-04, amendments P13-T09, P13-T09b and P13-T10).

``verify_order_deadlock`` checks an ``order_wait`` certificate: a stop of the
right-shift policies (S0, S2, S3) where no pending action can start, nothing is
in progress and no future event remains. ``verify_custody_deadlock`` repeats the
custody certificate of S1 (``classify_dispatch_wait``) on the state replayed by
``History``. ``verify_dock_deadlock`` checks a ``dock_wait`` certificate of S1: every
pending piece waits, under the S1 rules, for a piece on board or for a dock held by
a stopped AMR, in a closed set recomputed here (it imports neither the simulator
nor ``fms.simulation.diagnostics``).

Independence: the checkpoint is authenticated and replayed only with
``fms.validation`` (``verify_hold``, ``replay_prefix``/``History``); the start
conditions (i) resource order, (ii) piece chain and (a) nominal spatial order of
the occupations of each AMR, and the clearance test (c), are recomputed here from
the certified plan and the instance geometry (``fms.validation.spatial``). The
simulator that produced the run is neither imported nor constructed.

Both functions return ``{'valid': bool, 'diagnostics': [{'code', 'detail'}]}`` and
never raise on a manipulated input. A certificate is a proof that the POLICY has no
continuation from the stop, never that the instance is infeasible.
"""
MOVES = {'MOVE', 'EMPTY_MOVE'}


def _d(code, detail):
    return dict(code=code, detail=detail if isinstance(detail, (str, int, float, bool, type(None))) else repr(detail)[:500])


def _replay(instance, checkpoint):
    """(History at the checkpoint tick, world instance, diagnostics) after a valid hold."""
    from fms.simulation.perturbations import extended_instance
    from fms.validation.perturbations import replay_prefix, verify_hold
    hold = verify_hold(instance, checkpoint)
    if not hold.get('checkpoint_valid'):
        return None, None, [_d('CHECKPOINT_INVALID', hold.get('diagnostics'))]
    if not hold.get('valid'):
        return None, None, [_d('HOLD_INVALID', hold.get('diagnostics'))]
    world = extended_instance(instance, checkpoint['config'])
    h = replay_prefix(world, checkpoint['trace'], checkpoint['config'])
    if h.state.timestamp != checkpoint['timestamp']:
        return None, None, [_d('CHECKPOINT_INVALID', 'replayed tick differs from the checkpoint')]
    return h, world, []


def _physical_actions(plan):
    """Plan actions plus EMPTY_MOVE rows of vehicle_timeline (row id, vehicle resource)."""
    out = [dict(a) for a in plan['actions']]
    out += [dict(r, resources=[dict(kind='vehicle', id=r['vehicle_id'])])
            for r in plan['vehicle_timeline'] if r['type'] == 'EMPTY_MOVE']
    return out


def _route_key(a):
    return 'timeline/' + a['id'] if a['type'] == 'EMPTY_MOVE' else a['id']


def _order(a):
    return (a['start'], a['end'], a['id'])


def _predecessors(actions):
    """{id: set of immediate predecessors} on every resource chain and every piece chain."""
    chains = {}
    for a in actions:
        for r in a['resources']:
            chains.setdefault((r['kind'], r['id']), []).append(a)
        if a.get('job_id') is not None:
            chains.setdefault(('job', a['job_id']), []).append(a)
    pred = {a['id']: set() for a in actions}
    for rows in chains.values():
        rows = sorted(rows, key=_order)
        for p, a in zip(rows, rows[1:]):
            pred[a['id']].add(p['id'])
    return pred


class _Occupations:
    """Occupations W0, A1, W1, ..., An, Wn of each AMR and their nominal spatial order (a).

    An action occupation has its nominal swept route (segments of the plan
    trajectories) and, for a dock service, its dock; a wait keeps the pose and the
    dock or parking reached. Two occupations of different AMRs conflict when they
    hold the same dock/parking or their routes come within the sum of radius plus
    margin (plus tolerance); when they are disjoint in nominal time the later one
    may be entered only after the earlier one has been left.
    """
    def __init__(self, instance, plan, actions):
        from fms.validation.spatial import TOL, _segments_distance
        self.radius = {v.id: v.profile.radius + v.profile.margin for v in instance.vehicles}
        self.tol = max(TOL, getattr(getattr(instance, 'spatial_config', None), 'tolerance', TOL))
        self.routes = {}
        for s in plan['trajectories']:
            if s.get('action_id'):
                self.routes.setdefault(s['action_id'], []).append(s)
        for rows in self.routes.values():
            rows.sort(key=lambda s: (s['start'], s['end']))
        places = {('dock', d.id) for d in instance.docks} | {('parking', p.id) for p in instance.parking_slots}
        self.seq = {}
        self.slot = {}
        for v in instance.vehicles:
            mine = sorted((a for a in actions if a.get('vehicle_id') == v.id), key=_order)
            ref = v.initial_location_ref
            here = (ref.kind, ref.id) if ref is not None and (ref.kind, ref.id) in places else None
            pose = list(v.initial_position)
            t0 = 0
            seq = []
            for a in mine:
                seq.append(dict(kind='wait', start=t0, end=a['start'], route=[(pose, pose)], place=here))
                segs = self.routes.get(_route_key(a), [])
                self.slot[a['id']] = (v.id, len(seq))
                if a['type'] in MOVES:
                    dest = a['destination'] if a['type'] == 'EMPTY_MOVE' else dict(kind='dock', id=a['destination_dock_id'])
                    here = (dest['kind'], dest['id']) if (dest['kind'], dest['id']) in places else None
                    held = None
                else:
                    docks = [('dock', r['id']) for r in a['resources'] if r['kind'] == 'dock']
                    here = held = docks[0] if docks else here
                seq.append(dict(kind='action', id=a['id'], start=a['start'], end=a['end'], place=held,
                                route=[(s['start_position'], s['end_position']) for s in segs] or [(pose, pose)]))
                if segs:
                    pose = list(segs[-1]['end_position'])
                t0 = a['end']
            seq.append(dict(kind='wait', start=t0, end=instance.horizon, route=[(pose, pose)], place=here))
            self.seq[v.id] = seq

        def clash(x, y, limit):
            if x['place'] is not None and x['place'] == y['place']:
                return True
            return any(_segments_distance(p, q, r, s) <= limit + self.tol
                       for p, q in x['route'] for r, s in y['route'])
        self.before = {}  # (v, k) -> set of (w, j) that must be left before (v, k) is entered
        ids = sorted(self.seq)
        for n, v in enumerate(ids):
            for w in ids[n + 1:]:
                limit = self.radius[v] + self.radius[w]
                for i, x in enumerate(self.seq[v]):
                    for j, y in enumerate(self.seq[w]):
                        x_first = x['end'] <= y['start'] and not y['end'] <= x['start']
                        y_first = y['end'] <= x['start'] and not x['end'] <= y['start']
                        if (x_first or y_first) and clash(x, y, limit):
                            if x_first:
                                self.before.setdefault((w, j), set()).add((v, i))
                            else:
                                self.before.setdefault((v, i), set()).add((w, j))

    def left(self, v, i, started, completed):
        """True once AMR ``v`` has entered the occupation after ``i``."""
        seq = self.seq[v]
        if i + 1 >= len(seq):
            return False
        if seq[i + 1]['kind'] == 'action':
            return seq[i + 1]['id'] in started
        return seq[i]['id'] in completed

    def release(self, v, i):
        """Pending action whose start (next action) or end (current action) leaves occupation i."""
        seq = self.seq[v]
        if i + 1 >= len(seq):
            return None
        return seq[i + 1]['id'] if seq[i + 1]['kind'] == 'action' else seq[i]['id']


def _uncertain(config, windows):
    """D-04 S0 (d): the interlock (a)/(c) applies only under a declared perturbation."""
    return (any(getattr(config, k).maximum > 0 for k in ('process', 'handling', 'transport'))
            or bool(windows) or bool(config.path_blocked))


def _clearance(occ, byid, p, w, pose, config):
    """Witness (c): the nominal route of movement ``p`` (any declared transport delay)
    comes closer than the sum of radii and margins to AMR ``w`` held at ``pose``."""
    from fms.validation.spatial import _segments_distance
    a = byid[p]
    vid = a.get('vehicle_id')
    segs = occ.routes.get(_route_key(a), [])
    if a['type'] not in MOVES or not segs or vid is None or w == vid or w not in occ.radius:
        return False
    limit = occ.radius[vid] + occ.radius[w]
    rule = config.transport
    for d in range(rule.minimum, rule.maximum + 1):
        # Translating in time (and holding still first) does not change the swept points.
        route = [(s['start_position'], s['end_position']) for s in segs]
        if d:
            route.insert(0, (segs[0]['start_position'], segs[0]['start_position']))
        if min(_segments_distance(pose, pose, x, y) for x, y in route) < limit:
            return True
    return False


def verify_order_deadlock(instance, certificate, checkpoint):
    try:
        return _verify_order_deadlock(instance, certificate, checkpoint)
    except Exception as exc:  # a manipulated input is a rejection, never a crash
        return dict(valid=False, diagnostics=[_d('CERTIFICATE_MALFORMED', repr(exc))])


def _verify_order_deadlock(instance, certificate, checkpoint):
    from fms.simulation.perturbations import PerturbationConfig
    from fms.validation.spacetime import plan_digest
    if not isinstance(certificate, dict) or certificate.get('kind') != 'order_wait' or certificate.get('schema_version') != 1:
        return dict(valid=False, diagnostics=[_d('CHECKPOINT_INVALID', 'certificate kind is not order_wait v1')])
    if not isinstance(checkpoint, dict) or type(certificate.get('tick')) is not int or certificate['tick'] != checkpoint.get('timestamp'):
        return dict(valid=False, diagnostics=[_d('CHECKPOINT_INVALID', 'certificate tick differs from the checkpoint')])
    h, world, out = _replay(instance, checkpoint)
    if out:
        return dict(valid=False, diagnostics=out)
    st = h.state
    t = st.timestamp
    completed = set(st.completed)
    started = completed | set(st.active)
    # (2) closed stop: nothing in progress, no future event before the horizon.
    if st.active:
        out.append(_d('ORDER_WAIT_ACTIVE', sorted(st.active)))
    if sorted(certificate.get('completed', [])) != sorted(completed) or sorted(certificate.get('active', [])) != sorted(st.active):
        out.append(_d('ORDER_WAIT_STATE_MISMATCH', 'completed/active differ from the replayed state'))
    config = PerturbationConfig.model_validate(checkpoint['config'])
    windows = h.windows
    future = [w['end'] for w in windows if t < w['end'] <= instance.horizon]
    future += [w.end for m in world.machines for w in m.calendar if t < w.end <= instance.horizon]
    # (3) the plan the order is derived from, and the pending set.
    plan = certificate.get('plan')
    if not isinstance(plan, dict) or plan_digest(plan) != certificate.get('plan_digest'):
        out.append(_d('ORDER_WAIT_DIGEST', 'plan_digest of the certified plan differs'))
        return dict(valid=False, diagnostics=out)
    actions = _physical_actions(plan)
    byid = {a['id']: a for a in actions}
    if len(byid) != len(actions):
        out.append(_d('ORDER_WAIT_PENDING_MISMATCH', 'plan physical action ids are not distinct'))
        return dict(valid=False, diagnostics=out)
    pending = {a['id'] for a in actions if a['id'] not in started}
    future += [byid[p]['start'] for p in pending if t < byid[p]['start'] <= instance.horizon]
    if future:
        out.append(_d('ORDER_WAIT_FUTURE_EVENT', min(future)))
    claimed = certificate.get('pending')
    if not isinstance(claimed, list) or len(claimed) != len(set(map(str, claimed))) or set(claimed) != pending:
        out.append(_d('ORDER_WAIT_PENDING_MISMATCH', 'pending differs from the unstarted physical actions'))
    if not pending:
        out.append(_d('ORDER_WAIT_UNCOVERED', 'empty wait set: nothing is pending'))
    # (4) witnesses against the recomputed order.
    pred = _predecessors(actions)
    interlock = _uncertain(config, windows)
    occ = _Occupations(instance, plan, actions) if interlock else None
    positions = checkpoint['positions']
    witnesses = certificate.get('witnesses')
    if not isinstance(witnesses, dict):
        witnesses = {}
    for p in sorted(pending):
        rows = witnesses.get(p)
        if not isinstance(rows, list) or not rows:
            out.append(_d('ORDER_WAIT_UNCOVERED', p))
            continue
        for w in rows:
            if not _witness_ok(w, p, pending, started, completed, pred, occ, byid, positions, config):
                out.append(_d('ORDER_WAIT_WITNESS_INVALID', [p, w]))
    for p in sorted(set(witnesses) - pending):
        out.append(_d('ORDER_WAIT_WITNESS_INVALID', [p, 'witness for an action that is not pending']))
    return dict(valid=not out, diagnostics=out)


def _witness_ok(w, p, pending, started, completed, pred, occ, byid, positions, config):
    if not isinstance(w, dict):
        return False
    kind = w.get('kind')
    if kind in ('resource', 'chain'):
        # (i)/(ii): an immediate predecessor on some chain of p that has not started.
        q = w.get('predecessor')
        return isinstance(q, str) and q in pending and q in pred[p]
    if occ is None:
        return False
    vid = byid[p].get('vehicle_id')
    if kind == 'interlock':
        v, i, rel = w.get('vehicle'), w.get('occupation'), w.get('release')
        if vid is None or p not in occ.slot or v not in occ.seq or v == vid or type(i) is not int:
            return False
        if not 0 <= i < len(occ.seq[v]):
            return False
        _, k = occ.slot[p]
        edge = (v, i) in occ.before.get((vid, k), ()) or (v, i) in occ.before.get((vid, k + 1), ())
        return (edge and not occ.left(v, i, started, completed)
                and rel is not None and rel == occ.release(v, i) and rel in pending)
    if kind == 'clearance':
        v, rel = w.get('vehicle'), w.get('release')
        if not isinstance(v, str) or v not in positions:
            return False
        nxt = sorted((byid[x] for x in pending if byid[x].get('vehicle_id') == v), key=_order)
        if rel != (nxt[0]['id'] if nxt else None):
            return False
        return _clearance(occ, byid, p, v, list(positions[v]), config)
    return False


class _ReplayedView:
    """What classify_dispatch_wait reads, taken from the History replay (never a run Engine)."""
    def __init__(self, h):
        self.state = h.state
        self.jobs = h.jobs
        self.vs = h.vehicles
        self.ms = h.machines
        self.bs = h.buffers


def verify_custody_deadlock(instance, certificate, checkpoint):
    try:
        return _verify_custody_deadlock(instance, certificate, checkpoint)
    except Exception as exc:
        return dict(valid=False, diagnostics=[_d('CERTIFICATE_MALFORMED', repr(exc))])


def _verify_custody_deadlock(instance, certificate, checkpoint):
    from fms.simulation.diagnostics import classify_dispatch_wait
    from fms.validation.perturbations import cancelled_jobs
    if not isinstance(certificate, dict) or certificate.get('status') != 'DEADLOCK':
        return dict(valid=False, diagnostics=[_d('CUSTODY_NOT_DEADLOCK', certificate.get('status') if isinstance(certificate, dict) else None)])
    h, _, out = _replay(instance, checkpoint)
    if out:
        return dict(valid=False, diagnostics=out)
    cancelled = cancelled_jobs(checkpoint['config'], checkpoint['trace']['events'], h.state.timestamp)
    pending = certificate.get('pending', [])
    proof = classify_dispatch_wait(_ReplayedView(h), list(pending) if isinstance(pending, list) else [],
                                   exclude=set(cancelled))
    if proof['status'] != 'DEADLOCK':
        out.append(_d('CUSTODY_NOT_DEADLOCK', 'replayed state: ' + str(proof['status'])))
    closed = certificate.get('closed_jobs')
    if not isinstance(closed, list) or sorted(proof['closed_jobs']) != sorted(map(str, closed)) or len(closed) != len(set(closed)):
        out.append(_d('CUSTODY_CLOSED_SET_MISMATCH', proof['closed_jobs']))
    return dict(valid=not out, diagnostics=out)


DOCK_WAIT_FIELDS = ('kind', 'schema_version', 'strategy', 'tick', 'completed', 'active', 'pending_jobs', 'closed',
                    'alternatives', 'scope')


def verify_dock_deadlock(instance, certificate, checkpoint):
    """Independent checker of a ``dock_wait`` certificate of S1 (D-04, amendment P13-T10).

    (1) Authenticates and replays the checkpoint with ``verify_hold``/``replay_prefix`` (History); (2)
    requires tick = checkpoint, nothing in progress and no future event before the horizon; (3) recomputes
    from the replayed state, ``checkpoint['positions']`` and the instance geometry the S1 choices of every
    unfinished, uncancelled piece and of every AMR, and the node that blocks each one; (4) computes the
    largest closed set and accepts only if it holds every pending piece and equals the declared one.
    Never imports nor builds the simulator. Returns ``{'valid', 'diagnostics'}`` and never raises.
    """
    try:
        return _verify_dock_deadlock(instance, certificate, checkpoint)
    except Exception as exc:
        return dict(valid=False, diagnostics=[_d('CERTIFICATE_MALFORMED', repr(exc))])


def _dock_wait_alternatives(instance, h, positions, pending):
    """{node: [{choice, blocked_by}]} of the S1 rules on the History state ``h`` (D-04 P13-T10, step 3)."""
    from math import dist
    st = h.state
    radius = {v.id: v.profile.radius + v.profile.margin for v in instance.vehicles}
    tol = max(1e-8, instance.spatial_config.tolerance)
    docks = {d.id: list(d.position) for d in instance.docks}

    def held(vid, dock):
        """The stopped AMR whose pose holds the endpoint of ``dock`` against ``vid`` (its own pose never counts)."""
        if st.vehicles[vid]['location'] == {'kind': 'dock', 'id': dock}:
            return []
        for w in sorted(positions):
            if w != vid and dist(positions[w], docks[dock]) <= radius[vid] + radius[w] + tol:
                return ['vehicle:' + w]
        return []

    def compatible(jid, vid):
        return h.jobs[jid].load_class in h.vehicles[vid].compatible_load_classes

    def pickup(p):
        return instance.layout.source_dock_id if p['stage'] == 'C_source' else h.machines[p['machine']].dock

    out = {}
    for jid in pending:
        p = st.pieces[jid]
        stage = p['stage']
        rows = []
        if stage in ('C_source', 'C'):
            for vid in sorted(st.vehicles):
                if compatible(jid, vid):
                    cargo = st.vehicles[vid]['cargo']
                    rows.append(('vehicle:' + vid, ['piece:' + cargo] if cargo else held(vid, pickup(p))))
        elif stage == 'MOVE':
            vid = p['location']['id']
            ops = h.jobs[jid].operations
            targets = {instance.layout.sink_dock_id} if p['index'] == len(ops) else \
                {h.machines[a.machine_id].dock for a in ops[p['index']].alternatives}
            rows = [('dock:' + dock, held(vid, dock)) for dock in sorted(targets)]
        elif stage == 'L':
            owner = st.machines[p['machine']]
            rows = [('machine:' + p['machine'], ['piece:' + owner] if owner else [])]
        elif stage in ('D', 'U'):
            if stage == 'U':
                buffers = {h.machines[p['machine']].out_buffer}
            else:
                here = st.vehicles[p['location']['id']]['location']
                buffers = {h.machines[a.machine_id].in_buffer for a in h.jobs[jid].operations[p['index']].alternatives
                           if here == {'kind': 'dock', 'id': h.machines[a.machine_id].dock}}
            for bid in sorted(buffers):
                owners = st.buffers[bid]['reservations']
                full = len(owners) == h.buffers[bid].capacity
                rows.append(('buffer:' + bid, sorted('piece:' + o for o in owners) if full else []))
        else:
            rows = [('stage:' + stage, [])]  # unmodelled stage: a free choice
        out['piece:' + jid] = [dict(choice=c, blocked_by=b) for c, b in rows]
    for vid in sorted(st.vehicles):
        cargo = st.vehicles[vid]['cargo']
        if cargo:
            rows = [('piece:' + cargo, ['piece:' + cargo])]
        else:  # an empty AMR moves in S1 only to pick up; without pickups it never moves
            rows = [('pickup:' + jid, held(vid, pickup(st.pieces[jid]))) for jid in pending
                    if st.pieces[jid]['stage'] in ('C_source', 'C') and compatible(jid, vid)]
        out['vehicle:' + vid] = [dict(choice=c, blocked_by=b) for c, b in rows]
    return out


def _largest_closed_set(alternatives):
    """Largest set of nodes whose every choice is blocked only by nodes of the set (a piece needs a choice)."""
    closed = set(alternatives)
    while True:
        kept = {n for n in closed if (alternatives[n] or n.startswith('vehicle:'))
                and all(r['blocked_by'] and set(r['blocked_by']) <= closed for r in alternatives[n])}
        if kept == closed:
            return closed
        closed = kept


def _verify_dock_deadlock(instance, certificate, checkpoint):
    from fms.simulation.perturbations import (effective_cancellations, realize_job_cancellations, realize_new_jobs,
                                              realize_path_blocks)
    from fms.validation.perturbations import cancelled_jobs
    c = certificate
    if (not isinstance(c, dict) or c.get('kind') != 'dock_wait' or c.get('schema_version') != 1
            or c.get('strategy') != 'S1' or any(k not in c for k in DOCK_WAIT_FIELDS)
            or not all(isinstance(c[k], list) for k in ('completed', 'active', 'pending_jobs', 'closed'))
            or not isinstance(c['alternatives'], dict)):
        return dict(valid=False, diagnostics=[_d('CERTIFICATE_MALFORMED', 'not a dock_wait v1 certificate of S1')])
    if not isinstance(checkpoint, dict) or type(c['tick']) is not int or c['tick'] != checkpoint.get('timestamp'):
        return dict(valid=False, diagnostics=[_d('CHECKPOINT_INVALID', 'certificate tick differs from the checkpoint')])
    h, world, out = _replay(instance, checkpoint)
    if out:
        return dict(valid=False, diagnostics=out)
    st = h.state
    t, horizon = st.timestamp, instance.horizon
    # (2) closed stop: nothing in progress and no future event before the horizon.
    if st.active or c['active']:
        out.append(_d('DOCK_WAIT_ACTIVE', sorted(st.active) or c['active']))
    if sorted(map(str, c['completed'])) != sorted(st.completed):
        out.append(_d('CERTIFICATE_MALFORMED', 'completed differs from the replayed state'))
    config = checkpoint['config']
    events = checkpoint['trace']['events']
    future = [w['end'] for w in h.windows if t < w['end']]
    future += [w.end for m in world.machines for w in m.calendar if t < w.end]
    future += [p['ready'] for p in st.pieces.values() if p['ready'] > t]
    future += [v['ready'] for v in st.vehicles.values() if v['ready'] > t]
    future += [n['at'] for n in realize_new_jobs(config) if n['at'] > t]
    future += list(effective_cancellations([x for x in realize_job_cancellations(config) if x['at'] > t], events).values())
    future += [b['end'] for b in realize_path_blocks(config) if b['end'] > t]
    future += [o['received_at'] for o in checkpoint['pending_observations']]
    future = [x for x in future if x <= horizon]
    if future:
        out.append(_d('DOCK_WAIT_FUTURE_EVENT', min(future)))
    # (3) the S1 choices of every pending piece and every AMR, recomputed here.
    cancelled = cancelled_jobs(config, events, t)
    pending = sorted(j for j, p in st.pieces.items() if p['stage'] != 'DONE' and j not in cancelled)
    if not pending or sorted(map(str, c['pending_jobs'])) != pending or len(set(c['pending_jobs'])) != len(c['pending_jobs']):
        out.append(_d('DOCK_WAIT_CLOSED_SET_MISMATCH', 'pending_jobs differ from the unfinished uncancelled pieces'))
    positions = {v.id: list(checkpoint['positions'][v.id]) for v in instance.vehicles}
    alternatives = _dock_wait_alternatives(instance, h, positions, pending)
    # (4) the largest closed set must hold every pending piece and equal the declared one.
    closed = _largest_closed_set(alternatives)
    pieces = sorted(n[len('piece:'):] for n in closed if n.startswith('piece:'))
    open_ = sorted(set(pending) - set(pieces))
    if open_:
        out.append(_d('DOCK_WAIT_OPEN', [(j, alternatives['piece:' + j]) for j in open_][:4]))
    if sorted(map(str, c['closed'])) != pieces or len(set(c['closed'])) != len(c['closed']):
        out.append(_d('DOCK_WAIT_CLOSED_SET_MISMATCH', 'declared closed set differs: recomputed ' + repr(pieces)))
    if c['alternatives'] != alternatives:
        out.append(_d('DOCK_WAIT_CLOSED_SET_MISMATCH', 'declared alternatives differ from the recomputed ones'))
    return dict(valid=not out, diagnostics=out)
