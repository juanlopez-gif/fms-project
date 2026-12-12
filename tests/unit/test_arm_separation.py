"""ARM SEPARATION (D-05, INV-013): check_arm_separation, mutations of p0.yaml and the pre-rule registry."""
import ast
import glob
import itertools
import json
import math
from pathlib import Path

import pytest
import yaml

from fms.domain.schemas import load_instance
from fms.validation.arm_separation import check_arm_separation, is_pre_rule

ROOT = Path(__file__).resolve().parents[2]
P0 = ROOT / 'instances/tiny/p0.yaml'
CELL = ROOT / 'instances/demo/cell.yaml'
MODULE = ROOT / 'src/fms/validation/arm_separation.py'
REGISTRY = ROOT / 'src/fms/validation/arm_separation_pre_rule.json'
TOL = 1e-8


def mutated_p0(tmp_path, positions):
    raw = yaml.safe_load(P0.read_text(encoding='utf-8'))
    for arm in raw['arms']:
        if arm['id'] in positions:
            arm['position'] = positions[arm['id']]
    path = tmp_path / 'p0_mutated.yaml'
    path.write_text(yaml.safe_dump(raw), encoding='utf-8')
    return load_instance(path)


def assert_single(violations, pair, distance, minimum):
    assert len(violations) == 1
    v = violations[0]
    assert v['code'] == 'ARM_SEPARATION'
    assert (v['arm_a'], v['arm_b']) == pair
    assert v['distance'] == distance
    assert v['minimum'] == minimum
    assert v['message'] == f'ARM_SEPARATION: {pair[0]}-{pair[1]} distance {distance!r} < minimum {minimum!r}'


def test_intact_p0_complies():
    instance = load_instance(P0)
    assert instance.spatial_config.tolerance == TOL
    assert check_arm_separation(instance) == []
    assert not is_pre_rule(instance)


def test_mutation_below_minimum_rejected(tmp_path):
    violations = check_arm_separation(mutated_p0(tmp_path, {'r1': [4.0, 6.0]}))
    assert_single(violations, ('r1', 'r_source'), 3.0, 3.0 + 2.0 + TOL)


def test_exact_limit_without_tolerance_rejected(tmp_path):
    instance = mutated_p0(tmp_path, {'r1': [6.0, 6.0]})
    r1, r_source = instance.arms[0], instance.arms[1]
    assert math.dist(r1.position, r_source.position) == r1.reach + r_source.reach
    violations = check_arm_separation(instance)
    assert_single(violations, ('r1', 'r_source'), 5.0, 5.0 + TOL)
    assert violations[0]['message'] == 'ARM_SEPARATION: r1-r_source distance 5.0 < minimum 5.00000001'


def test_just_above_minimum_complies(tmp_path):
    assert check_arm_separation(mutated_p0(tmp_path, {'r1': [6.5, 6.0]})) == []


def test_dock_arm_invading_rejected(tmp_path):
    violations = check_arm_separation(mutated_p0(tmp_path, {'r_sink': [14.0, 6.0]}))
    assert_single(violations, ('r1', 'r_sink'), 4.0, 3.0 + 2.0 + TOL)


def test_cell_yaml_violating_pairs():
    violations = check_arm_separation(load_instance(CELL))
    assert [(v['arm_a'], v['arm_b']) for v in violations] == [('R0', 'R1'), ('R0', 'R_source')]
    assert violations[0]['message'] == 'ARM_SEPARATION: R0-R1 distance 4.0 < minimum 8.00000001'
    assert violations[1]['message'] == 'ARM_SEPARATION: R0-R_source distance 5.0 < minimum 6.00000001'
    assert all(v['code'] == 'ARM_SEPARATION' for v in violations)


def test_module_does_not_import_generators():
    forbidden = ('fms.scheduling', 'fms.routing', 'fms.layout', 'fms.simulation', 'fms.experiments', 'fms.cli')
    for node in ast.walk(ast.parse(MODULE.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, 'relative import'
            names = [node.module or '']
        else:
            continue
        assert not any(name.startswith(forbidden) for name in names), names


def independent_violations(instance):
    tol = instance.spatial_config.tolerance
    return [(a.id, b.id) for a, b in itertools.combinations(instance.arms, 2)
            if math.dist(a.position, b.position) < a.reach + b.reach + tol]


def loadable_instances():
    found = {}
    for path in sorted(glob.glob(str(ROOT / 'instances' / '**' / '*'), recursive=True)):
        if not path.endswith(('.yaml', '.yml', '.json')):
            continue
        try:
            found[str(Path(path).relative_to(ROOT))] = load_instance(path)
        except Exception:
            pass
    return found


def test_arm_separation_pre_rule_registry_matches_measurement():
    instances = loadable_instances()
    violating = {rel for rel, inst in instances.items() if independent_violations(inst)}
    assert (len(instances), len(violating)) == (40, 25)
    data = json.loads(REGISTRY.read_text(encoding='utf-8'))
    entries = data['entries'] if isinstance(data, dict) else data
    assert len(entries) == 25
    assert {e['path'] for e in entries} == violating
    for entry in entries:
        instance = instances[entry['path']]
        assert entry['content_hash'] == instance.content_hash()
        assert entry['measured_on'] == '2026-12-12' and entry['adr'] == 'D-05'
        assert is_pre_rule(instance)
    for rel, instance in instances.items():
        assert [(v['arm_a'], v['arm_b']) for v in check_arm_separation(instance)] == independent_violations(instance)
        assert is_pre_rule(instance) == (rel in violating)


def test_pre_rule_is_by_content_hash_not_name(tmp_path):
    raw = yaml.safe_load(CELL.read_text(encoding='utf-8'))
    raw['horizon'] = int(raw['horizon']) + 1
    copy = tmp_path / 'cell.yaml'
    copy.write_text(yaml.safe_dump(raw), encoding='utf-8')
    edited = load_instance(copy)
    assert check_arm_separation(edited)
    assert not is_pre_rule(edited)
