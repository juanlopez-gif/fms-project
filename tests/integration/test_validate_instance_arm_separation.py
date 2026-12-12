"""`fms validate-instance` applies ARM SEPARATION (D-05) through the installed package (subprocess)."""
import json
from pathlib import Path
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]


def validate(path, cwd):
    return subprocess.run([sys.executable, '-m', 'fms.cli', 'validate-instance', '--instance', str(path)],
                          cwd=cwd, capture_output=True, text=True)


def rejection(result):
    assert result.returncode == 2, (result.stdout, result.stderr)
    doc = json.loads(result.stderr.strip().splitlines()[-1])
    assert doc['error'] == 'ARM_SEPARATION'
    return doc


def test_cell_yaml_rejected_as_pre_rule(tmp_path):
    doc = rejection(validate(ROOT / 'instances/demo/cell.yaml', tmp_path))
    assert doc['pre_rule'] is True
    assert 'ARM_SEPARATION: R0-R1 distance 4.0 < minimum 8.00000001' in doc['detail']
    assert 'ARM_SEPARATION: R0-R_source distance 5.0 < minimum 6.00000001' in doc['detail']
    assert [(v['arm_a'], v['arm_b']) for v in doc['violations']] == [('R0', 'R1'), ('R0', 'R_source')]


def test_p0_yaml_passes(tmp_path):
    result = validate(ROOT / 'instances/tiny/p0.yaml', tmp_path)
    assert result.returncode == 0, result.stderr
    doc = json.loads(result.stdout)
    assert doc['valid'] is True and doc['arm_separation'] == 'PASS'
    assert doc['instance_id'] == 'one_piece' and 'arm_separation' in doc['scope']


def test_mutated_p0_yaml_rejected_not_pre_rule(tmp_path):
    raw = yaml.safe_load((ROOT / 'instances/tiny/p0.yaml').read_text(encoding='utf-8'))
    for arm in raw['arms']:
        if arm['id'] == 'r1':
            arm['position'] = [6.0, 6.0]
    path = tmp_path / 'p0.yaml'
    path.write_text(yaml.safe_dump(raw), encoding='utf-8')
    doc = rejection(validate(path, tmp_path))
    assert doc['pre_rule'] is False
    assert doc['detail'] == 'ARM_SEPARATION: r1-r_source distance 5.0 < minimum 5.00000001'
