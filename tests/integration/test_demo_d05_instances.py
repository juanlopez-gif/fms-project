"""P14-T00c2: demos cell_d05 / expanded_d05 comply with ARM SEPARATION (D-05) with the same job batch."""
import json
import math
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from fms.domain.schemas import load_instance
from fms.validation.arm_separation import check_arm_separation, is_pre_rule

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / 'instances/demo'
PAIRS = [('cell', 'cell_d05'), ('expanded', 'expanded_d05')]
ARM_FREE_FIELDS = {'position', 'reach', 'compatible_machines'}
EPS = 1e-9


def raw(name):
    return yaml.safe_load((DEMO / f'{name}.yaml').read_text(encoding='utf-8'))


@pytest.mark.parametrize('old,new', PAIRS)
def test_same_batch_except_arms(old, new):
    a, b = raw(old), raw(new)
    assert b['instance_id'] == new
    for key in set(a) | set(b):
        if key in ('instance_id', 'arms'):
            continue
        assert a.get(key) == b.get(key), key
    assert [x['id'] for x in a['arms']] == [x['id'] for x in b['arms']]
    for x, y in zip(a['arms'], b['arms']):
        assert set(x) == set(y)
        for field in set(x) - ARM_FREE_FIELDS:
            assert x[field] == y[field], (x['id'], field)


@pytest.mark.parametrize('new', [n for _, n in PAIRS])
def test_loads_and_separation(new):
    instance = load_instance(DEMO / f'{new}.yaml')
    assert check_arm_separation(instance) == []
    assert is_pre_rule(instance) is False


@pytest.mark.parametrize('new', [n for _, n in PAIRS])
def test_reach_and_coverage(new):
    doc = raw(new)
    points = {}
    for section in ('machines', 'buffers', 'docks'):
        for item in doc[section]:
            points[item['id']] = item['position']
    machines = {m['id']: m for m in doc['machines']}
    width, height = doc['layout']['width'], doc['layout']['height']
    covered = set()
    for arm in doc['arms']:
        base, reach = arm['position'], arm['reach']
        assert 0 <= base[0] <= width and 0 <= base[1] <= height and reach > 0

        def reaches(point):
            return math.dist(base, point) <= reach + EPS
        for mid in arm['compatible_machines']:
            m = machines[mid]
            covered.add(mid)
            for pid in (mid, m['in_buffer'], m['out_buffer'], m['dock']):
                assert reaches(points[pid]), (arm['id'], pid)
        if arm['serves_source']:
            assert reaches(doc['layout']['source']) and reaches(points[doc['layout']['source_dock_id']])
        if arm['serves_sink']:
            assert reaches(doc['layout']['sink']) and reaches(points[doc['layout']['sink_dock_id']])
    assert covered == set(machines)


@pytest.mark.parametrize('new', [n for _, n in PAIRS])
def test_validate_instance_cli(new, tmp_path):
    result = subprocess.run([sys.executable, '-m', 'fms.cli', 'validate-instance',
                             '--instance', str(DEMO / f'{new}.yaml')],
                            cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['arm_separation'] == 'PASS'
