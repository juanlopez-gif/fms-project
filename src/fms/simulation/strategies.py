"""D-04 common strategy interface (P13-T07e, S2: P13-T07f3, S3: P13-T07h): ``run_strategy`` for S0, S1, S2
and S3 plus the D-04 metrics.

S0 = ``run_plan(..., on_deviation='shift')`` (right-shift of the nominal plan, no replanning).
S1 = ``fms.simulation.controller.run`` (greedy residual dispatch; it decides without the plan, which is
only the nominal reference of the metrics).
S2 = ``fms.simulation.local_repair.run_local_repair`` (S0 execution over a current plan retimed by local
repair; ``receipt['replans']`` holds its REPAIRED / REPAIR_NOT_FOUND records).
S3 = ``fms.simulation.reoptimization.run_reoptimization`` (S2 execution and triggers; each tick with triggers
answers with one residual CP-SAT call; ``receipt['replans']`` holds its records: OPTIMAL/FEASIBLE adopted,
INFEASIBLE/UNKNOWN/MODEL_INVALID not adopted, SKIPPED without a call).

The wrapper never changes the semantics of a strategy: it returns the strategy's receipt untouched plus
``receipt['strategy']`` and ``receipt['strategy_metrics']``. The metrics are computed ONLY from the physical
history ``receipt['actual_trace']['events']`` and the nominal plan, matched by physical key
``('job/<job_id>', type, ordinal)``, never by action id (S1 uses ``policy/N`` ids). Incomplete runs keep
their status and report ``None`` (never 0) for what they did not complete. Deterministic: no wall clock and
no randomness here.
"""

STRATEGIES = ('S0', 'S1', 'S2', 'S3')
NOT_YET_IMPLEMENTED = ()


def _owner(action):
    return f"job/{action['job_id']}"


def nominal_keys(plan):
    """Physical key -> nominal action. Ordinal = rank by (start, end, id) among the actions of the same job
    and type. Actions without a job (EMPTY_MOVE) are not keyed."""
    groups = {}
    for a in plan['actions']:
        if a.get('job_id') is None:
            continue
        groups.setdefault((_owner(a), a['type']), []).append(a)
    out = {}
    for (owner, typ), actions in groups.items():
        for k, a in enumerate(sorted(actions, key=lambda x: (x['start'], x['end'], x['id']))):
            out[(owner, typ, k)] = a
    return out


def actual_keys(events):
    """Physical key -> started action. Ordinal = number of earlier STARTs of the same job and type in the
    trace (as ``realization_ordinals``). Actions without a job are not keyed."""
    out, seen = {}, {}
    for ev in events:
        if ev['type'] != 'START':
            continue
        a = ev['action']
        if a.get('job_id') is None:
            continue
        group = (_owner(a), a['type'])
        k = seen.get(group, 0)
        seen[group] = k + 1
        out[(group[0], group[1], k)] = a
    return out


def _completion(events, plan):
    nominal_end = {a['job_id']: a['end'] for a in plan['actions'] if a['type'] == 'D_sink'}
    done = {}
    for ev in events:
        if ev['type'] == 'END' and ev['action']['type'] == 'D_sink':
            done[ev['action']['job_id']] = ev['timestamp']
    per_job = {j: (done[j] - nominal_end[j]) if j in done else None for j in sorted(nominal_end)}
    complete = all(v is not None for v in per_job.values())
    delay = dict(per_job=per_job,
                 sum=sum(per_job.values()) if complete else None,
                 max=max(per_job.values()) if complete and per_job else None)
    makespan = max(done.values()) if complete and done else None
    return makespan, delay


def _vs_nominal(events, plan):
    nom, act = nominal_keys(plan), actual_keys(events)
    both = set(nom) & set(act)
    return dict(
        machine_changes=sum(1 for k in both if k[1] == 'PROCESS' and nom[k].get('machine_id') != act[k].get('machine_id')),
        vehicle_changes=sum(1 for k in both if k[1] == 'MOVE' and nom[k].get('vehicle_id') != act[k].get('vehicle_id')),
        unmatched_nominal=len(set(nom) - set(act)),
        unmatched_actual=len(set(act) - set(nom)))


_STABILITY = ('replanifications', 'machine_changes', 'vehicle_changes', 'start_changes', 'abs_start_shift')


def strategy_metrics(strategy, receipt, plan):
    """D-04 §Evaluación metrics (definition: amendment P13-T07e of D-04).

    ``stability`` counts changes between successive current plans over the replanifications: S0 never
    replans (all 0); S1 has no explicit current plan (all None, not applicable); S2 (retiming only):
    replanifications = REPAIRED records with non-empty changes, machine/vehicle changes 0, start_changes =
    sum of their ``len(changes)``, abs_start_shift = sum of ``|to[0] - from[0]|``. S3 (residual retiming with
    fixed assignment, P13-T07g): the same over the adopted records with non-empty changes. ``vs_nominal``
    compares the physical history with the nominal plan for every strategy. ``reconciliations`` =
    ``len(receipt['replans'])`` (S1 RESIDUAL_DISPATCH reconciliations, S2 repair records, S3 reoptimization
    records; not replanifications).
    """
    if strategy == 'S0':
        stability = {k: 0 for k in _STABILITY}
    elif strategy == 'S1':
        stability = {k: None for k in _STABILITY}
    elif strategy in ('S2', 'S3'):
        if strategy == 'S2':
            changes = [r['changes'] for r in receipt['replans'] if r['status'] == 'REPAIRED' and r['changes']]
        else:
            changes = [r['changes'] for r in receipt['replans'] if r['adopted'] and r['changes']]
        stability = dict(replanifications=len(changes), machine_changes=0, vehicle_changes=0,
                         start_changes=sum(len(c) for c in changes),
                         abs_start_shift=sum(abs(x['to'][0] - x['from'][0]) for c in changes for x in c.values()))
    else:
        raise ValueError(f'unknown strategy {strategy!r}; expected one of {STRATEGIES}')
    events = receipt['actual_trace']['events']
    makespan, delay = _completion(events, plan)
    return dict(strategy=strategy, status=receipt['status'], makespan=makespan, completion_delay=delay,
                stability=dict(stability, vs_nominal=_vs_nominal(events, plan)),
                reconciliations=len(receipt['replans']))


# D-04, decision S1 (amendment P13-T09): S1's deterministic budget in work units of
# fms.routing.work_budget; the wall clock never decides a TIMEOUT of S1.
S1_WORK_BUDGET = 20_000_000


def run_strategy(instance, plan, config, strategy, *, max_seconds=10., max_events=100000, code_snapshot=None,
                 work_budget=None, replan=None):
    """Run ``strategy`` ('S0', 'S1', 'S2' or 'S3') on ``instance`` with nominal ``plan`` under ``config``.

    S1 runs under a deterministic budget of ``work_budget`` work units (``S1_WORK_BUDGET`` when None);
    ``max_seconds`` then decides nothing. ``replan`` (P17-T04: decision cost and triggers, rule v1 of
    ``fms.simulation.reoptimization``) is passed to S3 only; not None with S0, S1 or S2 raises ValueError.
    Returns the unchanged receipt of the strategy plus ``strategy`` and ``strategy_metrics``. Any other value
    raises ValueError.
    """
    if replan is not None and strategy in ('S0', 'S1', 'S2'):
        raise ValueError(f'replan only applies to S3, not to {strategy!r}')
    if strategy == 'S0':
        from fms.simulation.plan_execution import run_plan
        receipt = run_plan(instance, plan, config, max_events=max_events, on_deviation='shift')
    elif strategy == 'S1':
        from fms.simulation.controller import run
        receipt = run(instance, config, max_seconds=max_seconds, max_events=max_events, code_snapshot=code_snapshot,
                      work_budget=S1_WORK_BUDGET if work_budget is None else work_budget)
    elif strategy == 'S2':
        from fms.simulation.local_repair import run_local_repair
        receipt = run_local_repair(instance, plan, config, max_events=max_events)
    elif strategy == 'S3':
        from fms.simulation.reoptimization import run_reoptimization
        receipt = run_reoptimization(instance, plan, config, max_events=max_events, replan=replan)
    else:
        raise ValueError(f'unknown strategy {strategy!r}; expected one of {STRATEGIES}')
    receipt['strategy'] = strategy
    receipt['strategy_metrics'] = strategy_metrics(strategy, receipt, plan)
    return receipt
