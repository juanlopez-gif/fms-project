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

Records go to ``receipt['replans']`` only, never to ``Controller.replans`` (bundle/checkpoint). No wall clock
(the budget is CP-SAT's deterministic time, one worker, fixed seed) and no randomness.
"""
from copy import deepcopy
from fms.scheduling.residual import solve_residual
from fms.simulation.local_repair import LocalRepairExecution
from fms.simulation.plan_execution import NominalOrderInterlock, execution_receipt, plan_actions, validate_input
from fms.validation.spacetime import plan_digest

MAX_REOPTIMIZATIONS = 20      # solver calls per execution (D-04 §Evaluación)
MIN_REOPT_GAP = 1             # minimum ticks between calls: at most one call per tick (D-04 §S3)
MAX_DETERMINISTIC_TIME = 10.0 # CP-SAT deterministic budget per call
SEED = 0
ADOPTABLE = ('OPTIMAL', 'FEASIBLE')


class ReoptimizationExecution(LocalRepairExecution):
    """S2 execution and triggers; each tick with triggers answers with one residual CP-SAT call (D-04 S3)."""

    def __init__(self, instance, plan, config, *, max_deterministic_time=MAX_DETERMINISTIC_TIME,
                 max_reoptimizations=MAX_REOPTIMIZATIONS):
        super().__init__(instance, plan, config)
        self.max_deterministic_time = max_deterministic_time
        self.max_reoptimizations = max_reoptimizations
        self.calls = 0
        self.last_call = None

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
                old = {a['id']: a for a in plan_actions(self.current)}
                new = {a['id']: a for a in plan_actions(residual)}
                done = set(started)
                for i in sorted(old):
                    if i in done:
                        continue
                    if (old[i]['start'], old[i]['end']) != (new[i]['start'], new[i]['end']):
                        changes[i] = {'from': [old[i]['start'], old[i]['end']], 'to': [new[i]['start'], new[i]['end']]}
                self.current = deepcopy(residual)
                self.by_id = {a['id']: a for a in self.current['actions']}
                for p in self.pending:
                    p['start'], p['end'] = new[p['id']]['start'], new[p['id']]['end']
                self.pending.sort(key=lambda a: (a['start'], a['id']))
                self._derive_order()
            record.update(status=status, adopted=adopted, changes=changes, scope=deepcopy(out['scope']),
                          budget=deepcopy(out['budget']),
                          plan_digest=plan_digest(residual) if residual is not None else None)
        self.repairs.append(record)

    def terminal_plan(self):
        terminal = super().terminal_plan()
        terminal['metadata']['execution']['strategy'] = 'S3_residual_reoptimization'
        return terminal


def run_reoptimization(instance, plan, config=None, *, max_events=100000,
                       max_deterministic_time=MAX_DETERMINISTIC_TIME, max_reoptimizations=MAX_REOPTIMIZATIONS):
    """Run D-04 S3 on ``plan``; receipt as ``run_plan(on_deviation='shift')`` with ``receipt['replans']`` = the
    S3 records in order. The two keyword budgets exist for tests only; ``run_strategy`` uses the defaults."""
    config = {} if config is None else config
    validate_input(instance, plan, config, max_events=max_events)
    run = ReoptimizationExecution(instance, plan, config, max_deterministic_time=max_deterministic_time,
                                  max_reoptimizations=max_reoptimizations)
    run.run()
    receipt = execution_receipt(instance, plan, run, shift=True)
    receipt['replans'] = run.repairs
    return receipt
