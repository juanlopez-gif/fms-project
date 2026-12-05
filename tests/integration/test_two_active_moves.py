"""Regresión P13-T04v: check_prefix_geometry con dos movimientos activos (hallazgo P13-T04b-NF1).

Cada movimiento activo recibe solo los pending_segments de su vehículo; un segmento pendiente sin
movimiento activo de su vehículo rechaza el checkpoint.
"""
import ast
import copy
import json
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.validation.perturbations import check_prefix_geometry

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / 'tests/fixtures/checkpoint_two_active_moves.json'
HEAD = 'unsafe checkpoint trajectory: '


@pytest.fixture(scope='module')
def instance():
    return load_instance(ROOT / 'instances/demo/cell.yaml')


def _cp():
    return json.loads(FIXTURE.read_text())


def _codes(text):
    return {d['code'] for d in ast.literal_eval(text[len(HEAD):])} if text.startswith(HEAD) else set()


def _safe(instance):
    cp = _cp()
    dock = next(d for d in instance.docks if d.id == 'dock_M1')
    dest = {'id': 'dock_M1', 'kind': 'dock'}
    cp['state']['active']['timeline:18']['destination'] = dest
    for e in cp['trace']['events']:
        if e['type'] == 'START' and e['action']['id'] == 'timeline:18':
            e['action']['destination'] = copy.deepcopy(dest)
    for s in cp['pending_segments']:
        if s['vehicle_id'] == 'AMR1':
            s['end_position'] = list(dock.position)
    return cp


def test_fixture_has_two_active_moves():
    moves = [a for a in _cp()['state']['active'].values() if a['type'] in ('MOVE', 'EMPTY_MOVE')]
    assert sorted(a['vehicle_id'] for a in moves) == ['AMR0', 'AMR1']


def test_unsafe_two_moves_rejected_only_by_physical_cause(instance):
    with pytest.raises(ValueError) as exc:
        check_prefix_geometry(instance, _cp())
    codes = _codes(str(exc.value))
    assert 'VEHICLE_COLLISION' in codes
    assert not codes & {'ACTION_LINK', 'ACTION_COVERAGE', 'CONTINUITY'}


def _assert_attributed(segments):
    by = {}
    for s in segments:
        if s.get('action_id') in ('timeline/timeline:0', 'timeline/timeline:18'):
            by.setdefault(s['action_id'], []).append(s)
    assert by['timeline/timeline:0'] and {s['vehicle_id'] for s in by['timeline/timeline:0']} == {'AMR0'}
    assert by['timeline/timeline:18'] and {s['vehicle_id'] for s in by['timeline/timeline:18']} == {'AMR1'}
    assert len(by['timeline/timeline:0']) == 2 and len(by['timeline/timeline:18']) == 1
    assert all(s['job_id'] is None for v in by.values() for s in v)


def test_safe_two_moves_accepted_and_attributed(instance):
    _assert_attributed(check_prefix_geometry(instance, _safe(instance)))


def test_safe_two_moves_independent_of_order(instance):
    cp = _safe(instance)
    cp['pending_segments'].reverse()
    cp['state']['active'] = dict(reversed(list(cp['state']['active'].items())))
    _assert_attributed(check_prefix_geometry(instance, cp))


def test_missing_trajectory_of_one_active_move_is_action_coverage(instance):
    cp = _safe(instance)
    cp['pending_segments'] = [s for s in cp['pending_segments'] if s['vehicle_id'] != 'AMR1']
    with pytest.raises(ValueError) as exc:
        check_prefix_geometry(instance, cp)
    assert 'ACTION_COVERAGE' in _codes(str(exc.value))


def test_pending_segment_of_vehicle_without_active_move_rejected(instance):
    cp = _safe(instance)
    other = next(v for v in instance.vehicles if v.id == 'AMR2')
    p = list(other.initial_position)
    cp['pending_segments'].append(dict(copy.deepcopy(cp['pending_segments'][0]), vehicle_id='AMR2',
                                       start=0, end=1, start_position=p, end_position=p,
                                       start_yaw=other.initial_yaw, end_yaw=other.initial_yaw))
    with pytest.raises(ValueError, match='pending segment without an active movement'):
        check_prefix_geometry(instance, cp)


def test_pending_segment_relabelled_to_other_vehicle_rejected(instance):
    cp = _safe(instance)
    for s in cp['pending_segments']:
        if s['vehicle_id'] == 'AMR1':
            s['vehicle_id'] = 'AMR0'
    with pytest.raises(ValueError):
        check_prefix_geometry(instance, cp)


def _no_active():
    cp = _cp()
    ids = set(cp['state']['active'])
    cp['trace']['events'] = [e for e in cp['trace']['events'] if e['action'].get('id') not in ids]
    cp['state']['active'] = {}
    cp['pending_segments'] = []
    return cp


def test_no_active_move_without_pending_accepted(instance):
    check_prefix_geometry(instance, _no_active())


def test_pending_segment_without_any_active_move_rejected(instance):
    cp = _no_active()
    cp['pending_segments'] = [s for s in _cp()['pending_segments'] if s['vehicle_id'] == 'AMR1']
    with pytest.raises(ValueError, match='pending segment without an active movement'):
        check_prefix_geometry(instance, cp)
