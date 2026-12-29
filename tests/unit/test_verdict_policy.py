"""Verdict of a policy comparison (P17-T07a, INV-014): never PROVEN_*; the layout rule is unchanged."""
import copy

import pytest

from fms.editor.strings import MISSING_TEXT, NOT_PROVEN_TEXT, VERDICT_SENTENCES
from fms.layout.verdict import verdict

WHY = ['BOUND_DOES_NOT_COVER_POLICY']
LAYOUT_KEYS = {'verdict', 'sentence', 'ub_a', 'lb_a', 'ub_b', 'lb_b', 'delta_ticks', 'missing'}


def bound(lb, instance_hash='h'):
    return dict(name='machine_load', stage='bound', lower_bound_ticks=lb, certified=True, status='BOUND',
                scope=dict(instance_hash=instance_hash, objective='last_delivery_ticks'))


def plan_side(ub, bounds=()):
    return dict(source='file', move=None, instance_hash='h', order_hash='o', model_hash='m', validated=True,
                status='VALIDATED', reasons=[], last_delivery_ticks=ub, bounds=list(bounds),
                plan=dict(path='A/plan.json', plan_hash='p', validation_status='SPATIOTEMPORAL_VALIDATED'))


def policy_side(ub, bounds=(), pick='oldest_request', vehicle='nearest_free'):
    return dict(source='policy', move=None, instance_hash='h', order_hash='o', model_hash='m', validated=True,
                status='VALIDATED', reasons=[], last_delivery_ticks=ub, bounds=list(bounds), plan=None,
                policy={'pick': {'name': pick, 'version': 1}, 'vehicle': {'name': vehicle, 'version': 1}},
                execution=dict(strategy='S1', status='FEASIBLE', executable=True,
                               validation_status='SPATIOTEMPORAL_VALIDATED', config={}))


def doc(a, b):
    return dict(sides=dict(A=a, B=b))


def test_would_be_proven_better_is_best_known_better():
    layout = verdict(doc(plan_side(100, [bound(50)]), plan_side(5, [bound(1)])))
    assert layout['verdict'] == 'PROVEN_BETTER' and set(layout) == LAYOUT_KEYS
    result = verdict(doc(plan_side(100, [bound(50)]), policy_side(5, [bound(1)])))
    assert result['verdict'] == 'BEST_KNOWN_BETTER'
    assert (result['ub_a'], result['lb_a'], result['ub_b'], result['lb_b']) == (100, 50, 5, None)
    assert result['delta_ticks'] == 95 and result['missing'] == [] and result['why_not_proven'] == WHY
    assert set(result) == LAYOUT_KEYS | {'why_not_proven'}
    assert result['sentence'].startswith(VERDICT_SENTENCES['BEST_KNOWN_BETTER'])
    assert result['sentence'].endswith(NOT_PROVEN_TEXT['BOUND_DOES_NOT_COVER_POLICY'])


def test_injected_bound_on_policy_side_is_ignored():
    result = verdict(doc(plan_side(100, [bound(50)]), policy_side(300, [bound(200)])))
    assert result['verdict'] == 'BEST_KNOWN_WORSE' and result['lb_b'] is None
    result = verdict(doc(policy_side(300, [bound(200)]), plan_side(100, [bound(50)])))
    assert result['verdict'] == 'BEST_KNOWN_BETTER' and result['lb_a'] is None and result['lb_b'] == 50


def test_policy_against_policy():
    result = verdict(doc(policy_side(12), policy_side(12, pick='blocking_buffer_first')))
    assert result['verdict'] == 'BEST_KNOWN_EQUAL' and result['delta_ticks'] == 0 and result['why_not_proven'] == WHY
    assert verdict(doc(policy_side(12), policy_side(10)))['verdict'] == 'BEST_KNOWN_BETTER'
    assert verdict(doc(policy_side(12), policy_side(14)))['verdict'] == 'BEST_KNOWN_WORSE'


@pytest.mark.parametrize('field, value', [
    (('execution', 'executable'), False), (('execution', 'validation_status'), 'INVALID'),
    (('execution', 'status'), None), (('validated',), False), (('status',), 'NO_VALIDATED_PLAN'),
    (('last_delivery_ticks',), None), (('last_delivery_ticks',), -1), (('last_delivery_ticks',), 12.0),
])
def test_policy_side_without_accepted_execution_has_no_value(field, value):
    side = policy_side(12)
    target = side
    for key in field[:-1]:
        target = target[key]
    target[field[-1]] = value
    if field == ('execution', 'status'):
        side.pop('execution')
    result = verdict(doc(plan_side(100, [bound(50)]), side))
    assert result['verdict'] == 'NOT_COMPARABLE' and result['missing'] == ['B_NO_VALIDATED_PLAN']
    assert result['ub_b'] is None and result['delta_ticks'] is None and result['why_not_proven'] == WHY
    assert MISSING_TEXT['B_NO_VALIDATED_PLAN'] in result['sentence']


def test_other_missing_codes():
    result = verdict(doc(plan_side(40, [bound(50)]), policy_side(12)))
    assert result['verdict'] == 'NOT_COMPARABLE' and result['missing'] == ['A_BOUND_ABOVE_PLAN']
    b = policy_side(12)
    b['model_hash'] = 'other'
    assert verdict(doc(policy_side(12), b))['missing'] == ['MODEL_NOT_SAME']
    b = policy_side(12)
    b['order_hash'] = None
    assert verdict(doc(policy_side(12), b))['missing'] == ['ORDER_NOT_SAME']
    result = verdict(doc(plan_side(100), policy_side(12)))
    assert result['verdict'] == 'BEST_KNOWN_BETTER' and not any('CERTIFIED' in code for code in result['missing'])


def test_never_proven_and_input_untouched():
    for ub_b in range(0, 120, 7):
        for lb_b in (None, 0, ub_b, 500):
            a, b = plan_side(100, [bound(50)]), policy_side(ub_b, [] if lb_b is None else [bound(lb_b)])
            document = doc(a, b)
            before = copy.deepcopy(document)
            result = verdict(document)
            assert not result['verdict'].startswith('PROVEN') and document == before
            assert result == verdict(copy.deepcopy(document))


def test_layout_rule_unchanged():
    result = verdict(doc(plan_side(100, [bound(50)]), plan_side(300, [bound(200)])))
    assert result['verdict'] == 'PROVEN_NOT_BETTER' and set(result) == LAYOUT_KEYS
    result = verdict(doc(plan_side(100), plan_side(90)))
    assert result['verdict'] == 'NOT_COMPARABLE' and 'A_NO_CERTIFIED_BOUND' in result['missing']
