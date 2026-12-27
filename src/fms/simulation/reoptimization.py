"""D-04 S3: residual CP-SAT reoptimization loop (P13-T07h, amendment P13-T07h of D-04).

S3 runs the S2 execution (``LocalRepairExecution``: the S0 execution with start conditions, spatial
interlock, rebuilt terminal plan and honest DEADLOCK/UNKNOWN hold, over a CURRENT PLAN that starts as a copy
of the nominal one) with the same triggers as S2 (windows/blocks at their start tick, DEVIATION of early ends
and overruns, same order and same stepping ticks). Only the response differs: instead of an affected set and
a local retiming, all the triggers of a tick go together into ONE call to
``fms.scheduling.residual.solve_residual`` on the current plan with the causal prefix of the Engine trace.

Reoptimization at a tick ``t`` with triggers (after the world step to ``t``, before selecting its starts):
``n = len(engine.trace.events)``; ``events`` = START/END events of ``trace.events[:n]``; ``started`` = ids
with a START among them (sorted). After ``max_reoptimizations`` calls -> SKIPPED (MAX_REOPTIMIZATIONS); within
``MIN_REOPT_GAP`` ticks of the last call -> SKIPPED (MIN_GAP); no call in both cases. Otherwise the status is
``out['status']`` of the residual, never reinterpreted (never read from the embedded plan). OPTIMAL/FEASIBLE
-> adopted: the current plan becomes the residual plan, the pending actions take its ticks, and their start
precedences (per resource and piece chain) and the spatial interlock are derived from the current plan.
INFEASIBLE (only for the published ``scope``), UNKNOWN and MODEL_INVALID -> not adopted, current plan
unchanged; the execution goes on and, if it cannot complete, ends in the honest S0 hold.

STALL (D-04, amendment P13-T09, decision S3; P13-T09d): when at a tick ``t`` no pending action can start,
nothing is running and no future event remains (the stop of S0), S3 builds the ``order_wait`` certificate on
the current plan and tries ONE detour per tick (at most ``MAX_STALL_REOPTIMIZATIONS`` per execution, apart
from the ``max_reoptimizations`` trigger calls): the first AMR (by id) of the closed set that is empty, held
at a dock and whose next pending action is an EMPTY_MOVE leaving that dock; the first free parking (by route
duration, then id) that no other AMR occupies or reaches in a pending action; that EMPTY_MOVE row becomes two
rows (dock -> parking, parking -> original destination) routed with ``fms.routing.reservations.route``
(the first leg against the AMRs held still, the second against the committed trajectories, with a
deterministic work budget); every other pending action is shifted by the same amount so the order of the
current plan is kept. ``solve_residual`` retimes it; the result is adopted only if it is OPTIMAL/FEASIBLE
(validated by the residual) and ``verify_order_deadlock`` does not accept the closed wait derived from it at
``t`` (some pending action is uncovered or a planned start lies ahead). Otherwise nothing changes and the run
ends in the S0 stop with the ``order_wait`` certificate of the current plan (strategy S3).

Records go to ``receipt['replans']`` only, never to ``Controller.replans`` (bundle/checkpoint). No wall clock
(the budget is CP-SAT's deterministic time, one worker, fixed seed, and the route work counter) and no
randomness.

DECISION COST AND TRIGGERS, rule v1 (P17-T04, fixed before measuring). ``replan`` is None or a dict with keys
only from {'trigger', 'threshold', 'period', 'decision_ticks'}; normalized: ``trigger`` in ('all', 'event',
'periodic') (default 'all'); ``decision_ticks`` int (not bool) >= 0 (default 0); ``threshold`` int >= 1,
required with 'event' and forbidden (None) otherwise; ``period`` int >= 1, required with 'periodic' and
forbidden otherwise. Anything else raises ValueError before running. ``replan=None`` is the behaviour above,
byte for byte (no new keys). With ``replan`` given, ``receipt['replan_config']`` is the normalized dict and:

- Every record also has ``decided_at = t`` and ``effective_at``. Order of checks at a tick ``t`` with
  triggers: a decision in progress -> SKIPPED (DECISION_IN_PROGRESS), no call; else MAX_REOPTIMIZATIONS and
  MIN_GAP as above; else the same ``solve_residual`` call as above (same prefix, tick, budget and seed). If
  OPTIMAL/FEASIBLE: ``effective_at = t + decision_ticks``; with ``decision_ticks == 0`` it is adopted at once
  (``started_during = []``); otherwise the record stays ``adopted=False, changes={}`` and the decision is in
  progress. In any other case ``effective_at = None`` and nothing is adopted. The execution steps to
  ``effective_at``; at the first tick ``>= effective_at``, after the world step and BEFORE that tick's
  triggers and starts: ``started_during`` = ids started since the decision (sorted), ``adopted=True``,
  ``changes`` = the adoption against the then current plan (started actions are never retimed). Meanwhile the
  execution goes on with the current plan; nothing is adopted before ``effective_at``. A run that ends with a
  decision in progress marks it ``reason='ENDED_BEFORE_EFFECT'`` (adopted False, changes {}).
- Triggers: 'all' = the S2 triggers above. 'event' = windows/blocks at their start tick and, among the
  DEVIATIONs, only overruns: for a running action with ``estimated_end = t + 1``, ``lateness = (t + 1) -
  (physical start + (end - start) of the current plan)``; it fires (with the added key ``lateness``) the first
  time ``lateness >= threshold``, once per action; early ends never fire. The S2 estimate bookkeeping is
  unchanged. 'periodic' = at each tick ``t = k * period`` (k >= 1) the only trigger is ``{'kind': 'PERIODIC',
  'tick': t}``; windows, blocks and deviations do not fire; while actions are pending or running the execution
  steps to every multiple of ``period`` <= horizon. STALL is unchanged: instant and outside the triggers.
"""
from copy import deepcopy
from fms.scheduling.residual import solve_residual
from fms.simulation.local_repair import LocalRepairExecution
from fms.simulation.plan_execution import (NominalOrderInterlock, _segment_key, execution_receipt, plan_actions,
                                           validate_input)
from fms.validation.spacetime import plan_digest

MAX_REOPTIMIZATIONS = 20      # solver calls per execution (D-04 §Evaluación)
MIN_REOPT_GAP = 1             # minimum ticks between calls: at most one call per tick (D-04 §S3)
MAX_DETERMINISTIC_TIME = 10.0 # CP-SAT deterministic budget per call
SEED = 0
ADOPTABLE = ('OPTIMAL', 'FEASIBLE')
MAX_STALL_REOPTIMIZATIONS = 5 # STALL records per execution, at most one per tick (D-04 §S3, amendment P13-T09)
STALL_ROUTE_SECONDS = 10.0    # work budget (nominal seconds of fms.routing.work_budget) of each detour route
OPEN_WAIT = {'ORDER_WAIT_UNCOVERED', 'ORDER_WAIT_FUTURE_EVENT'}
REPLAN_KEYS = ('trigger', 'threshold', 'period', 'decision_ticks')
REPLAN_TRIGGERS = ('all', 'event', 'periodic')


def normalize_replan(replan):
    """None, or the normalized replan dict of rule v1 (module docstring); ValueError for anything else."""
    if replan is None:
        return None
    if type(replan) is not dict or set(replan) - set(REPLAN_KEYS):
        raise ValueError(f'invalid replan {replan!r}: expected None or a dict with keys from {REPLAN_KEYS}')
    out = dict(trigger=replan.get('trigger', 'all'), threshold=replan.get('threshold'), period=replan.get('period'),
               decision_ticks=replan.get('decision_ticks', 0))
    positive = lambda v, low: type(v) is int and v >= low
    if out['trigger'] not in REPLAN_TRIGGERS:
        raise ValueError(f"invalid replan trigger {out['trigger']!r}; expected one of {REPLAN_TRIGGERS}")
    if not positive(out['decision_ticks'], 0):
        raise ValueError(f"replan decision_ticks must be an int >= 0, got {out['decision_ticks']!r}")
    for key, trigger in (('threshold', 'event'), ('period', 'periodic')):
        if out['trigger'] == trigger and not positive(out[key], 1):
            raise ValueError(f'replan trigger {trigger!r} needs {key} int >= 1, got {out[key]!r}')
        if out['trigger'] != trigger and out[key] is not None:
            raise ValueError(f'replan {key} is only allowed with trigger {trigger!r}')
    return out


class ReoptimizationExecution(LocalRepairExecution):
    """S2 execution and triggers; each tick with triggers answers with one residual CP-SAT call (D-04 S3)."""

    def __init__(self, instance, plan, config, *, max_deterministic_time=MAX_DETERMINISTIC_TIME,
                 max_reoptimizations=MAX_REOPTIMIZATIONS, replan=None):
        super().__init__(instance, plan, config)
        self.max_deterministic_time = max_deterministic_time
        self.max_reoptimizations = max_reoptimizations
        self.calls = 0
        self.last_call = None
        self.stall_ticks = []
        self.replan = normalize_replan(replan)
        self.inflight = None        # (effective_at, record, residual plan) of the decision in progress
        self.event_fired = set()    # actions whose overrun already fired the event trigger

    # --- triggers (P17-T04, rule v1) --------------------------------------------
    def _early(self, t, ended):
        out = super()._early(t, ended)
        return out if self.replan is None or self.replan['trigger'] == 'all' else []

    def _triggers(self, t):
        if self.replan is None or self.replan['trigger'] == 'all':
            return super()._triggers(t)
        if self.replan['trigger'] == 'periodic':
            super()._triggers(t)    # same S2 bookkeeping (windows fired, estimated ends); none of them fires
            return [dict(kind='PERIODIC', tick=t)] if t > 0 and t % self.replan['period'] == 0 else []
        planned = {aid: a['start'] + self.by_id[aid]['end'] - self.by_id[aid]['start']
                   for aid, a in self.active.items() if self._repairable(a)}
        out = []
        for trigger in super()._triggers(t):
            if trigger.get('kind') != 'DEVIATION':
                out.append(trigger)
                continue
            aid = trigger['action_id']
            lateness = trigger['estimated_end'] - planned[aid]
            if lateness >= self.replan['threshold'] and aid not in self.event_fired:
                self.event_fired.add(aid)
                out.append(dict(trigger, lateness=lateness))
        return out

    def _next_event(self, t):
        if self.replan is None:
            return super()._next_event(t)
        ticks = [x for x in [super()._next_event(t)] if x is not None]
        if self.inflight is not None:
            ticks.append(self.inflight[0])
        if self.replan['trigger'] == 'periodic':
            ticks.append((t // self.replan['period'] + 1) * self.replan['period'])
        ticks = [x for x in ticks if t < x <= self.instance.horizon]
        return min(ticks) if ticks else None

    def _take_effect(self, t):
        """Adopt the decision in progress if its ``effective_at`` has come (before the triggers of ``t``)."""
        if self.inflight is None or self.inflight[0] > t:
            return
        _, record, residual = self.inflight
        self.inflight = None
        started = self._started()
        record['started_during'] = sorted(set(started) - set(record['started']))
        record.update(adopted=True, changes=self._adopt(residual, started))

    def end_in_flight(self):
        """Mark a decision still in progress when the run ends (ENDED_BEFORE_EFFECT)."""
        if self.inflight is not None:
            self.inflight[1]['reason'] = 'ENDED_BEFORE_EFFECT'
            self.inflight = None

    def _derive_order(self):
        """Start precedences of the pending actions and spatial interlock from the current plan."""
        order = lambda a: (a['start'], a['end'], a['id'])
        physical = plan_actions(self.current)
        chains = {}
        for a in physical:
            for r in a['resources']:
                chains.setdefault((r['kind'], r['id']), []).append(a)
            if a.get('job_id') is not None:
                chains.setdefault(('job', a['job_id']), []).append(a)
        pending = {a['id'] for a in self.pending}
        self.after = {i: set() for i in pending}
        for rows in chains.values():
            rows = sorted(rows, key=order)
            for prev, a in zip(rows, rows[1:]):
                if a['id'] in pending:
                    self.after[a['id']].add(prev['id'])
        if self.interlock is not None:
            self.interlock = NominalOrderInterlock(self.instance, self.current, physical, self.segments)

    def _repair(self, t, triggers):
        if self.replan is not None:
            return self._decide(t, triggers)
        if not triggers:
            return
        n = len(self.c.engine.trace.events)
        prefix = self.c.engine.trace.events[:n]
        started = sorted({ev['action']['id'] for ev in prefix if ev['type'] == 'START'})
        record = dict(strategy='S3', tick=t, triggers=deepcopy(triggers), started=started, prefix_events=n)
        if self.calls >= self.max_reoptimizations:
            record.update(status='SKIPPED', adopted=False, changes={}, reason='MAX_REOPTIMIZATIONS')
        elif self.last_call is not None and t - self.last_call < MIN_REOPT_GAP:
            record.update(status='SKIPPED', adopted=False, changes={}, reason='MIN_GAP')
        else:
            self.calls += 1
            self.last_call = t
            events = [deepcopy(ev) for ev in prefix if ev['type'] in ('START', 'END')]
            out = solve_residual(self.instance, self.current, events, t,
                                 max_deterministic_time=self.max_deterministic_time, seed=SEED)
            status = out['status']
            residual = out.get('plan')
            adopted = status in ADOPTABLE
            changes = {}
            if adopted:
                changes = self._adopt(residual, started)
            record.update(status=status, adopted=adopted, changes=changes, scope=deepcopy(out['scope']),
                          budget=deepcopy(out['budget']),
                          plan_digest=plan_digest(residual) if residual is not None else None)
        self.repairs.append(record)

    def _decide(self, t, triggers):
        """``_repair`` with a decision cost (rule v1): the residual decided at ``t`` takes effect at
        ``t + decision_ticks``; a decision in progress skips new calls."""
        self._take_effect(t)
        if not triggers:
            return
        n = len(self.c.engine.trace.events)
        prefix = self.c.engine.trace.events[:n]
        started = sorted({ev['action']['id'] for ev in prefix if ev['type'] == 'START'})
        record = dict(strategy='S3', tick=t, triggers=deepcopy(triggers), started=started, prefix_events=n,
                      decided_at=t, effective_at=None)
        if self.inflight is not None:
            record.update(status='SKIPPED', adopted=False, changes={}, reason='DECISION_IN_PROGRESS')
        elif self.calls >= self.max_reoptimizations:
            record.update(status='SKIPPED', adopted=False, changes={}, reason='MAX_REOPTIMIZATIONS')
        elif self.last_call is not None and t - self.last_call < MIN_REOPT_GAP:
            record.update(status='SKIPPED', adopted=False, changes={}, reason='MIN_GAP')
        else:
            self.calls += 1
            self.last_call = t
            events = [deepcopy(ev) for ev in prefix if ev['type'] in ('START', 'END')]
            out = solve_residual(self.instance, self.current, events, t,
                                 max_deterministic_time=self.max_deterministic_time, seed=SEED)
            status = out['status']
            residual = out.get('plan')
            record.update(status=status, adopted=False, changes={}, scope=deepcopy(out['scope']),
                          budget=deepcopy(out['budget']),
                          plan_digest=plan_digest(residual) if residual is not None else None)
            if status in ADOPTABLE:
                delay = self.replan['decision_ticks']
                record['effective_at'] = t + delay
                if delay == 0:
                    record.update(adopted=True, changes=self._adopt(residual, started), started_during=[])
                else:
                    self.inflight = (t + delay, record, residual)
        self.repairs.append(record)

    def _adopt(self, residual, started, origin=None):
        """Make ``residual`` the current plan; returns the start changes against the previous current plan.
        ``origin`` maps a new physical id (detour rows) to the replaced one; new ids join the pending set with
        their residual ticks and routes, replaced ids leave it."""
        origin = origin or {}
        old = {a['id']: a for a in plan_actions(self.current)}
        new = {a['id']: a for a in plan_actions(residual)}
        done = set(started)
        changes = {}
        for i in sorted(new):
            if i in done:
                continue
            j = origin.get(i, i)
            if i != j or (old[j]['start'], old[j]['end']) != (new[i]['start'], new[i]['end']):
                changes[i] = {'from': [old[j]['start'], old[j]['end']], 'to': [new[i]['start'], new[i]['end']]}
        self.current = deepcopy(residual)
        self.by_id = {a['id']: a for a in self.current['actions']}
        kept = []
        for p in self.pending:
            if p['id'] in new:
                p['start'], p['end'] = new[p['id']]['start'], new[p['id']]['end']
                kept.append(p)
        known = {p['id'] for p in kept} | done
        for i in sorted(set(new) - known):
            a = deepcopy(new[i])
            key = _segment_key(a)
            self.segments[key] = [deepcopy(x) for x in self.current['trajectories'] if x.get('action_id') == key]
            self.planned_start[i], self.planned_end[i] = a['start'], a['end']
            kept.append(a)
        self.pending = sorted(kept, key=lambda a: (a['start'], a['id']))
        self._derive_order()
        return changes

    # --- STALL (D-04 §S3, amendment P13-T09; P13-T09d) --------------------------
    def _order_wait_plan(self):
        return self.current

    def _stall(self, t):
        """One STALL response at the stop tick ``t``; True if a detour plan was adopted (the run goes on)."""
        if self.active or len(self.stall_ticks) >= MAX_STALL_REOPTIMIZATIONS or t in self.stall_ticks:
            return False
        self.stall_ticks.append(t)
        n = len(self.c.engine.trace.events)
        prefix = self.c.engine.trace.events[:n]
        started = sorted({ev['action']['id'] for ev in prefix if ev['type'] == 'START'})
        record = dict(strategy='S3', tick=t, trigger='STALL', triggers=['STALL'], started=started, prefix_events=n)
        self.repairs.append(record)
        candidate, detour, reason = self._detour(t)
        record['detour'] = detour
        if candidate is None:
            record.update(status='SKIPPED', adopted=False, changes={}, reason=reason)
            return False
        events = [deepcopy(ev) for ev in prefix if ev['type'] in ('START', 'END')]
        out = solve_residual(self.instance, candidate, events, t,
                             max_deterministic_time=self.max_deterministic_time, seed=SEED)
        status = out['status']
        residual = out.get('plan')
        record.update(status=status, adopted=False, changes={}, scope=deepcopy(out['scope']),
                      budget=deepcopy(out['budget']),
                      plan_digest=plan_digest(residual) if residual is not None else None)
        if status not in ADOPTABLE:
            record['reason'] = 'RESIDUAL_' + status
            return False
        saved = (self.current, self.by_id, deepcopy(self.pending), self.after, self.interlock, dict(self.segments),
                 dict(self.planned_start), dict(self.planned_end))
        changes = self._adopt(residual, started, origin={r: detour['row'] for r in detour['rows']})
        # (4) adopt only if the order derived from the adopted plan does not close the wait at t.
        from fms.validation.order_deadlock import verify_order_deadlock
        check = verify_order_deadlock(self.instance, self._order_wait('S3'), self.c.checkpoint())
        codes = sorted({d['code'] for d in check['diagnostics']})
        record['closed_wait_check'] = dict(valid=check['valid'], codes=codes)
        if not check['valid'] and set(codes) <= OPEN_WAIT:
            record.update(adopted=True, changes=changes, reason='DETOUR_ADOPTED')
            return True
        (self.current, self.by_id, self.pending, self.after, self.interlock, self.segments,
         self.planned_start, self.planned_end) = saved
        record['reason'] = 'CLOSED_WAIT_REPRODUCED' if check['valid'] else 'CLOSED_WAIT_CHECK_FAILED'
        return False

    def _detour(self, t):
        """(candidate plan, detour description, reason): the D-04 S3 detour of an empty AMR to a free parking,
        or (None, description, reason) when there is none."""
        from fms.routing.reservations import ReservationTable, route, stationary
        cert = self._order_wait('S3')       # (1) the closed wait of the current plan at t
        st = self.c.engine.state
        order = lambda a: (a['start'], a['end'], a['id'])
        nxt = {}
        for a in sorted(self.pending, key=order):
            if a.get('vehicle_id') is not None:
                nxt.setdefault(a['vehicle_id'], a)
        closed = sorted({a['vehicle_id'] for a in self.pending if a.get('vehicle_id')}
                        | {w['vehicle'] for rows in cert['witnesses'].values() for w in rows if w.get('vehicle')})
        row = None
        for vid in closed:
            v = st.vehicles[vid]; a = nxt.get(vid)
            if (v['cargo'] is None and v['location']['kind'] == 'dock' and a is not None and a['type'] == 'EMPTY_MOVE'
                    and a['origin'] == v['location']):
                row = a
                break
        detour = dict(closed_vehicles=closed)
        if row is None:
            return None, detour, 'NO_EMPTY_AMR'
        vid = row['vehicle_id']; vehicle = next(v for v in self.instance.vehicles if v.id == vid); dock = row['origin']['id']
        detour.update(vehicle=vid, dock=dock, row=row['id'])
        here = {(x['location']['kind'], x['location']['id']) for x in st.vehicles.values()}
        retained = {(p[k]['kind'], p[k]['id']) for p in self.pending if p.get('vehicle_id') not in (None, vid)
                    and p['type'] == 'EMPTY_MOVE' for k in ('origin', 'destination')}
        free = [p.id for p in self.instance.parking_slots
                if ('parking', p.id) not in here and ('parking', p.id) not in retained]
        if not free:
            return None, detour, 'NO_FREE_PARKING'
        yaw = self.c.yaws[vid]
        held = ReservationTable(self.instance, [stationary(w, self.c.positions[w], self.c.yaws[w], t, self.instance.horizon)
                                                for w in sorted(self.c.positions) if w != vid])
        committed = [s for s in self.c.paths if s['end'] > t and s['vehicle_id'] != vid]
        options = []
        for p in sorted(free):
            r1 = route(self.instance, vehicle, 'dock:' + dock, 'parking:' + p, reservations=held, start_time=t,
                       start_yaw=yaw, loaded=False, max_seconds=STALL_ROUTE_SECONDS)
            if r1['status'] == 'FOUND' and r1['segments']:
                options.append((r1['duration'], p, r1))
        detour['parkings'] = sorted(free)
        for d1, p, r1 in sorted(options, key=lambda x: (x[0], x[1])):
            dest = row['destination']
            r2 = route(self.instance, vehicle, 'parking:' + p, dest['kind'] + ':' + dest['id'],
                       reservations=ReservationTable(self.instance, committed), start_time=t + d1,
                       start_yaw=r1['end_yaw'], loaded=False, max_seconds=STALL_ROUTE_SECONDS)
            if r2['status'] == 'FOUND' and r2['segments']:
                plan, ids = self._detour_plan(row, p, r1, r2, t)
                detour.update(parking=p, durations=[d1, r2['duration']], rows=ids)
                return plan, detour, None
        return None, detour, 'NO_PARKING_ROUTE'

    def _detour_plan(self, row, parking, r1, r2, t):
        """(plan, ids): the current plan with ``row`` replaced by the two detour rows ``ids``; every other pending action and its route shifted by the same ``delta`` so the plan order is kept."""
        plan = deepcopy(self.current)
        d1, d2 = r1['duration'], r2['duration']
        delta = max(0, d1 + d2 - (row['end'] - row['start']))
        pending = {a['id'] for a in self.pending} - {row['id']}
        keys = {_segment_key(a) for a in self.pending if a['id'] in pending}
        ids = [f"{row['id']}:stall{t}:park", f"{row['id']}:stall{t}:return"]
        s1 = row['start']
        place = dict(kind='parking', id=parking)
        rows = [dict(deepcopy(row), id=ids[0], start=s1, end=s1 + d1, destination=deepcopy(place)),
                dict(deepcopy(row), id=ids[1], start=s1 + d1, end=s1 + d1 + d2, origin=deepcopy(place))]
        for r in rows:
            r.pop('resources', None)
        for a in plan['actions']:
            if a['id'] in pending:
                a['start'] += delta; a['end'] += delta
        timeline = []
        for r in plan['vehicle_timeline']:
            if r['type'] == 'EMPTY_MOVE' and r['id'] == row['id']:
                timeline += rows
                continue
            ident = r['id'] if r['type'] == 'EMPTY_MOVE' else r.get('action_id')
            if r['type'] != 'WAIT' and ident in pending:
                r = dict(r, start=r['start'] + delta, end=r['end'] + delta)
            timeline.append(r)
        plan['vehicle_timeline'] = timeline
        paths = []
        for s in plan['trajectories']:
            if s.get('action_id') == 'timeline/' + row['id']:
                continue
            if s.get('action_id') in keys:
                s = dict(s, start=s['start'] + delta, end=s['end'] + delta)
            paths.append(s)
        for r, found, base in ((rows[0], r1, t), (rows[1], r2, t + d1)):
            shift = r['start'] - base
            paths += [dict(deepcopy(s), action_id='timeline/' + r['id'], start=s['start'] + shift, end=s['end'] + shift)
                      for s in found['segments']]
        plan['trajectories'] = sorted(paths, key=lambda x: (x['vehicle_id'], x['start'], x['end']))
        return plan, ids

    def terminal_plan(self):
        terminal = super().terminal_plan()
        terminal['metadata']['execution']['strategy'] = 'S3_residual_reoptimization'
        return terminal


def run_reoptimization(instance, plan, config=None, *, max_events=100000,
                       max_deterministic_time=MAX_DETERMINISTIC_TIME, max_reoptimizations=MAX_REOPTIMIZATIONS,
                       replan=None):
    """Run D-04 S3 on ``plan``; receipt as ``run_plan(on_deviation='shift')`` with ``receipt['replans']`` = the
    S3 records in order. The two keyword budgets exist for tests only; ``run_strategy`` uses the defaults.
    ``replan``: decision cost and triggers of rule v1 (module docstring); None = the behaviour without it."""
    normalized = normalize_replan(replan)
    config = {} if config is None else config
    validate_input(instance, plan, config, max_events=max_events)
    run = ReoptimizationExecution(instance, plan, config, max_deterministic_time=max_deterministic_time,
                                  max_reoptimizations=max_reoptimizations, replan=replan)
    run.run()
    run.end_in_flight()
    receipt = execution_receipt(instance, plan, run, shift=True)
    receipt['replans'] = run.repairs
    if normalized is not None:
        receipt['replan_config'] = normalized
    return receipt
