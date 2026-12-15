"""P14-T00i3: instances/tiny/parallel_static_blocker_d05.json (D-05 compliant version of parallel_static_blocker).

The value (14, 6) of the D-02 production method (spatial-portfolio, portfolio) was measured on
this instance; it is a FEASIBLE plan (trivial bound), not an optimum, and it is not inherited from
parallel_static_blocker.json, which stays untouched in the pre_rule registry.
"""
import json
import math
from pathlib import Path

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.validation.arm_separation import check_arm_separation, is_pre_rule

ROOT = Path(__file__).resolve().parents[2]
NEW = ROOT / 'instances/tiny/parallel_static_blocker_d05.json'
OLD = ROOT / 'instances/tiny/parallel_static_blocker.json'

EXPECTED_ARMS = {
    'R0': ([3.0, 2.0], 1.05),
    'R_source': ([1.0, 1.8], 0.85),
    'R_sink': ([5.0, 1.8], 0.85),
}


def test_parallel_static_blocker_d05_arm_separation_and_registry():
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


def test_parallel_static_blocker_d05_differs_only_in_id_and_arms():
    new = json.loads(NEW.read_text())
    old = json.loads(OLD.read_text())
    assert new['instance_id'] == 'audit_static_blocker_v1_d05'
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
        if a_old['id'] in EXPECTED_ARMS:
            assert (a_new['position'], a_new['reach']) == EXPECTED_ARMS[a_new['id']]
        else:
            assert a_new == a_old


def test_parallel_static_blocker_d05_spatial_portfolio_measured(tmp_path):
    out = tmp_path / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(NEW), '--out', str(out)]) == 0
    report = json.loads((out / 'spatial_report.json').read_text())
    assert report['executable'] is True and report['trace_status'] == 'COMPLETED'
    plan = json.loads((out / 'plan.json').read_text())
    assert plan['status'] == 'FEASIBLE'
    assert (plan['objective'], plan['movement_objective']) == (14, 6)
