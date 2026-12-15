"""P14-T00i2: instances/tiny/mission_*_d05.json (D-05 compliant versions of the five mission_* instances).

Each *_d05 instance is its original with instance_id + "_d05" and the arm geometry of
parallel_two_jobs_d05 (R0, R_source, R_sink moved/shrunk; R1 unchanged). The values of the D-02
production method (spatial-portfolio, portfolio) were measured on the new instances; they are FEASIBLE
plans, not optima, and they are not inherited from (nor compared with) the originals, which stay
untouched in the pre_rule registry.
"""
import json
import math
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.validation.arm_separation import check_arm_separation, is_pre_rule

ROOT = Path(__file__).resolve().parents[2]

# name -> (objective, movement_objective) measured with spatial-portfolio / portfolio on the *_d05 instance
MEASURED = {
    'mission_interleaving': (42, 35),
    'mission_interleaving_detour': (44, 37),
    'mission_wait': (10, 6),
    'mission_bounded_buffer': (52, 20),
    'mission_handoff': (31, 26),
}

EXPECTED_ARMS = {
    'R0': ([3.0, 2.0], 1.05),
    'R_source': ([1.0, 1.8], 0.85),
    'R_sink': ([5.0, 1.8], 0.85),
}

NAMES = sorted(MEASURED)


def _paths(name):
    return ROOT / f'instances/tiny/{name}_d05.json', ROOT / f'instances/tiny/{name}.json'


@pytest.mark.parametrize('name', NAMES)
def test_mission_d05_arm_separation_and_registry(name):
    new_path, old_path = _paths(name)
    new = load_instance(new_path)
    old = load_instance(old_path)
    assert check_arm_separation(new) == []
    assert not is_pre_rule(new)
    assert check_arm_separation(old) != []
    assert is_pre_rule(old)
    tolerance = new.spatial_config.tolerance
    arms = new.arms
    for i, a in enumerate(arms):
        for b in arms[i + 1:]:
            assert math.dist(a.position, b.position) >= a.reach + b.reach + tolerance


@pytest.mark.parametrize('name', NAMES)
def test_mission_d05_differs_only_in_id_and_arms(name):
    new_path, old_path = _paths(name)
    new = json.loads(new_path.read_text())
    old = json.loads(old_path.read_text())
    assert new['instance_id'] == old['instance_id'] + '_d05'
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


@pytest.mark.parametrize('name', NAMES)
def test_mission_d05_spatial_portfolio_measured(name, tmp_path):
    new_path, _ = _paths(name)
    out = tmp_path / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(new_path), '--out', str(out)]) == 0
    report = json.loads((out / 'spatial_report.json').read_text())
    assert report['executable'] is True and report['trace_status'] == 'COMPLETED'
    plan = json.loads((out / 'plan.json').read_text())
    assert plan['status'] == 'FEASIBLE'
    assert (plan['objective'], plan['movement_objective']) == MEASURED[name]
