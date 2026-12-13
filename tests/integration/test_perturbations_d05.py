"""P14-T00e: perturbation instances *_d05 that comply with ARM SEPARATION (D-05, INV-013).

Each *_d05 equals its pre-rule original except ``instance_id`` (+ '_d05') and the ``position``/``reach``
of its arms; it complies with the strict rule, every arm reaches its points and the portability
expectation matrix of experiments/portability.json still holds when moved to the *_d05 versions.
"""
import json
import math
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.simulation.portability import compare
from fms.validation.arm_separation import check_arm_separation, is_pre_rule

ROOT = Path(__file__).resolve().parents[2]
NAMES = ('blocked_access', 'narrow_access', 'portable_cell')
REACH_EPS = 1e-9


def original(name):
    return f'instances/perturbations/{name}.json'


def d05(path):
    assert path.endswith('.json'), path
    return path[:-5] + '_d05.json'


@pytest.mark.parametrize('name', NAMES)
def test_d05_loads_and_complies_with_arm_separation(name):
    instance = load_instance(ROOT / d05(original(name)))
    assert check_arm_separation(instance) == []
    tol = instance.spatial_config.tolerance
    arms = instance.arms
    for i, a in enumerate(arms):
        for b in arms[i + 1:]:
            assert math.dist(a.position, b.position) >= a.reach + b.reach + tol, (a.id, b.id)


@pytest.mark.parametrize('name', NAMES)
def test_d05_equals_original_except_id_and_arm_geometry(name):
    old = json.loads((ROOT / original(name)).read_text(encoding='utf-8'))
    new = json.loads((ROOT / d05(original(name))).read_text(encoding='utf-8'))
    assert new['instance_id'] == old['instance_id'] + '_d05'
    assert set(new) == set(old)
    for key in old:
        if key not in ('instance_id', 'arms'):
            assert new[key] == old[key], key
    assert [a['id'] for a in new['arms']] == [a['id'] for a in old['arms']]
    for a_old, a_new in zip(old['arms'], new['arms']):
        assert set(a_new) == set(a_old)
        for key in a_old:
            if key not in ('position', 'reach'):
                assert a_new[key] == a_old[key], (a_old['id'], key)
        assert a_new['reach'] > 0


@pytest.mark.parametrize('name', NAMES)
def test_d05_arms_reach_their_points(name):
    data = json.loads((ROOT / d05(original(name))).read_text(encoding='utf-8'))
    layout = data['layout']
    docks = {d['id']: d['position'] for d in data['docks']}
    buffers = {b['id']: b['position'] for b in data['buffers']}
    machines = {m['id']: m for m in data['machines']}
    width, height = layout['width'], layout['height']
    for arm in data['arms']:
        x, y = arm['position']
        assert 0 <= x <= width and 0 <= y <= height, arm['id']
        points = []
        for mid in arm.get('compatible_machines') or []:
            m = machines[mid]
            points += [m['position'], buffers[m['in_buffer']], buffers[m['out_buffer']], docks[m['dock']]]
        if arm.get('serves_source'):
            points += [layout['source'], docks[layout['source_dock_id']]]
        if arm.get('serves_sink'):
            points += [layout['sink'], docks[layout['sink_dock_id']]]
        assert points, arm['id']
        for p in points:
            assert math.dist(arm['position'], p) <= arm['reach'] + REACH_EPS, (arm['id'], p)


def test_originals_stay_pre_rule_and_d05_do_not():
    for name in NAMES:
        assert is_pre_rule(load_instance(ROOT / original(name))), name
        assert not is_pre_rule(load_instance(ROOT / d05(original(name)))), name


def test_portability_matrix_holds_on_d05(tmp_path):
    cfg = json.loads((ROOT / 'experiments/portability.json').read_text(encoding='utf-8'))
    cfg['instance'] = d05(cfg['instance'])
    cfg['incompatible_instances'] = [d05(p) for p in cfg['incompatible_instances']]
    cfg['expectations'] = {prof: {d05(p): e for p, e in m.items()} for prof, m in cfg['expectations'].items()}
    assert set(cfg['expectations']['compact_fast']) == {d05(original(n)) for n in NAMES}
    report = compare(cfg, tmp_path / 'out', root=ROOT, code_snapshot='0' * 64)
    assert len(report['rows']) == 18
    assert all(r['assessment']['verdict'] == 'matched' for r in report['rows'])
    assert report['status'] == 'SIMULATED_PORTABILITY_COMPLETED'
