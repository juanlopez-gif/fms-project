"""Exact oracle of instances/tiny/p6_joint_d05.json (D-05 compliant tiny joint instance).

The expected value (12, 4) of p6_joint_d05 was measured on this instance by exhaustive
enumeration (enumerate_joint) and confirmed by a second method (CP-SAT, spacetime_model)
and by the horizon-11 infeasibility proof. It is not inherited from p6_joint.json, whose
own oracle lives in tests/unit/test_spacetime_enumeration.py and is not touched here.
Hand calculation: 6 handling ticks + 2 process ticks + 2+2 loaded travel ticks = 12;
movement 4 (docks unchanged).
"""
import json
import math
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.routing import spacetime_model
from fms.routing.graph import build_graph
from fms.validation.arm_separation import check_arm_separation, is_pre_rule
from fms.validation.spacetime_enumeration import enumerate_joint

ROOT = Path(__file__).parents[2]
NEW = ROOT / 'instances/tiny/p6_joint_d05.json'
OLD = ROOT / 'instances/tiny/p6_joint.json'

EXPECTED_ARMS = {
    'R0': ([3.0, 2.0], 1.05),
    'R_source': ([1.0, 1.8], 0.85),
    'R_sink': ([5.0, 1.8], 0.85),
}


def graphs(instance):
    return {v.id: build_graph(instance, v) for v in instance.vehicles}


def oracle(instance):
    return enumerate_joint(instance, graphs(instance))


def test_p6_joint_d05_enumeration_optimum():
    result = oracle(load_instance(NEW))
    assert result['exhaustive'] and result['status'] == 'OPTIMAL'
    assert (result['objective'], result['secondary_objective']) == (12, 4)
    assert result['states'] > 0 and result['transitions'] > result['states']


def test_p6_joint_d05_horizon_11_infeasible():
    raw = load_instance(NEW).model_dump()
    raw['horizon'] = 11
    result = oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and result['status'] == 'INFEASIBLE'
    assert result['objective'] is None


def test_p6_joint_d05_cpsat_agrees():
    instance = load_instance(NEW)
    plan = spacetime_model.solve(instance, graphs=graphs(instance), root=ROOT)
    assert plan.status == 'OPTIMAL'
    assert (plan.objective, plan.movement_objective) == (12, 4)


def test_p6_joint_d05_arm_separation_and_registry():
    new = load_instance(NEW)
    old = load_instance(OLD)
    assert check_arm_separation(new) == []
    assert not is_pre_rule(new)
    assert check_arm_separation(old) != []
    assert is_pre_rule(old)
    tolerance = new.spatial_config.tolerance
    arms = new.arms
    for i, a in enumerate(arms):
        for b in arms[i + 1:]:
            assert math.dist(a.position, b.position) >= a.reach + b.reach + tolerance


def test_p6_joint_d05_differs_from_p6_joint_only_in_id_and_arms():
    new = json.loads(NEW.read_text())
    old = json.loads(OLD.read_text())
    assert new['instance_id'] == 'joint_tiny_proposal_d05'
    assert set(new) == set(old)
    for key in old:
        if key not in ('instance_id', 'arms'):
            assert new[key] == old[key], key
    assert [a['id'] for a in new['arms']] == [a['id'] for a in old['arms']]
    for a_new, a_old in zip(new['arms'], old['arms']):
        assert list(a_new) == list(a_old)
        for field in a_old:
            if field not in ('position', 'reach'):
                assert a_new[field] == a_old[field], (a_old['id'], field)
        assert (a_new['position'], a_new['reach']) == EXPECTED_ARMS[a_new['id']]
