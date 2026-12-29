"""Comparison verdict of two layouts from a comparison.json document (P16-T04, INV-014 COMPARISON HONESTY).

Pure function: no I/O, input never modified, deterministic. ``timing`` and ``verdict`` keys are ignored.

UB of a side = last_delivery_ticks of an independently validated plan (INV-007). LB of a side = max of its
certified BOUND entries whose scope is its own instance and the objective last_delivery_ticks; every other
entry (the uncertified analytic relaxation, other scopes or statuses) is ignored.

Decision order: NOT_COMPARABLE if anything is missing; else PROVEN_BETTER (UB_B < LB_A), PROVEN_NOT_BETTER
(LB_B >= UB_A), BEST_KNOWN_BETTER (UB_B < UB_A), BEST_KNOWN_EQUAL (UB_B == UB_A), BEST_KNOWN_WORSE.

Policy comparison (P17-T07a): when any side has ``source == 'policy'`` a stricter rule applies. The certified
bounds cover plans of the instance validated by the plan validator, not executions under an operation policy,
so the verdict is never PROVEN_*: NOT_COMPARABLE if anything is missing, else BEST_KNOWN_*. The UB of a policy
side needs a FEASIBLE execution accepted by verify_execution; its LB is always None (its bounds are ignored).
The layout rule above is unchanged.
"""
from fms.editor.strings import DIFFERENCE, MISSING_TEXT, NOT_PROVEN_TEXT, VERDICT_SENTENCES

OBJECTIVE = 'last_delivery_ticks'


def _ticks(value):
    return value if type(value) is int and value >= 0 else None


def _upper(side):
    plan = side.get('plan')
    if (side.get('validated') is True and side.get('status') == 'VALIDATED' and isinstance(plan, dict)
            and plan.get('validation_status') == 'SPATIOTEMPORAL_VALIDATED'):
        return _ticks(side.get('last_delivery_ticks'))
    return None


def _lower(side):
    scope = {'instance_hash': side.get('instance_hash'), 'objective': OBJECTIVE}
    usable = [_ticks(entry.get('lower_bound_ticks')) for entry in side.get('bounds') or []
              if isinstance(entry, dict) and entry.get('certified') is True and entry.get('status') == 'BOUND'
              and entry.get('scope') == scope]
    usable = [value for value in usable if value is not None]
    return max(usable) if usable else None


def _policy_upper(side):
    execution = side.get('execution')
    if (side.get('validated') is True and side.get('status') == 'VALIDATED' and isinstance(execution, dict)
            and execution.get('executable') is True
            and execution.get('validation_status') == 'SPATIOTEMPORAL_VALIDATED'):
        return _ticks(side.get('last_delivery_ticks'))
    return None


def _decide(ub_a, lb_a, ub_b, lb_b):
    if ub_b < lb_a:
        return 'PROVEN_BETTER'
    if lb_b >= ub_a:
        return 'PROVEN_NOT_BETTER'
    if ub_b < ub_a:
        return 'BEST_KNOWN_BETTER'
    if ub_b == ub_a:
        return 'BEST_KNOWN_EQUAL'
    return 'BEST_KNOWN_WORSE'


def _sentence(name, delta, missing):
    if name == 'NOT_COMPARABLE':
        return '%s: %s.' % (VERDICT_SENTENCES[name], '; '.join(MISSING_TEXT[code] for code in missing))
    if delta:
        return '%s (%s).' % (VERDICT_SENTENCES[name], DIFFERENCE % (abs(delta), 'better' if delta > 0 else 'worse'))
    return '%s.' % VERDICT_SENTENCES[name]


def _policy_verdict(sides):
    values, missing = {}, set()
    for label in ('A', 'B'):
        side = sides[label]
        if side.get('source') == 'policy':
            ub, lb = _policy_upper(side), None
        else:
            ub, lb = _upper(side), _lower(side)
        if ub is None:
            missing.add(label + '_NO_VALIDATED_PLAN')
        if ub is not None and lb is not None and lb > ub:
            missing.add(label + '_BOUND_ABOVE_PLAN')
        values['ub_' + label.lower()], values['lb_' + label.lower()] = ub, lb
    for key, code in (('order_hash', 'ORDER_NOT_SAME'), ('model_hash', 'MODEL_NOT_SAME')):
        a, b = sides['A'].get(key), sides['B'].get(key)
        if not (isinstance(a, str) and isinstance(b, str) and a == b):
            missing.add(code)
    missing = sorted(missing)
    ub_a, ub_b = values['ub_a'], values['ub_b']
    delta = ub_a - ub_b if ub_a is not None and ub_b is not None else None
    if missing:
        name = 'NOT_COMPARABLE'
    else:
        name = 'BEST_KNOWN_BETTER' if ub_b < ub_a else 'BEST_KNOWN_EQUAL' if ub_b == ub_a else 'BEST_KNOWN_WORSE'
    why = ['BOUND_DOES_NOT_COVER_POLICY']
    sentence = ' '.join([_sentence(name, delta, missing)] + [NOT_PROVEN_TEXT[code] for code in why])
    return dict(verdict=name, sentence=sentence, **values, delta_ticks=delta, missing=missing, why_not_proven=why)


def verdict(comparison):
    """Verdict dict with keys verdict, sentence, ub_a, lb_a, ub_b, lb_b, delta_ticks, missing.

    A policy comparison (any side with source 'policy') adds why_not_proven and is never PROVEN_*."""
    sides = comparison['sides']
    if any(side.get('source') == 'policy' for side in (sides['A'], sides['B'])):
        return _policy_verdict(sides)
    values, missing = {}, set()
    for label in ('A', 'B'):
        side = sides[label]
        ub, lb = _upper(side), _lower(side)
        if ub is None:
            missing.add(label + '_NO_VALIDATED_PLAN')
        if lb is None:
            missing.add(label + '_NO_CERTIFIED_BOUND')
        if ub is not None and lb is not None and lb > ub:
            missing.add(label + '_BOUND_ABOVE_PLAN')
        values['ub_' + label.lower()], values['lb_' + label.lower()] = ub, lb
    for key, code in (('order_hash', 'ORDER_NOT_SAME'), ('model_hash', 'MODEL_NOT_SAME')):
        a, b = sides['A'].get(key), sides['B'].get(key)
        if not (isinstance(a, str) and isinstance(b, str) and a == b):
            missing.add(code)
    missing = sorted(missing)
    ub_a, lb_a, ub_b, lb_b = values['ub_a'], values['lb_a'], values['ub_b'], values['lb_b']
    delta = ub_a - ub_b if ub_a is not None and ub_b is not None else None
    name = 'NOT_COMPARABLE' if missing else _decide(ub_a, lb_a, ub_b, lb_b)
    return dict(verdict=name, sentence=_sentence(name, delta, missing), ub_a=ub_a, lb_a=lb_a, ub_b=ub_b, lb_b=lb_b,
                delta_ticks=delta, missing=missing)
