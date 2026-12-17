"""P14 battery (experiments/p14_battery.yaml, P14-T00k): every member complies with D-05 (INV-013).

Each instance must exist, load, match its registered content_hash (INV-012), not be in the pre_rule
registry and pass check_arm_separation. The negative cases prove the same checker rejects a battery
with a pre-rule instance (instances/demo/cell.yaml) or with an altered content_hash.
"""
import copy
from pathlib import Path

import pytest
import yaml

from fms.domain.schemas import load_instance
from fms.validation.arm_separation import check_arm_separation, is_pre_rule

ROOT = Path(__file__).resolve().parents[2]
BATTERY = ROOT / 'experiments' / 'p14_battery.yaml'
CATEGORIES = {'demo', 'tiny_exact', 'tiny', 'perturbation', 'benchmark'}


def load_battery():
    return yaml.safe_load(BATTERY.read_text(encoding='utf-8'))


def battery_errors(battery):
    """Return the list of reasons why the battery is not acceptable (empty when it is)."""
    errors = []
    entries = battery.get('instances') or []
    paths = [entry.get('path') for entry in entries]
    for path in sorted({p for p in paths if paths.count(p) > 1}):
        errors.append(f'{path}: duplicated path')
    for entry in entries:
        path, category, digest = entry.get('path'), entry.get('category'), entry.get('content_hash')
        if category not in CATEGORIES:
            errors.append(f'{path}: unknown category {category!r}')
        file = ROOT / path
        if not file.is_file():
            errors.append(f'{path}: missing file')
            continue
        try:
            instance = load_instance(file)
        except Exception as exc:  # noqa: BLE001 - any load failure rejects the member
            errors.append(f'{path}: does not load ({exc})')
            continue
        if instance.content_hash() != digest:
            errors.append(f'{path}: content_hash mismatch')
        if is_pre_rule(instance):
            errors.append(f'{path}: pre_rule instance')
        errors.extend(f'{path}: {v["message"]}' for v in check_arm_separation(instance))
    return errors


def test_battery_header_and_size():
    battery = load_battery()
    assert battery['schema_version'] == '1'
    assert battery['battery_id'] == 'p14_battery'
    assert battery['adr'] == 'D-05'
    assert len(battery['excluded']) >= 3
    assert all(item.get('pattern') and item.get('reason') for item in battery['excluded'])
    assert len(battery['instances']) == 28


def test_battery_paths_unique_and_categories_known():
    entries = load_battery()['instances']
    paths = [entry['path'] for entry in entries]
    assert len(paths) == len(set(paths))
    assert {entry['category'] for entry in entries} <= CATEGORIES
    assert all(len(entry['content_hash']) == 64 for entry in entries)


@pytest.mark.parametrize('entry', load_battery()['instances'], ids=lambda e: e['path'])
def test_member_loads_matches_hash_and_complies(entry):
    file = ROOT / entry['path']
    assert file.is_file()
    instance = load_instance(file)
    assert instance.content_hash() == entry['content_hash']
    assert is_pre_rule(instance) is False
    assert check_arm_separation(instance) == []


def test_whole_battery_has_no_errors():
    assert battery_errors(load_battery()) == []


def test_battery_with_pre_rule_instance_is_rejected():
    battery = copy.deepcopy(load_battery())
    cell = 'instances/demo/cell.yaml'
    battery['instances'].append({'path': cell, 'category': 'demo',
                                 'content_hash': load_instance(ROOT / cell).content_hash()})
    errors = [e for e in battery_errors(battery) if e.startswith(cell)]
    assert errors
    assert any('ARM_SEPARATION' in e for e in errors)
    assert any('pre_rule' in e for e in errors)
    assert not any('content_hash' in e for e in errors)


def test_battery_with_altered_hash_is_rejected():
    battery = copy.deepcopy(load_battery())
    entry = battery['instances'][0]
    original = entry['content_hash']
    entry['content_hash'] = ('0' if original[0] != '0' else '1') + original[1:]
    assert battery_errors(battery) == [f'{entry["path"]}: content_hash mismatch']
