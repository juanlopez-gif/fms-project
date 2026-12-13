"""P13-T03b: the decision layer handles nominal durations; the world step realizes them."""
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.simulation.controller import Controller, run
from fms.validation.perturbations import verify_execution

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances/perturbations/portable_cell_d05.json'
CONFIG = {'seed': 3,
          'process': {'distribution': 'constant', 'minimum': 3, 'maximum': 3},
          'handling': {'distribution': 'constant', 'minimum': 1, 'maximum': 1}}


@pytest.fixture(scope='module')
def observed():
    instance = load_instance(INSTANCE)
    delivered, returned = [], []
    original = Controller.execute

    def spy(self, a, movement=None):
        delivered.append((a['id'], a['type'], a['start'], a['end']))
        realized = original(self, a, movement)
        returned.append(realized)
        return realized

    Controller.execute = spy
    try:
        result = run(instance, CONFIG, max_seconds=10, code_snapshot='0' * 64)
    finally:
        Controller.execute = original
    return instance, result, delivered, returned


def test_bundle_is_feasible_and_executable(observed):
    instance, result, _, _ = observed
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert result['executable'] is True
    assert verify_execution(instance, result['bundle'])['executable']


def test_execute_receives_nominal_and_physics_is_realized(observed):
    _, result, delivered, returned = observed
    starts = {e['action']['id']: e['action'] for e in result['actual_trace']['events'] if e['type'] == 'START'}
    assert delivered and len(delivered) == len(returned)
    delayed = 0
    for (aid, kind, start, end), realized in zip(delivered, returned):
        assert realized['id'] == aid
        assert realized['start'] == start
        assert realized['end'] >= end
        assert starts[aid]['end'] == realized['end']
        delayed += realized['end'] > end
    assert delayed > 0


def test_zero_duration_action_returns_the_realized_action():
    instance = load_instance(INSTANCE)
    controller = Controller(instance, {'seed': 1, 'handling': CONFIG['handling']}, code_snapshot='0' * 64)
    vid = instance.vehicles[0].id
    here = controller.engine.state.vehicles[vid]['location']
    nominal = dict(id='policy/1', type='EMPTY_MOVE', job_id=None, origin=here, destination=here,
                   resources=[dict(kind='vehicle', id=vid)], start=0, end=0, operation_id=None,
                   machine_id=None, mission_id=None, vehicle_id=vid, origin_dock_id=None,
                   destination_dock_id=None)
    realized = controller.execute(dict(nominal), [])
    assert realized == nominal and realized['start'] == realized['end']


def test_prepare_is_not_called_by_the_decision_layer(monkeypatch):
    instance = load_instance(INSTANCE)
    callers = []
    original = Controller.prepare

    def spy(self, a):
        import inspect
        callers.append(inspect.stack()[1].function)
        return original(self, a)

    monkeypatch.setattr(Controller, 'prepare', spy)
    run(instance, CONFIG, max_seconds=10, code_snapshot='0' * 64)
    assert callers and set(callers) == {'execute'}
