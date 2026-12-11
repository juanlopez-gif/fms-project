"""D-04 S2: execution with local repair by retiming (P13-T07f3, amendment P13-T07f3 of D-04).

S2 runs the S0 execution (``ShiftExecution``: start conditions, ``NominalOrderInterlock``, rebuilt terminal
plan, honest DEADLOCK/UNKNOWN hold) over a CURRENT PLAN that starts as a copy of the nominal plan and only
changes in repairs. Condition (i) of S0 ("tick >= planned tick") reads the start of the current plan.

Triggers (causal information only: Engine state at the tick, windows/blocks already begun, nominal
durations; never the realized end of a running action nor an unrevealed seeded delay):

- (a) a MACHINE_UNAVAILABLE / AMR_UNAVAILABLE window of ``engine.windows()`` or a PATH_BLOCKED block of
  ``Controller.blocks`` at the exact tick of its start (S2 steps at that tick), once per window; the
  trigger is a copy of the realized dict.
- (b) DEVIATION of a running action of ``plan['actions']`` with nominal duration > 0: estimated end
  ``E = physical start + (end - start)`` of the current plan; still running at ``t >= E`` ->
  ``{kind: 'DEVIATION', action_id, estimated_end: t + 1}`` and ``E := t + 1`` (S2 steps at every ``E``);
  ended at ``t < E`` -> ``{kind: 'DEVIATION', action_id, estimated_end: t}``.

The triggers of a tick are processed after the world step to that tick and before selecting its starts, in
order: early ends, windows/blocks, overruns (by id). Repair of a trigger at ``t``: ``started`` = ids with a
START in the Engine trace (sorted); ``ref = affected_set(current plan, trigger, started, instance)``. An
empty affected set records nothing. Otherwise every affected ``y`` with ``est = estimated_start[y] > s``
gets ``{'from': [s, e], 'to': [est, est + e - s]}`` (rule-3 additions, ``est == s``, do not change). The
repair is admissible if the accumulated work (sum of ``len(affected)``) stays <= ``MAX_REPAIR_WORK`` and
every ``to[1] <= horizon``: status REPAIRED and the current plan takes the ``to`` ticks; otherwise
REPAIR_NOT_FOUND (reason WORK_BUDGET or HORIZON), ``changes == {}`` and the current plan is unchanged.

S2 never changes machine, AMR, resources, sequences or routes. Its records go to ``receipt['replans']``
only, never to ``Controller.replans`` (bundle/checkpoint reconciliations validated by verify_execution and
verify_hold). No wall clock and no randomness.
"""
from copy import deepcopy
from fms.simulation.engine import Violation
from fms.simulation.plan_execution import ShiftExecution, execution_receipt, validate_input
from fms.simulation.repair import affected_set

MAX_REPAIR_WORK = 100000


class LocalRepairExecution(ShiftExecution):
    """S0 right-shift execution over a current plan retimed by local repair (D-04 S2)."""

    def __init__(self, instance, plan, config):
        super().__init__(instance, plan, config)
        self.current = deepcopy(plan)
        self.by_id = {a['id']: a for a in self.current['actions']}
        self.estimated_end = {}
        self.fired = set()
        self.work = 0
        self.repairs = []

    # --- triggers ----------------------------------------------------------
    def _world(self):
        """Realized windows and path blocks, keyed once each."""
        return ([(('window', i), w) for i, w in enumerate(self.c.engine.windows())]
                + [(('block', i), b) for i, b in enumerate(self.c.blocks)])

    def _repairable(self, a):
        return a['id'] in self.by_id and a['end'] > a['start']

    def _estimate(self, a):
        cur = self.by_id[a['id']]
        return self.estimated_end.setdefault(a['id'], a['start'] + cur['end'] - cur['start'])

    def _early(self, t, ended):
        return [dict(kind='DEVIATION', action_id=a['id'], estimated_end=t)
                for a in sorted(ended, key=lambda a: a['id']) if self._repairable(a) and t < self._estimate(a)]

    def _triggers(self, t):
        out = []
        for key, w in self._world():
            if w['start'] == t and key not in self.fired:
                self.fired.add(key)
                out.append(deepcopy(w))
        for aid in sorted(self.active):
            a = self.active[aid]
            if self._repairable(a) and t >= self._estimate(a):
                self.estimated_end[aid] = t + 1
                out.append(dict(kind='DEVIATION', action_id=aid, estimated_end=t + 1))
        return out

    # --- repair --------------------------------------------------------------
    def _started(self):
        return sorted({ev['action']['id'] for ev in self.c.engine.trace.events if ev['type'] == 'START'})

    def _repair(self, t, triggers):
        for trigger in triggers:
            started = self._started()
            ref = affected_set(self.current, trigger, started=started, instance=self.instance)
            if not ref['affected']:
                continue
            self.work += len(ref['affected'])
            changes = {}
            for y in ref['affected']:
                a = self.by_id[y]; est = ref['estimated_start'][y]
                if est > a['start']:
                    changes[y] = {'from': [a['start'], a['end']], 'to': [est, est + a['end'] - a['start']]}
            record = dict(strategy='S2', tick=t, trigger=trigger, started=started, affected=list(ref['affected']))
            if self.work > MAX_REPAIR_WORK:
                record.update(status='REPAIR_NOT_FOUND', reason='WORK_BUDGET', changes={})
            elif any(c['to'][1] > self.instance.horizon for c in changes.values()):
                record.update(status='REPAIR_NOT_FOUND', reason='HORIZON', changes={})
            else:
                record.update(status='REPAIRED', changes=changes)
                for y, c in changes.items():
                    self.by_id[y]['start'], self.by_id[y]['end'] = c['to']
                for p in self.pending:
                    if p['id'] in changes:
                        p['start'], p['end'] = changes[p['id']]['to']
            self.repairs.append(record)

    def _stall(self, t):
        """Response to a stop (no start, nothing running, no future event). S2 has none (D-04): False."""
        return False

    # --- main loop -----------------------------------------------------------
    def _next_event(self, t):
        ticks = [x for x in [super()._next_event(t)] if x is not None]
        ticks += [w['start'] for _, w in self._world() if w['start'] > t]
        ticks += [self._estimate(a) for a in self.active.values() if self._repairable(a)]
        ticks = [x for x in ticks if t < x <= self.instance.horizon]
        return min(ticks) if ticks else None

    def run(self):
        c = self.c; e = c.engine
        e.check_conservation({'id': 'initial_state', 'job_id': 'all'})
        self._observe()
        t = e.state.timestamp
        self._repair(t, self._triggers(t))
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
                if self._stall(t):
                    continue  # S3 adopted a STALL detour at t: retry the starts at t
                return self._blocked(t)
            ending = [a for a in self.active.values() if a['end'] == nxt]
            try:
                self._step(nxt, [])
            except Violation as exc:
                return self._rejected(e.state.timestamp, exc.diagnostic)
            t = nxt
            self._repair(t, self._early(t, ending) + self._triggers(t))
        return None

    def terminal_plan(self):
        terminal = super().terminal_plan()
        terminal['metadata']['execution']['strategy'] = 'S2_local_repair'
        return terminal


def run_local_repair(instance, plan, config=None, *, max_events=100000):
    """Run D-04 S2 on ``plan``; receipt as ``run_plan(on_deviation='shift')`` with
    ``receipt['replans']`` = the S2 records in order."""
    config = {} if config is None else config
    validate_input(instance, plan, config, max_events=max_events)
    run = LocalRepairExecution(instance, plan, config)
    run.run()
    receipt = execution_receipt(instance, plan, run, shift=True)
    receipt['replans'] = run.repairs
    return receipt
