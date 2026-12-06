"""Simulated controller execution of a supplied FLEET_SPATIAL plan (no replanning).

Every plan action, and every EMPTY_MOVE row of ``vehicle_timeline`` (physical id =
row id, the convention of ``fms.validation.perturbations.verify_execution``),
starts in the controller's Engine exactly at its planned tick with its seeded
real duration. Simultaneous actions run simultaneously. If an action is still
running at its planned end, that is a plan deviation: no new action starts,
begun work drains non-preemptively and the controller holds (SAFE_STOP), or, if
the engine or verify_hold rejects the retained state, SAFE_STOP_FAILED. No
action is ever retimed or rerouted here. No hardware is contacted.
"""
from copy import deepcopy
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
        self.planned_end = {a['id']: a['end'] for a in self.pending}
        self.active = {}

    # --- bookkeeping -----------------------------------------------------
    def _moving(self):
        return [a for a in self.active.values() if a['type'] in MOVES]

    def _movement(self, a):
        """Realized segments: a seeded transport delay holds the vehicle at its origin first."""
        from fms.simulation.perturbations import realize_movement
        from fms.simulation.perturbations import realization_ordinals
        nominal = sorted(self.segments.get(_segment_key(a), []), key=lambda s: (s['start'], s['end']))
        # Called for started actions only: their ordinal is fixed by the physical start order.
        ordinal = realization_ordinals(self.c.engine.trace.events).get(a['id']) if self.c.config.realization_key == 'job_sequence' else None
        return realize_movement(self.c.config, a, nominal, ordinal)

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


def run_plan(instance, plan, config=None, *, max_events=100000):
    """Execute ``plan`` under the seeded scenario; returns a receipt for export_run."""
    from fms.validation.perturbations import verify_execution, verify_hold
    validate_input(instance, plan, {} if config is None else config, max_events=max_events)
    run = PlanExecution(instance, plan, {} if config is None else config)
    run.run()
    c = run.c
    receipt = dict(method='plan_execution', plan_hash=plan_digest(plan), diagnostics=[], executable=False)
    if not c.safe_stops:
        bundle = c.bundle(plan)
        bundle['report'] = verify_execution(instance, bundle)
        c.final_bundle = bundle
        executable = bundle['report']['executable']
        receipt.update(status='FEASIBLE' if executable else 'INVALID', executable=executable, bundle=bundle,
                       plan=plan, diagnostics=list(bundle['report']['diagnostics']))
        if executable:
            receipt['metrics'] = c.metrics(plan)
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
