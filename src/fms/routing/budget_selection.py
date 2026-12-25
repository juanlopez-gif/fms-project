"""Budget-driven stage selection for ``fms solve --budget-seconds W --decision D`` (P15-T10a).

The user states the wall time W (seconds) they can wait and the decision they want (a plan, a lower bound
or both). A versioned table (``TABLE``, derived from the P15-T03..T09 results named in each row) fixes the
stages per decision and the share of W each receives. One rule translates the wall share of the plan
stage into the deterministic work-clock limit of ``spatial-portfolio`` (``work_budget``), using only W,
the decision and structural features of the instance (number of transport missions). The selection never
looks at the instance name or path. The same W and decision give the same limits, so the same plan.

Only a certified bound (P15-T07, checked by ``fms.validation.bound_certificate``) can win and enter the
gap. The analytic relaxation of the default pipeline has no certificate: it is listed with
``certified: false`` and never wins (INV-011).
"""
from math import ceil, floor

from fms.routing.work_budget import UNITS_PER_SECOND

SCHEMA_VERSION = '1'
TABLE_VERSION = 'p15-t10a-v1'
DECISIONS = ('plan', 'bound', 'both')
# Declared tolerance on the wall budget of the whole process (start-up included). The rule below aims
# at W; the tolerance absorbs host noise only (docs/tasks/P15-T10a_seleccion.md).
WALL_TOLERANCE_FRACTION = 0.2

PLAN_STAGE = 'spatial_portfolio'
CERTIFIED_STAGE = 'certified_bound'
ANALYTIC_STAGE = 'analytic_relaxation'
CERTIFICATE_FILE = 'bound_certificate.json'
# AGENTS.md section 9: the class of each stage is part of the output.
STAGE_CLASSES = {PLAN_STAGE: 'PRODUCTION RESEARCH METHOD', CERTIFIED_STAGE: 'CERTIFIED LOWER BOUND (P15-T07)',
                 ANALYTIC_STAGE: 'UNCERTIFIED RELAXATION'}

_BASELINE = 'results/p15_baseline/runs.jsonl'
_PROTOCOL = 'experiments/p15_baseline.yaml'
_DECISION = 'docs/decisions/D-07-p15-donde-invertir.md'
_LNS = 'docs/tasks/P15-T06b_lns.md'
_RELAXATION = 'results/p15_relaxation_solvers/summary.md'
_REFERENCE = 'results/p15_reference/summary.md'
_REPORT = 'docs/tasks/P15-T10a_seleccion.md'

# One row per decision. ``shares`` is the fraction of W assigned to each stage (sum < 1: the rest is the
# reserve for start-up and publication). A stage absent from ``shares`` is listed with ran=false.
TABLE = [
    {'decision': 'plan',
     'shares': {PLAN_STAGE: 0.90, ANALYTIC_STAGE: 0.05},
     'portfolio_strategy': 'portfolio',
     'why': 'canonical method measured in the baseline; spatial-reference gives no better plan; '
            'LNS has no campaign data yet',
     'derived_from': [_BASELINE, _PROTOCOL, _DECISION, _REFERENCE, _LNS, _REPORT]},
    {'decision': 'both',
     'shares': {PLAN_STAGE: 0.85, ANALYTIC_STAGE: 0.05, CERTIFIED_STAGE: 0.05},
     'portfolio_strategy': 'portfolio',
     'why': 'plan as in decision plan; the T07 certified bound takes < 1 s and no second solver '
            'improves it (T08), so a fixed small share suffices',
     'derived_from': [_BASELINE, _PROTOCOL, _DECISION, _RELAXATION, _REFERENCE, _REPORT]},
    {'decision': 'bound',
     'shares': {CERTIFIED_STAGE: 0.10, ANALYTIC_STAGE: 0.05},
     'portfolio_strategy': None,
     'why': 'no plan requested; extra time does not improve the certified bound (T08 NEGATIVE), so the '
            'selection stops early instead of spending W',
     'derived_from': [_RELAXATION, _DECISION, _REPORT]},
]

# Rule W_plan -> nominal seconds of the work clock (calibration in docs/tasks/P15-T10a_seleccion.md):
#   expected wall(n) <= FIXED_BASE + FIXED_PER_MISSION*m + (RATE_BASE + RATE_PER_MISSION*m) * n
# with m = transport missions (sum over jobs of operations + 1). The nominal limit n solves
# expected wall(n) = W_plan, floored at MIN_NOMINAL_SECONDS and rounded down to NOMINAL_RESOLUTION.
FIXED_BASE = 3.0
FIXED_PER_MISSION = 0.08
RATE_BASE = 0.5
RATE_PER_MISSION = 0.02
MIN_NOMINAL_SECONDS = 1.0
NOMINAL_RESOLUTION = 1000


def missions(instance):
    return sum(len(job.operations) + 1 for job in instance.jobs)


def row(decision):
    for entry in TABLE:
        if entry['decision'] == decision:
            return entry
    raise ValueError(f'decision must be one of {", ".join(DECISIONS)}')


def nominal_seconds(plan_wall_seconds, mission_count):
    fixed = FIXED_BASE + FIXED_PER_MISSION * mission_count
    rate = RATE_BASE + RATE_PER_MISSION * mission_count
    raw = max(MIN_NOMINAL_SECONDS, (plan_wall_seconds - fixed) / rate)
    return floor(raw * NOMINAL_RESOLUTION) / NOMINAL_RESOLUTION


def select(budget_seconds, decision, instance):
    """Deterministic selection: the stages, their wall shares and the plan stage's work-clock limit."""
    entry = row(decision)
    m = missions(instance)
    stages = []
    for name, kind in ((PLAN_STAGE, 'plan'), (CERTIFIED_STAGE, 'bound'), (ANALYTIC_STAGE, 'bound')):
        share = entry['shares'].get(name)
        stage = dict(name=name, kind=kind, ran=share is not None, status='SELECTED' if share is not None else 'NOT_RUN',
                     budget_wall_seconds=round(budget_seconds * share, 6) if share is not None else 0.0,
                     stage_class=STAGE_CLASSES[name])
        if name == PLAN_STAGE and share is not None:
            nominal = nominal_seconds(stage['budget_wall_seconds'], m)
            stage.update(profile='spatial-portfolio',
                         portfolio_strategy=entry['portfolio_strategy'], nominal_seconds=nominal,
                         budget_limit_units=ceil(nominal * UNITS_PER_SECOND),
                         max_iterations=max(1, ceil(budget_seconds)))
        stages.append(stage)
    return dict(schema_version=SCHEMA_VERSION, table_version=TABLE_VERSION, budget_wall_seconds=budget_seconds,
                decision=decision, wall_tolerance_fraction=WALL_TOLERANCE_FRACTION,
                rule=dict(missions=m, fixed_base=FIXED_BASE, fixed_per_mission=FIXED_PER_MISSION,
                          rate_base=RATE_BASE, rate_per_mission=RATE_PER_MISSION,
                          min_nominal_seconds=MIN_NOMINAL_SECONDS),
                stages=stages)


def stage(selection, name):
    return next(s for s in selection['stages'] if s['name'] == name)


def record_plan(selection, *, status, objective, plan_hash, executable, used_units, limit_units):
    s = stage(selection, PLAN_STAGE)
    if limit_units is not None and limit_units != s['budget_limit_units']:
        raise RuntimeError('planner limit differs from the selected deterministic limit')
    s.update(status=status, executable=executable, objective=objective if executable else None,
             plan_hash=plan_hash if executable else None, budget_used_units=used_units)


def record_analytic(selection, bound):
    s = stage(selection, ANALYTIC_STAGE)
    if not s['ran']:
        s.update(status='NOT_RUN', bound_name=None, certified=False, lower_bound_ticks=None, certificate=None)
        return
    bound = bound or {}
    s.update(status=bound.get('status') or 'UNAVAILABLE', bound_name=bound.get('method'), certified=False,
             lower_bound_ticks=bound.get('lower_bound_ticks'), certificate=None)


def run_certified(selection, instance, out):
    """P15-T07 certificate; written only after the independent checker accepts it."""
    import json
    import os
    from fms.routing.certified_bounds import BoundUnavailable, certificate
    from fms.validation.bound_certificate import verify_certificate
    s = stage(selection, CERTIFIED_STAGE)
    s.update(bound_name=None, certified=False, lower_bound_ticks=None, certificate=None)
    if not s['ran']:
        s['status'] = 'NOT_RUN'
        return
    try:
        produced = certificate(instance)
    except BoundUnavailable as exc:
        s.update(status=exc.status, detail=exc.reason)
        return
    report = verify_certificate(instance, json.loads(json.dumps(produced)))
    if not report['valid']:
        s.update(status='VERIFICATION_FAILED', errors=report['errors'])
        return
    target = out / CERTIFICATE_FILE
    temporary = target.with_name(target.name + '.tmp')
    temporary.write_text(json.dumps(produced, indent=2, sort_keys=True) + '\n')
    os.replace(temporary, target)
    s.update(status='BOUND', bound_name=produced['bound_name'], certified=True,
             lower_bound_ticks=produced['lower_bound_ticks'], certificate=CERTIFICATE_FILE)


def finish(selection):
    """Winners and gap: the published plan, and the best certified bound only."""
    from fms.validation.bound_certificate import gap
    decision = selection['decision']
    plan = stage(selection, PLAN_STAGE)
    plan_winner = (PLAN_STAGE if decision in {'plan', 'both'} and plan['ran'] and plan.get('executable')
                   else None)
    certified = [s for s in selection['stages'] if s['kind'] == 'bound' and s['ran'] and s.get('certified') is True
                 and isinstance(s.get('lower_bound_ticks'), int)]
    best = max(certified, key=lambda s: s['lower_bound_ticks'], default=None)
    bound_winner = best['name'] if best is not None and decision in {'bound', 'both'} else None
    selection['winner'] = dict(plan=plan_winner, bound=bound_winner)
    selection['gap'] = (gap(plan['objective'], best['lower_bound_ticks'], best['bound_name'])
                        if plan_winner and bound_winner else None)
    return selection
