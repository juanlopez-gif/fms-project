"""D-04 common strategy interface (P13-T07e): ``run_strategy`` for S0 and S1 plus the D-04 metrics.

S0 = ``run_plan(..., on_deviation='shift')`` (right-shift of the nominal plan, no replanning).
S1 = ``fms.simulation.controller.run`` (greedy residual dispatch; it decides without the plan, which is
only the nominal reference of the metrics). S2 and S3 arrive in P13-T07f/h.

The wrapper never changes the semantics of a strategy: it returns the strategy's receipt untouched plus
``receipt['strategy']`` and ``receipt['strategy_metrics']``. The metrics are computed ONLY from the physical
history ``receipt['actual_trace']['events']`` and the nominal plan, matched by physical key
``('job/<job_id>', type, ordinal)``, never by action id (S1 uses ``policy/N`` ids). Incomplete runs keep
their status and report ``None`` (never 0) for what they did not complete. Deterministic: no wall clock and
no randomness here.
"""

STRATEGIES = ('S0', 'S1', 'S2', 'S3')
NOT_YET_IMPLEMENTED = ('S2', 'S3')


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


def strategy_metrics(strategy, receipt, plan):
    """D-04 §Evaluación metrics (definition: amendment P13-T07e of D-04).

    ``stability`` counts changes between successive current plans over the replanifications: S0 never
    replans (all 0); S1 has no explicit current plan (all None, not applicable). ``vs_nominal`` compares the
    physical history with the nominal plan for every strategy. ``reconciliations`` = ``len(receipt['replans'])``
    (S1 RESIDUAL_DISPATCH reconciliations; not replanifications).
    """
    if strategy == 'S0':
        per_replan = 0
    elif strategy == 'S1':
        per_replan = None
    else:
        raise NotImplementedError(f'strategy_metrics for {strategy!r} arrives with its strategy (P13-T07f/h)')
    events = receipt['actual_trace']['events']
    makespan, delay = _completion(events, plan)
    return dict(strategy=strategy, status=receipt['status'], makespan=makespan, completion_delay=delay,
                stability=dict(replanifications=per_replan, machine_changes=per_replan, vehicle_changes=per_replan,
                               start_changes=per_replan, abs_start_shift=per_replan,
                               vs_nominal=_vs_nominal(events, plan)),
                reconciliations=len(receipt['replans']))


def run_strategy(instance, plan, config, strategy, *, max_seconds=10., max_events=100000, code_snapshot=None):
    """Run ``strategy`` ('S0' or 'S1') on ``instance`` with nominal ``plan`` under ``config``.

    Returns the unchanged receipt of the strategy plus ``strategy`` and ``strategy_metrics``.
    'S2'/'S3' raise NotImplementedError; any other value raises ValueError.
    """
    if strategy in NOT_YET_IMPLEMENTED:
        raise NotImplementedError(f'strategy {strategy!r} is not implemented yet (P13-T07f/h)')
    if strategy == 'S0':
        from fms.simulation.plan_execution import run_plan
        receipt = run_plan(instance, plan, config, max_events=max_events, on_deviation='shift')
    elif strategy == 'S1':
        from fms.simulation.controller import run
        receipt = run(instance, config, max_seconds=max_seconds, max_events=max_events, code_snapshot=code_snapshot)
    else:
        raise ValueError(f'unknown strategy {strategy!r}; expected one of {STRATEGIES}')
    receipt['strategy'] = strategy
    receipt['strategy_metrics'] = strategy_metrics(strategy, receipt, plan)
    return receipt
