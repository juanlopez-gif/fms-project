"""P17-T01b: single policy interface (ADR D-10) and the current policies behind it."""
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from fms.domain.schemas import load_instance
from fms.experiments import local
from fms.simulation import policy_interface as pi
from fms.simulation.controller import Controller, run
from fms.simulation.strategies import S1_WORK_BUDGET

EXPECTED = {'pick': {'name': 'oldest_request', 'version': 1},
            'vehicle': {'name': 'nearest_free', 'version': 1}}
CELL = 'instances/perturbations/portable_cell_d05.json'


def latency(ticks):
    return {'seed': 1, 'observation': {'distribution': 'constant', 'minimum': ticks, 'maximum': ticks}}


def test_get_policy_returns_named_versioned_policies():
    p = pi.get_policy('pick', 'oldest_request')
    v = pi.get_policy('vehicle', 'nearest_free')
    assert (p.kind, p.name, p.version) == ('pick', 'oldest_request', 1)
    assert (v.kind, v.name, v.version) == ('vehicle', 'nearest_free', 1)
    assert pi.record(p, v) == EXPECTED
    with pytest.raises(FrozenInstanceError):
        p.version = 2


@pytest.mark.parametrize('kind,name', [('pick', 'no_such_policy'), ('vehicle', 'oldest_request'),
                                       ('nope', 'nearest_free'), (None, None)])
def test_get_policy_rejects_unknown_pair(kind, name):
    with pytest.raises(ValueError):
        pi.get_policy(kind, name)


def test_register_rejects_unknown_kind_and_duplicates():
    with pytest.raises(ValueError):
        pi.register(pi.Policy('dispatch', 'x', 1, lambda view, c: list(c)))
    with pytest.raises(ValueError):
        pi.register(pi.Policy('pick', 'oldest_request', 1, lambda view, c: list(c)))
    with pytest.raises(ValueError):
        pi.register(pi.Policy('replan', 'x', 0, lambda view, c: list(c)))


def test_oldest_request_breaks_ready_ties_by_job_id():
    pieces = {'J3': {'ready': 5}, 'J2': {'ready': 0}, 'J1': {'ready': 5}, 'J0': {'ready': 9}}
    view = SimpleNamespace(pieces=pieces)
    order = pi.get_policy('pick', 'oldest_request')(view, pieces.items())
    assert [jid for jid, _ in order] == ['J2', 'J1', 'J3', 'J0']


def test_nearest_free_breaks_duration_ties_by_vehicle_id():
    options = [(4, 'V2'), (1, 'V9'), (4, 'V1'), (7, 'V0')]
    order = pi.get_policy('vehicle', 'nearest_free')(None, options)
    assert order == [(1, 'V9'), (4, 'V1'), (4, 'V2'), (7, 'V0')]


def test_policies_are_deterministic():
    pieces = {f'J{i}': {'ready': i % 3} for i in range(10)}
    options = [(i % 4, f'V{9 - i}') for i in range(10)]
    pick = pi.get_policy('pick', 'oldest_request')
    vehicle = pi.get_policy('vehicle', 'nearest_free')
    view = SimpleNamespace(pieces=pieces)
    assert pick(view, pieces.items()) == pick(view, list(reversed(list(pieces.items()))))
    assert vehicle(view, options) == vehicle(view, list(reversed(options)))


@pytest.mark.parametrize('ticks', [0, 8])
def test_s1_receipt_records_policies(ticks):
    r = run(load_instance(CELL), latency(ticks), code_snapshot='0' * 64, work_budget=S1_WORK_BUDGET)
    assert r['policies'] == EXPECTED


def test_s1_pick_policy_receives_observed_view_not_engine(monkeypatch):
    instance = load_instance(CELL)
    c = Controller(instance, latency(8), code_snapshot='0' * 64)
    seen = []

    def spy(view, candidates):
        seen.append(view)
        return pi.OLDEST_REQUEST(view, candidates)

    monkeypatch.setattr(local, 'PICK', pi.Policy('pick', 'oldest_request', 1, spy))
    receipt = local.dispatch(instance, controller=c, code_snapshot='0' * 64, work_budget=S1_WORK_BUDGET)
    assert seen and receipt['policies'] == EXPECTED
    assert all(view is not c.engine.state and view is not c.engine for view in seen)
