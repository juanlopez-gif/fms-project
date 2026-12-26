"""Comparison verdict of two layouts from a comparison.json document (P16-T04, INV-014 COMPARISON HONESTY).

Pure function: no I/O, input never modified, deterministic. ``timing`` and ``verdict`` keys are ignored.

UB of a side = last_delivery_ticks of an independently validated plan (INV-007). LB of a side = max of its
certified BOUND entries whose scope is its own instance and the objective last_delivery_ticks; every other
entry (the uncertified analytic relaxation, other scopes or statuses) is ignored.

Decision order: NOT_COMPARABLE if anything is missing; else PROVEN_BETTER (UB_B < LB_A), PROVEN_NOT_BETTER
(LB_B >= UB_A), BEST_KNOWN_BETTER (UB_B < UB_A), BEST_KNOWN_EQUAL (UB_B == UB_A), BEST_KNOWN_WORSE.
"""
from fms.editor.strings import DIFFERENCE, MISSING_TEXT, VERDICT_SENTENCES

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


def verdict(comparison):
    """Verdict dict with keys verdict, sentence, ub_a, lb_a, ub_b, lb_b, delta_ticks, missing."""
    sides = comparison['sides']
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
