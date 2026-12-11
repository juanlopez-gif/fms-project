"""Simulated controller execution of a supplied FLEET_SPATIAL plan (no replanning).

Every plan action, and every EMPTY_MOVE row of ``vehicle_timeline`` (physical id =
row id, the convention of ``fms.validation.perturbations.verify_execution``),
starts in the controller's Engine exactly at its planned tick with its seeded
real duration. Simultaneous actions run simultaneously. If an action is still
running at its planned end, that is a plan deviation: no new action starts,
begun work drains non-preemptively and the controller holds (SAFE_STOP), or, if
the engine or verify_hold rejects the retained state, SAFE_STOP_FAILED. No
action is ever retimed or rerouted here. No hardware is contacted.

With ``on_deviation='shift'`` (D-04 S0, no replanning) a deviation never stops
the run: the nominal plan is right-shifted (see ``ShiftExecution``) and the
terminal plan is rebuilt from the physical history with the nominal action ids.
"""
from copy import copy, deepcopy
from fms.adapters import HardwareCommand
from fms.simulation.controller import Controller
from fms.simulation.engine import Violation
from fms.validation.spacetime import plan_digest

MOVES = {'MOVE', 'EMPTY_MOVE'}


def plan_actions(plan):
    """Physical actions of a plan: its actions plus EMPTY_MOVE rows (row id kept)."""
    actions = [deepcopy(a) for a in plan['actions']]
    actions += [dict(deepcopy(r), resources=[dict(kind='vehicle', id=r['vehicle_id'])])
                for r in plan['vehicle_timeline'] if r['type'] == 'EMPTY_MOVE']
    return actions


def _segment_key(a):
    return 'timeline/' + a['id'] if a['type'] == 'EMPTY_MOVE' else a['id']


def validate_input(instance, plan, config, *, max_events=100000):
    """Reject unsupported combinations before any output is written."""
    from fms.simulation.perturbations import PerturbationConfig
    from fms.simulation.spacetime_replay import verify_bundle
    if type(plan) is not dict or plan.get('model_profile') != 'FLEET_SPATIAL':
        raise ValueError('controller plan execution requires a FLEET_SPATIAL plan')
    config = PerturbationConfig.model_validate(config)
    if config.fail_action_type is not None:
        raise ValueError('adapter failures over a supplied plan are unsupported (fail_action_type)')
    if config.job_cancelled:
        raise ValueError('JOB_CANCELLED over a supplied plan is replanning and is unsupported (job_cancelled)')
    if config.new_job:
        raise ValueError('NEW_JOB over a supplied plan is replanning and is unsupported (new_job)')
    report = verify_bundle(instance, plan, code_snapshot=plan.get('code_snapshot'), max_events=max_events)['report']
    if not report['executable']:
        raise ValueError('plan is not executable: ' + str(report['diagnostics'][:3]))
    ids = [a['id'] for a in plan_actions(plan)]
    if len(ids) != len(set(ids)):
        raise ValueError('plan action and EMPTY_MOVE row identifiers must be distinct')
    return config


class PlanExecution:
    def __init__(self, instance, plan, config):
        self.instance = instance
        self.plan = plan
        self.c = Controller(instance, config, code_snapshot=plan['code_snapshot'])
        self.c.engine.trace.plan_hash = plan_digest(plan)
        self.segments = {}
        for s in plan['trajectories']:
            if s.get('action_id'):
                self.segments.setdefault(s['action_id'], []).append(s)
        self.pending = sorted(plan_actions(plan), key=lambda a: (a['start'], a['id']))
        self.planned_start = {a['id']: a['start'] for a in self.pending}
        self.planned_end = {a['id']: a['end'] for a in self.pending}
        self.active = {}

    # --- bookkeeping -----------------------------------------------------
    def _moving(self):
        return [a for a in self.active.values() if a['type'] in MOVES]

    def _route(self, a, ordinal):
        """Realized segments of ``a``: the nominal ones translated to its actual start (no
        translation without a shift), then a seeded transport delay holds the vehicle at its
        origin first."""
        from fms.simulation.perturbations import realize_movement
        delta = a['start'] - self.planned_start[a['id']]
        nominal = [dict(s, start=s['start'] + delta, end=s['end'] + delta) if delta else s
                   for s in sorted(self.segments.get(_segment_key(a), []), key=lambda s: (s['start'], s['end']))]
        return realize_movement(self.c.config, a, nominal, ordinal)

    def _movement(self, a):
        """Realized segments of a started action."""
        from fms.simulation.perturbations import realization_ordinals
        # Called for started actions only: their ordinal is fixed by the physical start order.
        ordinal = realization_ordinals(self.c.engine.trace.events).get(a['id']) if self.c.config.realization_key == 'job_sequence' else None
        return self._route(a, ordinal)

    def _observe(self):
        c = self.c
        c.pending_segments = [s for a in self._moving() for s in self._movement(a)]
        c.capture()
        c.pending_segments = []
        c.deliver()

    def _finish(self, a, before):
        """Record a completed vehicle action exactly as Controller.finish_active does."""
        c = self.c; vid = a.get('vehicle_id')
        if not vid:
            return
        segments = self._movement(a)
        if a['type'] not in MOVES:
            # A delayed service holds its stationary dock pose until its real end.
            if segments and segments[-1]['end'] != a['end']:
                segments[-1]['end'] = a['end']
            origin = destination = before.vehicles[vid]['location']
        elif a['type'] == 'MOVE':
            origin = {'kind': 'dock', 'id': a['origin_dock_id']}; destination = {'kind': 'dock', 'id': a['destination_dock_id']}
        else:
            origin = a['origin']; destination = a['destination']
        c.paths.extend(segments)
        own = sorted([s for s in c.paths if s['vehicle_id'] == vid], key=lambda s: (s['start'], s['end']))
        if own:
            c.positions[vid] = list(own[-1]['end_position']); c.yaws[vid] = own[-1]['end_yaw']
        c.timelines.append(dict(id=a['id'], type=a['type'], vehicle_id=vid, mission_id=a.get('mission_id'),
                                action_id=a['id'] if a['type'] != 'EMPTY_MOVE' else None, start=a['start'], end=a['end'],
                                origin=deepcopy(origin), destination=deepcopy(destination),
                                loaded=a['type'] in {'MOVE', 'D', 'D_sink'}))

    def _step(self, t, starts):
        """One transactional tick: complete due actions, then start the planned batch."""
        c = self.c; e = c.engine; before = deepcopy(e.state)
        commands = []
        for a in starts:
            command = HardwareCommand(order_id='order/' + a['id'], action_id=a['id'], kind=a['type'], issued_at=a['start'],
                                      resource_ids=[r['kind'] + ':' + r['id'] for r in a['resources']], payload=deepcopy(a))
            c.hardware.submit(command, now=t)
            if c.config.duplicate_submit:
                ack = c.hardware.submit(command, now=t)
                c.retries.append(dict(order_id=command.order_id, timestamp=t, reason='duplicate', reconciled_status=ack.status))
            commands.append(command)
        e.advance(t, starts)
        ended = [a for a in self.active.values() if a['end'] == t]
        for a in sorted(ended, key=lambda a: a['id']):
            c.hardware.complete('order/' + a['id'], now=t)
            del self.active[a['id']]
            self._finish(a, before)
        for a, command in zip(starts, commands):
            c.hardware.start(command.order_id, now=t)
            if a['end'] == a['start']:
                c.hardware.complete(command.order_id, now=t)
                self._finish(a, before)
            else:
                self.active[a['id']] = a
            if c.config.lost_ack:
                # The start acknowledgement is lost; resubmission reconciles, never restarts.
                ack = c.hardware.submit(command, now=t)
                c.retries.append(dict(order_id=command.order_id, timestamp=t, reason='ack_lost', reconciled_status=ack.status))
        self._observe()

    def _hold(self, t, reason, violation=None):
        """Non-preemptive SAFE_STOP: no new start; begun actions end at their real end.

        If the engine rejects a drain tick (``Violation``; ``Engine.advance`` is
        transactional), draining stops at the last accepted state: unfinished
        actions stay active and the diagnostic is recorded. Whether the retained
        state is safe is decided later by ``verify_hold``, never here.
        """
        c = self.c
        record = dict(timestamp=t, reason=reason, state=c.engine.state.export(), nonpreemptive=True)
        c.pending_segments = [s for a in self._moving() for s in self._movement(a)]
        record['poses'] = c.poses()
        c.pending_segments = []
        c.safe_stops.append(record)
        while self.active and violation is None:
            try:
                self._step(min(a['end'] for a in self.active.values()), [])
            except Violation as exc:
                violation = exc.diagnostic
        if violation is not None:
            record['engine_violation'] = dict(violation)
            record['reason'] += (f'; drain rejected by the engine: {violation["code"]} {violation["detail"]} '
                                 f'(action {violation["action_id"]}, resource {violation["resource_id"]}, '
                                 f't={violation["timestamp"]})')
        record.update(drained=not self.active, drained_at=c.engine.state.timestamp,
                      retained_state=c.engine.state.export())

    def _prepare(self, batch):
        """Realized durations of a batch; with job_sequence an earlier member of the batch
        with the same owner and type counts as started before (batch order: start, id)."""
        c = self.c
        if c.config.realization_key != 'job_sequence':
            return [c.prepare(a) for a in batch]
        from fms.simulation.perturbations import realization_owner
        out = []
        for a in batch:
            same = sum(1 for b in out if (realization_owner(b), b['type']) == (realization_owner(a), a['type']))
            out.append(c.prepare(a, c.engine.next_ordinal(a) + same))
        return out

    # --- main loop -------------------------------------------------------
    def run(self):
        c = self.c; e = c.engine
        e.check_conservation({'id': 'initial_state', 'job_id': 'all'})
        self._observe()
        while self.pending or self.active:
            ticks = [a['start'] for a in self.pending[:1]] + [a['end'] for a in self.active.values()]
            ticks += [self.planned_end[a['id']] for a in self.active.values()]
            t = min(ticks)
            late = sorted(a['id'] for a in self.active.values() if self.planned_end[a['id']] == t and a['end'] > t)
            if late:
                violation = None
                if t > e.state.timestamp:
                    try:
                        self._step(t, [])
                    except Violation as exc:
                        violation = exc.diagnostic
                late_action = self.active[late[0]]
                return self._hold(t, f'PLAN_DEVIATION: action {late[0]} still running at its planned end {t} '
                                     f'(actual end {late_action["end"]}); no new action starts, begun work drains',
                                  violation)
            starts = self._prepare([a for a in self.pending if a['start'] == t])
            try:
                self._step(t, starts)
            except Violation as exc:
                diagnostic = exc.diagnostic
                return self._hold(e.state.timestamp, f'PLAN_EXECUTION_REJECTED: {diagnostic["code"]} {diagnostic["action_id"]}')
            started = {a['id'] for a in starts}
            self.pending = [a for a in self.pending if a['id'] not in started]
        return None


class NominalOrderInterlock:
    """Start interlock of S0 under uncertainty (D-04, amendment P13-T07d2).

    Occupations: each AMR runs through W0, A1, W1, ..., An, Wn, where Ak is a
    physical action (movement or dock service, with its nominal swept route) and
    Wk the stationary wait after it (W0: initial pose; Wn: final parking to H).
    Two occupations of different AMRs conflict when their swept disks intersect
    regardless of time (``fms.validation.spatial`` distances) or they hold the same
    dock or parking. (a) Nominal spatial order: for a conflicting pair that is
    disjoint in time in the nominal plan, the later one is entered only after the
    earlier one has been left (its AMR entered its next occupation). Starting Ak
    enters Ak and, at its end, Wk, so both must be cleared. (c) A movement starts
    only if, for every transport delay allowed by the DECLARED distribution, its
    route (nominal, translated to now) is clear of the routes already committed
    (started movements, realized) and of every AMR held still at its current pose
    until all those routes end: no bet on another AMR leaving in time. Only the
    nominal plan, the observed physical state, started actions and declared
    distributions are read (b); never a seed, a case or a realized duration of an
    unfinished action.
    """
    def __init__(self, instance, plan, actions, segments):
        from fms.validation.spatial import TOL, _segments_distance
        self.instance = instance; self.segments = segments
        self.radius = {v.id: v.profile.radius + v.profile.margin for v in instance.vehicles}
        self.tol = max(TOL, getattr(getattr(instance, 'spatial_config', None), 'tolerance', TOL))
        docks = {('dock', d.id) for d in instance.docks} | {('parking', p.id) for p in instance.parking_slots}
        self.items = {}; self.index = {}
        for v in instance.vehicles:
            own = sorted([a for a in actions if a.get('vehicle_id') == v.id], key=lambda a: (a['start'], a['end'], a['id']))
            ref = v.initial_location_ref
            place = (ref.kind, ref.id) if ref is not None and (ref.kind, ref.id) in docks else None
            pose = list(v.initial_position); start = 0; items = []
            for a in own:
                items.append(dict(kind='wait', start=start, end=a['start'], route=[(pose, pose)], place=place))
                route = sorted(segments.get(_segment_key(a), []), key=lambda s: (s['start'], s['end']))
                self.index[a['id']] = (v.id, len(items))
                if a['type'] in MOVES:
                    end = a['destination'] if a['type'] == 'EMPTY_MOVE' else dict(kind='dock', id=a['destination_dock_id'])
                    place = (end['kind'], end['id']) if (end['kind'], end['id']) in docks else None
                    service = None
                else:
                    service = place = next((('dock', r['id']) for r in a['resources'] if r['kind'] == 'dock'), place)
                items.append(dict(kind='action', id=a['id'], start=a['start'], end=a['end'], place=service,
                                  route=[(s['start_position'], s['end_position']) for s in route] or [(pose, pose)]))
                if route:
                    pose = list(route[-1]['end_position'])
                start = a['end']
            items.append(dict(kind='wait', start=start, end=instance.horizon, route=[(pose, pose)], place=place))
            self.items[v.id] = items

        def conflict(x, y, threshold):
            if x['place'] is not None and x['place'] == y['place']:
                return True
            return any(_segments_distance(p, q, r, s) <= threshold + self.tol for p, q in x['route'] for r, s in y['route'])
        # preds[(vid, k)]: occupations of other AMRs that must be left before occupation k is entered.
        self.preds = {(v, k): [] for v, items in self.items.items() for k in range(len(items))}
        vids = sorted(self.items)
        for n, v in enumerate(vids):
            for w in vids[n + 1:]:
                threshold = self.radius[v] + self.radius[w]
                for i, x in enumerate(self.items[v]):
                    for j, y in enumerate(self.items[w]):
                        before = x['end'] <= y['start'] and not y['end'] <= x['start']
                        after = y['end'] <= x['start'] and not x['end'] <= y['start']
                        if (before or after) and conflict(x, y, threshold):
                            if before:
                                self.preds[(w, j)].append((v, i))
                            else:
                                self.preds[(v, i)].append((w, j))

    def _left(self, run, vid, k, started):
        """True once AMR ``vid`` has entered the occupation after ``k``."""
        items = self.items[vid]
        if k + 1 >= len(items):
            return False
        state = run.c.engine.state
        if items[k + 1]['kind'] == 'action':
            aid = items[k + 1]['id']
            return aid in started or aid in state.active or aid in state.completed
        return items[k]['id'] in state.completed

    def _variants(self, run, a, t):
        """Possible routes of movement ``a`` started at ``t``: nominal translated, after any
        stationary hold allowed by the declared transport distribution (never the seeded one)."""
        rule = run.c.config.transport
        delta = t - run.planned_start[a['id']]
        nominal = [dict(s, start=s['start'] + delta, end=s['end'] + delta)
                   for s in sorted(self.segments.get(_segment_key(a), []), key=lambda s: (s['start'], s['end']))]
        out = []
        for d in range(rule.minimum, rule.maximum + 1):
            route = [dict(x, start=x['start'] + d, end=x['end'] + d) for x in nominal]
            if d and route:
                p = route[0]['start_position']
                route.insert(0, dict(start=t, end=t + d, start_position=p, end_position=p))
            out.append(route)
        return out

    def _clear(self, left, right, threshold):
        from fms.validation.spatial import _closest
        for a in left:
            for b in right:
                lo = max(a['start'], b['start']); hi = min(a['end'], b['end'])
                if lo <= hi and _closest(a, b, lo, hi)[0] <= threshold + self.tol:
                    return False
        return True

    def admits(self, run, a, t, batch):
        vid = a.get('vehicle_id')
        if vid is None:
            return True
        started = {b['id'] for b in batch}
        _, k = self.index[a['id']]
        for n in (k, k + 1):
            if not all(self._left(run, v, i, started) for v, i in self.preds[(vid, n)]):
                return False
        if a['type'] not in MOVES or not self.segments.get(_segment_key(a)):
            return True
        # Committed future of the other AMRs: started routes (realized), routes started in this
        # batch (every declared delay), and otherwise the current pose held still.
        others = {}
        for x in run._moving():
            others[x['vehicle_id']] = [run._movement(x)]
        for b in batch:
            if b['type'] in MOVES and self.segments.get(_segment_key(b)):
                others[b['vehicle_id']] = self._variants(run, b, t)
        mine = self._variants(run, a, t)
        until = max([t] + [s['end'] for routes in [mine, *others.values()] for r in routes for s in r])

        def padded(route, position):
            end = route[-1]['end'] if route else t
            pose = route[-1]['end_position'] if route else position
            return route + ([dict(start=end, end=until, start_position=pose, end_position=pose)] if until > end else [])
        for v in self.items:
            if v == vid:
                continue
            routes = [padded(r, None) for r in others[v]] if v in others else [padded([], run.c.positions[v])]
            threshold = self.radius[v] + self.radius[vid]
            for route in mine:
                own = padded(route, None)
                if not all(self._clear(own, other, threshold) for other in routes):
                    return False
        return True


class ShiftExecution(PlanExecution):
    """D-04 S0 (no replanning): right-shift of the nominal plan.

    Assignments, per-resource sequences and routes are kept; only start ticks move.
    At each event tick (candidates in (planned tick, id) order) a pending action
    starts only if (i) the tick is at or after its planned tick, (ii) every earlier
    action of each of its resources in the nominal order has ended, (iii) its
    predecessor in the physical chain of its piece has ended, (iv) the Engine
    accepts it and, when a duration perturbation is declared, the spatial interlock
    (``NominalOrderInterlock``, D-04 amendment P13-T07d2) admits it. Otherwise it
    waits and is retried at the next event. Begun actions are never rewritten
    (non-preemptive). If pending actions remain with no future event, the run holds:
    DEADLOCK when ``classify_dispatch_wait`` certifies it, else UNKNOWN. No search,
    no wall clock.
    """
    def __init__(self, instance, plan, config):
        super().__init__(instance, plan, config)
        self.status = None
        self.certificate = None
        self.order_wait = None
        self.nominal = plan
        order = lambda a: (a['start'], a['end'], a['id'])
        chains = {}
        for a in self.pending:
            for r in a['resources']:
                chains.setdefault((r['kind'], r['id']), []).append(a)
            if a.get('job_id') is not None:
                chains.setdefault(('job', a['job_id']), []).append(a)
        # Physical predecessors of each action: the previous one on each resource and on its piece.
        self.after = {a['id']: set() for a in self.pending}
        for rows in chains.values():
            rows = sorted(rows, key=order)
            for prev, a in zip(rows, rows[1:]):
                self.after[a['id']].add(prev['id'])
        # D-04 S0 (d): without any declared duration perturbation, start delay or path
        # block every duration is certain and the validated nominal plan certifies itself.
        cfg = self.c.config
        uncertain = (any(getattr(cfg, k).maximum > 0 for k in ('process', 'handling', 'transport'))
                     or bool(self.c.engine.windows()) or bool(self.c.blocks))
        self.interlock = NominalOrderInterlock(instance, plan, self.pending, self.segments) if uncertain else None

    def _route(self, a, ordinal):
        """As ``PlanExecution._route``; a movement without nominal segments (zero nominal
        duration) that the world lengthens with its seeded transport delay holds the AMR
        still at its current pose for the realized interval (D-04 S0, semantics 9), so the
        realized trajectory covers it exactly as ``realize_movement`` holds a routed one."""
        segments = super()._route(a, ordinal)
        if segments or a['type'] not in MOVES or a['end'] <= a['start']:
            return segments
        from fms.routing.reservations import stationary
        vid = a['vehicle_id']; loaded = a['type'] == 'MOVE'
        return [stationary(vid, self.c.positions[vid], self.c.yaws[vid], a['start'], a['end'], loaded=loaded,
                           action_id=_segment_key(a), job_id=a.get('job_id') if loaded else None, kind=a['type'])]

    def _trial(self, t, starts):
        """Copy of the Engine (full event prefix) advanced at ``t`` with ``starts``; raises Violation."""
        e = self.c.engine
        trial = copy(e); trial.state = deepcopy(e.state); trial.intervals = []
        trial.trace = e.trace.model_copy(update=dict(events=list(e.trace.events), snapshots=[], diagnostics=[]))
        trial.advance(t, starts)
        return trial

    def _select(self, t):
        """Batch that starts at ``t`` under conditions (i)-(iv)."""
        from fms.simulation.perturbations import realization_owner
        c = self.c; e = c.engine
        done = set(e.state.completed)
        keyed = c.config.realization_key == 'job_sequence'
        batch = []
        for a in self.pending:
            if a['start'] > t or not self.after[a['id']] <= done:
                continue
            if self.interlock is not None and not self.interlock.admits(self, a, t, batch):
                continue
            shifted = dict(deepcopy(a), start=t, end=t + a['end'] - a['start'])
            ordinal = None
            if keyed:
                ordinal = e.next_ordinal(shifted) + sum(
                    1 for b in batch if (realization_owner(b), b['type']) == (realization_owner(a), a['type']))
            prepared = c.prepare(shifted, ordinal) if keyed else c.prepare(shifted)
            try:
                self._trial(t, batch + [prepared])
            except Violation:
                continue
            batch.append(prepared)
        return batch

    def _next_event(self, t):
        """Next tick after ``t`` at which something can change, or None."""
        e = self.c.engine
        ticks = [a['end'] for a in self.active.values()]
        ticks += [a['start'] for a in self.pending if a['start'] > t]
        ticks += [w['end'] for w in e.windows() if w['end'] > t]
        ticks += [w.end for m in self.instance.machines for w in m.calendar if w.end > t]
        ticks = [x for x in ticks if t < x <= self.instance.horizon]
        return min(ticks) if ticks else None

    def _blocked(self, t):
        """No pending action can start and no event remains: certified DEADLOCK or UNKNOWN.

        When ``classify_dispatch_wait`` does not certify the stop, the S0/S2 policies also build an
        ``order_wait`` certificate (D-04, amendments P13-T09b/P13-T09c); ``execution_receipt`` publishes
        DEADLOCK only if ``verify_order_deadlock`` accepts it on the receipt's own checkpoint."""
        from fms.simulation.diagnostics import classify_dispatch_wait
        waiting = [a['id'] for a in self.pending]
        proof = classify_dispatch_wait(self.c.engine, waiting)
        self.status = 'DEADLOCK' if proof['status'] == 'DEADLOCK' else 'UNKNOWN'
        self.certificate = proof
        strategy = self._order_wait_strategy()
        if self.status != 'DEADLOCK' and strategy is not None and not self.active:
            self.order_wait = self._order_wait(strategy)
        self._hold(t, f'{self.status}: S0 right-shift cannot start any of {len(waiting)} pending actions '
                      f'(first {waiting[0]}) and no future event remains; '
                      + ('closed wait certified by classify_dispatch_wait' if self.status == 'DEADLOCK'
                         else 'not certified as a deadlock (not an infeasibility proof)'))

    # --- order_wait certificate (D-04, amendments P13-T09b and P13-T09c) -------
    ORDER_WAIT_SCOPE = {
        'S0': 'policy S0 (right-shift, no replanning): assignment, nominal order and routes fixed, no bets',
        'S2': 'policy S2 (local repair): assignment and nominal order fixed, only retiming',
        'S3': 'policy S3 (residual reoptimization): assignment and mission order fixed; detour to parking exhausted',
    }

    def _order_wait_strategy(self):
        """'S0', 'S2' or 'S3' for exactly ``ShiftExecution``, ``LocalRepairExecution`` or
        ``ReoptimizationExecution`` (P13-T09d); None for any other class."""
        from fms.simulation.local_repair import LocalRepairExecution
        from fms.simulation.reoptimization import ReoptimizationExecution
        return {ShiftExecution: 'S0', LocalRepairExecution: 'S2', ReoptimizationExecution: 'S3'}.get(type(self))

    def _order_wait_plan(self):
        """Plan the order of the stop is derived from: the nominal one for S0 and S2 (S2 only retimes);
        S3 overrides it with its current plan (P13-T09d)."""
        return self.nominal

    def _order_wait(self, strategy):
        """Certificate ``order_wait`` of the stop: the plan of ``_order_wait_plan`` (from which (i), (ii)
        and (a) are derived: the nominal one for S0/S2, the current one for S3), the engine state and one list of witnesses per pending
        physical action: (i)/(ii) unstarted immediate predecessors, (a) unmet nominal spatial order edges
        with their pending release, and, for a movement with neither, (c) clearance against each AMR held
        still whose pose its nominal swept route comes too close to (``fms.validation.spatial``)."""
        from fms.validation.spatial import _segments_distance
        st = self.c.engine.state
        pending = {a['id']: a for a in self.pending}
        source = self._order_wait_plan()
        nominal = sorted(plan_actions(source), key=lambda a: (a['start'], a['end'], a['id']))
        il = self.interlock
        witnesses = {}
        for aid in sorted(pending):
            a = pending[aid]
            mine = {(r['kind'], r['id']) for r in a['resources']}
            rows = []
            for q in sorted(self.after[aid] & set(pending)):
                shared = mine & {(r['kind'], r['id']) for r in pending[q]['resources']}
                rows.append(dict(kind='resource' if shared else 'chain', predecessor=q))
            vid = a.get('vehicle_id')
            if il is not None and vid is not None and aid in il.index:
                _, k = il.index[aid]
                edges = sorted({e for n in (k, k + 1) for e in il.preds[(vid, n)]})
                for v, i in edges:
                    if il._left(self, v, i, set()):
                        continue
                    items = il.items[v]
                    release = items[i + 1]['id'] if items[i + 1]['kind'] == 'action' else items[i]['id']
                    if release in pending:
                        rows.append(dict(kind='interlock', vehicle=v, occupation=i, release=release))
            segments = sorted(self.segments.get(_segment_key(a), []), key=lambda s: (s['start'], s['end']))
            if not rows and il is not None and vid is not None and a['type'] in MOVES and segments:
                route = [(s['start_position'], s['end_position']) for s in segments]
                for w in sorted(self.c.positions):
                    if w == vid or w not in il.radius:
                        continue
                    pose = list(self.c.positions[w])
                    if min(_segments_distance(pose, pose, x, y) for x, y in route) < il.radius[vid] + il.radius[w]:
                        nxt = next((b['id'] for b in nominal if b.get('vehicle_id') == w and b['id'] in pending), None)
                        rows.append(dict(kind='clearance', vehicle=w, release=nxt))
            witnesses[aid] = rows
        return dict(kind='order_wait', schema_version=1, strategy=strategy, tick=st.timestamp,
                    plan=deepcopy(source), plan_digest=plan_digest(source), completed=sorted(st.completed),
                    active=sorted(st.active), pending=sorted(pending), witnesses=witnesses,
                    scope=self.ORDER_WAIT_SCOPE[strategy])

    def _rejected(self, t, violation):
        self.status = 'UNKNOWN'
        self._hold(t, f'S0_EXECUTION_REJECTED: {violation["code"]} {violation["action_id"]}', violation)

    def run(self):
        c = self.c; e = c.engine
        e.check_conservation({'id': 'initial_state', 'job_id': 'all'})
        self._observe()
        t = e.state.timestamp
        while self.pending or self.active:
            starts = self._select(t) if self.pending else []
            if starts:
                try:
                    self._step(t, starts)
                except Violation as exc:
                    return self._rejected(e.state.timestamp, exc.diagnostic)
                started = {a['id'] for a in starts}
                self.pending = [a for a in self.pending if a['id'] not in started]
                continue  # a zero-duration start may enable another start at the same tick
            nxt = self._next_event(t)
            if nxt is None:
                return self._blocked(t)
            try:
                self._step(nxt, [])
            except Violation as exc:
                return self._rejected(e.state.timestamp, exc.diagnostic)
            t = nxt
        return None

    def terminal_plan(self):
        """Terminal plan rebuilt from the physical history, with the nominal action ids."""
        from fms.domain.spatial_solution import SpatialSolution
        from fms.routing.reservations import stationary
        from fms.routing.spatial_export import assemble
        from fms.simulation.engine import loc
        c = self.c; e = c.engine; instance = self.instance; plan = self.plan
        physical = {a['id']: a for a in e.intervals}
        actions = [dict(deepcopy(a), start=physical[a['id']]['start'], end=physical[a['id']]['end'])
                   for a in plan['actions']]
        rows = {r['action_id']: r['id'] for r in plan['vehicle_timeline'] if r.get('action_id')}
        timelines = [dict(deepcopy(r), id=rows.get(r['action_id'], r['id'])) for r in c.timelines if r['type'] != 'WAIT']
        paths = deepcopy(c.paths)
        # Stationary gaps (waits, unused vehicles, terminal dwell), as the local dispatcher fills them.
        for v in instance.vehicles:
            entries = sorted([x for x in timelines if x['vehicle_id'] == v.id], key=lambda x: (x['start'], x['end']))
            cursor = 0; where = v.initial_location_ref.model_dump() if v.initial_location_ref else loc('initial', v.id)
            pos = list(v.initial_position); yaw = v.initial_yaw; loaded = False; job_id = None
            for row in entries + [dict(start=instance.horizon, end=instance.horizon, type='SENTINEL')]:
                if row['start'] > cursor:
                    timelines.append(dict(id=f'wait/{v.id}/{cursor}', type='WAIT', vehicle_id=v.id, mission_id=None,
                                          action_id=None, start=cursor, end=row['start'], origin=deepcopy(where),
                                          destination=deepcopy(where), loaded=loaded))
                    paths.append(stationary(v.id, pos, yaw, cursor, row['start'], loaded=loaded, job_id=job_id))
                if row['type'] == 'SENTINEL':
                    break
                where = row['destination']; cursor = row['end']
                own = [s for s in c.paths if s['vehicle_id'] == v.id and s['end'] == cursor and s['start'] >= row['start']]
                if own:
                    pos = own[-1]['end_position']; yaw = own[-1]['end_yaw']
                if row['type'] in {'C', 'C_source'}:
                    loaded = True; job_id = physical[row['action_id']]['job_id']
                elif row['type'] in {'D', 'D_sink'}:
                    loaded = False; job_id = None
        derived = {'actions', 'assignments', 'resource_reservations', 'terminal_states', 'vehicle_sequences',
                   'vehicle_timeline', 'vehicle_reservations', 'vehicle_terminal_states', 'trajectories',
                   'movement_objective', 'validation_report', 'execution_profile', 'optimization_passes'}
        result = {k: deepcopy(v) for k, v in plan.items() if k not in derived}
        # An executed history is a feasible incumbent with a trivial bound, never a solver certificate;
        # it is attested by verify_execution on its bundle, not by the nominal validation report.
        heuristic = plan['method'] != 'joint_cp_sat'
        result.update(status='FEASIBLE', objective=max(a['end'] for a in actions if a['type'] == 'D_sink'),
                      best_bound=0.0, gap=1.0, solver_invoked=False, lexicographic_optimal=False,
                      method=plan['method'] if heuristic else 'local_dispatch',
                      metadata=dict(deepcopy(plan.get('metadata', {})), bound_kind='trivial_nonnegative',
                                    execution=dict(strategy='S0_right_shift', nominal_plan_hash=plan_digest(plan),
                                                   nominal_method=plan['method'])))
        terminal = assemble(instance, actions, deepcopy(plan['assignments']), deepcopy(plan['vehicle_sequences']),
                            sorted(timelines, key=lambda x: (x['vehicle_id'], x['start'], x['end'])),
                            sorted(paths, key=lambda x: (x['vehicle_id'], x['start'], x['end'])), **result)
        return SpatialSolution.model_validate(terminal.model_dump()).model_dump(mode='json')


def run_plan(instance, plan, config=None, *, max_events=100000, on_deviation='hold'):
    """Execute ``plan`` under the seeded scenario; returns a receipt for export_run.

    ``on_deviation``: 'hold' (default) stops at the first deviation (SAFE_STOP);
    'shift' runs D-04 S0, the right-shift of the nominal plan (``ShiftExecution``).
    """
    if on_deviation not in ('hold', 'shift'):
        raise ValueError(f"on_deviation must be 'hold' or 'shift', got {on_deviation!r}")
    validate_input(instance, plan, {} if config is None else config, max_events=max_events)
    shift = on_deviation == 'shift'
    run = (ShiftExecution if shift else PlanExecution)(instance, plan, {} if config is None else config)
    run.run()
    return execution_receipt(instance, plan, run, shift=shift)


def execution_receipt(instance, plan, run, *, shift):
    """Receipt of a finished execution ``run`` (as ``run_plan``); ``shift``: a ``ShiftExecution`` (or
    subclass) with terminal plan and honest DEADLOCK/UNKNOWN hold, else a 'hold' ``PlanExecution``."""
    from fms.validation.perturbations import verify_execution, verify_hold
    c = run.c
    receipt = dict(method='plan_execution', plan_hash=plan_digest(plan), diagnostics=[], executable=False)
    if shift:
        receipt['on_deviation'] = 'shift'
    if not c.safe_stops:
        terminal = run.terminal_plan() if shift else plan
        bundle = c.bundle(terminal)
        bundle['report'] = verify_execution(instance, bundle)
        c.final_bundle = bundle
        executable = bundle['report']['executable']
        receipt.update(status='FEASIBLE' if executable else 'INVALID', executable=executable, bundle=bundle,
                       plan=terminal, diagnostics=list(bundle['report']['diagnostics']))
        if shift:
            receipt['terminal_plan_hash'] = plan_digest(terminal)
        if executable:
            receipt['metrics'] = c.metrics(terminal)
    elif shift:
        receipt.update(status=run.status, diagnostics=[c.safe_stops[-1]['reason']])
        if run.certificate is not None:
            receipt['certificate'] = run.certificate
    else:
        receipt.update(status='SAFE_STOP', diagnostics=[c.safe_stops[-1]['reason']])
    receipt.update(config=c.config.model_dump(mode='json'), actual_trace=c.engine.trace.model_dump(mode='json'),
                   observations=c.vision.history(), pending_observations=c.pending_observations,
                   commands=c.hardware.commands(), acknowledgements=c.hardware.history(), replans=c.replans,
                   safe_stops=c.safe_stops, checkpoints=c.checkpoints, retries=c.retries)
    # Checkpoint of the last engine-accepted state; moves still active (unsafe hold) keep their segments.
    c.pending_segments = [s for a in run._moving() for s in run._movement(a)]
    receipt['checkpoint'] = c.checkpoint()
    c.pending_segments = []
    order_wait = getattr(run, 'order_wait', None) if shift else None
    if order_wait is not None and receipt['status'] == 'UNKNOWN':
        # DEADLOCK only if the independent checker accepts the certificate on this receipt's checkpoint.
        from fms.validation.order_deadlock import verify_order_deadlock
        if verify_order_deadlock(instance, order_wait, receipt['checkpoint']).get('valid') is True:
            receipt['custody_certificate'] = receipt.pop('certificate', None)
            receipt.update(status='DEADLOCK', certificate=order_wait, diagnostics=[
                f'DEADLOCK: {order_wait["scope"]}; none of the {len(order_wait["pending"])} pending actions can '
                f'start at tick {order_wait["tick"]} and nothing is in progress or due; closed order wait accepted '
                f'by verify_order_deadlock (certificate order_wait). A stop of the policy, not a statement '
                f'about the instance'])
    if receipt['status'] != 'FEASIBLE':
        receipt['actual_trace']['status'] = receipt['status']
    # S0 (semantics 6): every action executed but the bundle rejected is INVALID, not a hold.
    if receipt['status'] != 'FEASIBLE' and not (shift and not c.safe_stops):
        receipt['safe_stop_report'] = verify_hold(instance, receipt['checkpoint'])
        if not receipt['safe_stop_report']['valid']:
            receipt['status'] = receipt['actual_trace']['status'] = 'SAFE_STOP_FAILED'
            receipt['diagnostics'].extend(receipt['safe_stop_report']['diagnostics'])
    return receipt
