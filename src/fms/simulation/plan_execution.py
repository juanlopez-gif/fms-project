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


class ShiftExecution(PlanExecution):
    """D-04 S0 (no replanning): right-shift of the nominal plan.

    Assignments, per-resource sequences and routes are kept; only start ticks move.
    At each event tick (candidates in (planned tick, id) order) a pending action
    starts only if (i) the tick is at or after its planned tick, (ii) every earlier
    action of each of its resources in the nominal order has ended, (iii) its
    predecessor in the physical chain of its piece has ended, (iv) the Engine
    accepts it and, for a movement, its realized route (the nominal one translated
    in time, with the seeded transport hold) passes ``check_prefix_geometry`` against
    the committed routes and the waiting poses. Otherwise it waits and is retried at
    the next event. Begun actions are never rewritten (non-preemptive). If pending
    actions remain with no future event, the run holds: DEADLOCK when
    ``classify_dispatch_wait`` certifies it, else UNKNOWN. No search, no wall clock.
    """
    def __init__(self, instance, plan, config):
        super().__init__(instance, plan, config)
        self.status = None
        self.certificate = None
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
        from fms.validation.perturbations import check_prefix_geometry
        c = self.c; e = c.engine
        done = set(e.state.completed)
        keyed = c.config.realization_key == 'job_sequence'
        batch = []; routes = []
        for a in self.pending:
            if a['start'] > t or not self.after[a['id']] <= done:
                continue
            shifted = dict(deepcopy(a), start=t, end=t + a['end'] - a['start'])
            ordinal = None
            if keyed:
                ordinal = e.next_ordinal(shifted) + sum(
                    1 for b in batch if (realization_owner(b), b['type']) == (realization_owner(a), a['type']))
            prepared = c.prepare(shifted, ordinal) if keyed else c.prepare(shifted)
            try:
                trial = self._trial(t, batch + [prepared])
            except Violation:
                continue
            route = []
            if prepared['type'] in MOVES and prepared['end'] > prepared['start']:
                route = self._route(prepared, ordinal)
                committed = [s for x in self._moving() for s in self._movement(x)]
                try:
                    check_prefix_geometry(self.instance, dict(
                        trace=trial.trace.model_dump(mode='json'), state=trial.state.export(), paths=c.paths,
                        timelines=c.timelines, pending_segments=committed + routes + route, yaws=c.yaws))
                except ValueError:
                    continue
            batch.append(prepared); routes += route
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
        """No pending action can start and no event remains: certified DEADLOCK or UNKNOWN."""
        from fms.simulation.diagnostics import classify_dispatch_wait
        waiting = [a['id'] for a in self.pending]
        proof = classify_dispatch_wait(self.c.engine, waiting)
        self.status = 'DEADLOCK' if proof['status'] == 'DEADLOCK' else 'UNKNOWN'
        self.certificate = proof
        self._hold(t, f'{self.status}: S0 right-shift cannot start any of {len(waiting)} pending actions '
                      f'(first {waiting[0]}) and no future event remains; '
                      + ('closed wait certified by classify_dispatch_wait' if self.status == 'DEADLOCK'
                         else 'not certified as a deadlock (not an infeasibility proof)'))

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
    from fms.validation.perturbations import verify_execution, verify_hold
    if on_deviation not in ('hold', 'shift'):
        raise ValueError(f"on_deviation must be 'hold' or 'shift', got {on_deviation!r}")
    validate_input(instance, plan, {} if config is None else config, max_events=max_events)
    shift = on_deviation == 'shift'
    run = (ShiftExecution if shift else PlanExecution)(instance, plan, {} if config is None else config)
    run.run()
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
    if receipt['status'] != 'FEASIBLE':
        receipt['actual_trace']['status'] = receipt['status']
        receipt['safe_stop_report'] = verify_hold(instance, receipt['checkpoint'])
        if not receipt['safe_stop_report']['valid']:
            receipt['status'] = receipt['actual_trace']['status'] = 'SAFE_STOP_FAILED'
            receipt['diagnostics'].extend(receipt['safe_stop_report']['diagnostics'])
    return receipt
