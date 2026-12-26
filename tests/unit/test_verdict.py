"""fms.layout.verdict: comparison verdict table, decision order, missing codes and purity (P16-T04, INV-014)."""
import copy
import itertools

import pytest

from fms.editor.strings import MISSING_TEXT, VERDICT_SENTENCES
from fms.layout.verdict import verdict

OBJ = 'last_delivery_ticks'
KEYS = {'verdict', 'sentence', 'ub_a', 'lb_a', 'ub_b', 'lb_b', 'delta_ticks', 'missing'}
VERDICTS = {'PROVEN_BETTER', 'BEST_KNOWN_BETTER', 'BEST_KNOWN_EQUAL', 'BEST_KNOWN_WORSE', 'PROVEN_NOT_BETTER',
            'NOT_COMPARABLE'}
CODES = {'A_NO_VALIDATED_PLAN', 'B_NO_VALIDATED_PLAN', 'A_NO_CERTIFIED_BOUND', 'B_NO_CERTIFIED_BOUND',
         'A_BOUND_ABOVE_PLAN', 'B_BOUND_ABOVE_PLAN', 'ORDER_NOT_SAME', 'MODEL_NOT_SAME'}


def bound(lb, ihash, certified=True, status='BOUND', objective=OBJ):
    return dict(name='job_chain_travel', stage='certified_bound', lower_bound_ticks=lb, certified=certified,
                status=status, scope=dict(instance_hash=ihash, objective=objective))


def side(label, ub, lb, validated=True, order='o' * 64, model='m' * 64, bounds=None):
    ihash = label.lower() * 64
    s = dict(source='file', move=None, instance_hash=ihash, order_hash=order, model_hash=model,
             validated=validated, status='VALIDATED' if validated else 'NO_VALIDATED_PLAN',
             reasons=[] if validated else ['solve exit 3'],
             plan=dict(path='x/plan.json', plan_hash='p' * 64, validation_status='SPATIOTEMPORAL_VALIDATED')
             if validated else None,
             last_delivery_ticks=ub if validated else None)
    relaxation = dict(name='analytic', stage='analytic_relaxation', lower_bound_ticks=10 ** 6, certified=False,
                      status='BOUND', scope=dict(instance_hash=ihash, objective=OBJ))
    s['bounds'] = [relaxation] + (bounds(ihash) if bounds else ([] if lb is None else [bound(lb, ihash)]))
    return s


def doc(a, b):
    return dict(schema_version='2', preset={}, sides=dict(A=a, B=b), timing=dict(wall_seconds=1.0))


def expected(ua, la, ub, lb):
    """Independent restatement of the plan table for complete, coherent data."""
    if ub < la:
        return 'PROVEN_BETTER'
    if lb >= ua:
        return 'PROVEN_NOT_BETTER'
    return 'BEST_KNOWN_BETTER' if ub < ua else 'BEST_KNOWN_EQUAL' if ub == ua else 'BEST_KNOWN_WORSE'


@pytest.mark.parametrize('ua,la,ub,lb', list(itertools.product(range(5), [None, *range(5)], range(5),
                                                                  [None, *range(5)])))
def test_every_interval_configuration_with_ties_and_missing_bounds(ua, la, ub, lb):
    d = doc(side('A', ua, la), side('B', ub, lb))
    frozen = copy.deepcopy(d)
    r = verdict(d)
    assert d == frozen
    assert set(r) == KEYS
    assert (r['ub_a'], r['lb_a'], r['ub_b'], r['lb_b'], r['delta_ticks']) == (ua, la, ub, lb, ua - ub)
    missing = sorted(({'A_NO_CERTIFIED_BOUND'} if la is None else set())
                     | ({'B_NO_CERTIFIED_BOUND'} if lb is None else set())
                     | ({'A_BOUND_ABOVE_PLAN'} if la is not None and la > ua else set())
                     | ({'B_BOUND_ABOVE_PLAN'} if lb is not None and lb > ub else set()))
    assert r['missing'] == missing
    if missing:
        assert r['verdict'] == 'NOT_COMPARABLE'
        assert all(MISSING_TEXT[code] in r['sentence'] for code in missing)
    else:
        assert r['verdict'] == expected(ua, la, ub, lb)
        if ua != ub:
            assert str(abs(ua - ub)) in r['sentence']
    if r['verdict'] == 'PROVEN_BETTER':
        assert ub < la
    if r['verdict'] == 'PROVEN_NOT_BETTER':
        assert lb >= ua


def test_plan_example_a_830_960():
    a = side('A', 960, 830)
    r = verdict(doc(a, side('B', 920, 0)))
    assert r['verdict'] == 'BEST_KNOWN_BETTER' and r['delta_ticks'] == 40 and '40' in r['sentence']
    r = verdict(doc(a, side('B', 820, 0)))
    assert r['verdict'] == 'PROVEN_BETTER' and r['delta_ticks'] == 140 and '140' in r['sentence']


def test_tie_with_lower_bound_is_not_proven_better():
    assert verdict(doc(side('A', 960, 830), side('B', 830, 0)))['verdict'] == 'BEST_KNOWN_BETTER'


def test_equal_plans_with_b_bound_at_a_plan_is_proven_not_better():
    r = verdict(doc(side('A', 960, 830), side('B', 960, 960)))
    assert r['verdict'] == 'PROVEN_NOT_BETTER' and r['delta_ticks'] == 0


def test_lower_bound_is_max_of_usable_bounds_only():
    def bounds(h):
        return [bound(2, h), bound(9, h, certified=False), bound(8, h, certified='true'), bound(7, h, status='DONE'),
                bound(6, 'other'), bound(5, h, objective='makespan_lb'), bound(True, h), bound(4.0, h),
                bound('4', h), bound(-1, h), bound(None, h), bound(1, h)]
    r = verdict(doc(side('A', 10, None, bounds=bounds), side('B', 3, 0)))
    assert r['lb_a'] == 2 and r['verdict'] == 'BEST_KNOWN_BETTER'


@pytest.mark.parametrize('bad', [lambda h: [bound(3, h, certified=False)], lambda h: [bound(3, 'other')],
                                 lambda h: [bound(3, h, objective='makespan_lb')], lambda h: [bound(3, h, status='X')],
                                 lambda h: [bound(True, h)], lambda h: [bound(3.0, h)], lambda h: [bound('3', h)],
                                 lambda h: [bound(-1, h)], lambda h: [bound(None, h)], lambda h: []])
def test_unusable_bounds_are_ignored(bad):
    r = verdict(doc(side('A', 3, None, bounds=bad), side('B', 1, 0)))
    assert r['verdict'] == 'NOT_COMPARABLE' and r['missing'] == ['A_NO_CERTIFIED_BOUND'] and r['lb_a'] is None
    assert r['delta_ticks'] == 2


@pytest.mark.parametrize('ub', [True, 1.0, '1', -1, None])
def test_bad_plan_values_are_no_validated_plan(ub):
    b = side('B', 1, 0)
    b['last_delivery_ticks'] = ub
    r = verdict(doc(side('A', 3, 3), b))
    assert r['missing'] == ['B_NO_VALIDATED_PLAN'] and r['ub_b'] is None and r['delta_ticks'] is None


@pytest.mark.parametrize('change', [dict(validated='yes'), dict(status='NO_VALIDATED_PLAN'), dict(plan=None),
                                    dict(plan=dict(validation_status='EXECUTABLE'))])
def test_plan_needs_independent_validation(change):
    b = side('B', 1, 0)
    b.update(change)
    r = verdict(doc(side('A', 3, 3), b))
    assert r['verdict'] == 'NOT_COMPARABLE' and r['missing'] == ['B_NO_VALIDATED_PLAN']


def test_unvalidated_sides():
    r = verdict(doc(side('A', 3, 3, validated=False), side('B', 1, None, validated=False)))
    assert r['missing'] == ['A_NO_VALIDATED_PLAN', 'B_NO_CERTIFIED_BOUND', 'B_NO_VALIDATED_PLAN']
    assert r['lb_a'] == 3 and r['ub_a'] is None and r['delta_ticks'] is None


@pytest.mark.parametrize('key,code', [('order_hash', 'ORDER_NOT_SAME'), ('model_hash', 'MODEL_NOT_SAME')])
@pytest.mark.parametrize('a,b', [('x' * 64, 'y' * 64), (None, None), (5, 5), ('x' * 64, None)])
def test_order_and_model_must_be_known_and_equal(key, code, a, b):
    sa, sb = side('A', 3, 3), side('B', 1, 0)
    sa[key], sb[key] = a, b
    r = verdict(doc(sa, sb))
    assert r['verdict'] == 'NOT_COMPARABLE' and r['missing'] == [code]
    assert MISSING_TEXT[code] in r['sentence'] and r['delta_ticks'] == 2


def test_bound_above_plan_and_all_codes_reported_sorted():
    r = verdict(doc(side('A', 3, 4), side('B', 1, 2, order='x' * 64, model=None)))
    assert r['missing'] == ['A_BOUND_ABOVE_PLAN', 'B_BOUND_ABOVE_PLAN', 'MODEL_NOT_SAME', 'ORDER_NOT_SAME']


def test_rejected_move_side_is_not_comparable():
    b = dict(source='move', move={}, instance_hash=None, order_hash=None, model_hash=None, validated=False,
             status='NO_VALIDATED_PLAN', reasons=['move REJECTED: ARM_REACH'], plan=None, bounds=[],
             last_delivery_ticks=None)
    r = verdict(doc(side('A', 3, 3), b))
    assert r['missing'] == ['B_NO_CERTIFIED_BOUND', 'B_NO_VALIDATED_PLAN', 'MODEL_NOT_SAME', 'ORDER_NOT_SAME']


def test_timing_and_previous_verdict_are_ignored():
    d = doc(side('A', 960, 830), side('B', 920, 0))
    base = verdict(d)
    d['timing'] = dict(wall_seconds=99.0, A_solve_seconds=1.0)
    d['verdict'] = dict(verdict='PROVEN_BETTER')
    assert verdict(d) == base


def test_texts_are_centralised():
    assert set(VERDICT_SENTENCES) == VERDICTS and len(set(VERDICT_SENTENCES.values())) == 6
    assert all(isinstance(v, str) and v.strip() for v in VERDICT_SENTENCES.values())
    assert set(MISSING_TEXT) == CODES and all(isinstance(v, str) and v.strip() for v in MISSING_TEXT.values())


def test_verdict_module_does_no_io():
    import fms.layout.verdict as module
    source = open(module.__file__).read()
    for name in ('import os', 'subprocess', 'pathlib', 'open(', 'print('):
        assert name not in source
