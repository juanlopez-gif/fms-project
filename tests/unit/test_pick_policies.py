"""P17-T02: pick policy blocking_buffer_first v1 next to oldest_request v1 (ADR D-10)."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from fms.domain.schemas import load_instance
from fms.experiments import local
from fms.simulation import policies
from fms.simulation import policy_interface as pi
from fms.simulation.controller import Controller
from fms.simulation.state import State
from fms.simulation.strategies import S1_WORK_BUDGET

CELL = 'instances/perturbations/portable_cell_d05.json'
SNAP = '0' * 64


def latency(ticks):
    return {'seed': 1, 'observation': {'distribution': 'constant', 'minimum': ticks, 'maximum': ticks}}


def piece(stage, kind, ident, ready):
    return dict(location=dict(kind=kind, id=ident), stage=stage, index=1, machine=None, ready=ready)


def scenario():
    """OUT_A (capacity 1) saturated by J2; OUT_B (capacity 2) holds J3 with one free slot."""
    pieces = {'J1': piece('C_source', 'source', 'source', 0),
              'J2': piece('C', 'buffer', 'OUT_A', 5),
              'J3': piece('C', 'buffer', 'OUT_B', 3),
              'J4': piece('MOVE', 'vehicle', 'V1', 1)}
    buffers = {'IN_A': dict(pieces=[], reservations=[]), 'OUT_A': dict(pieces=['J2'], reservations=['J2']),
               'IN_B': dict(pieces=[], reservations=[]), 'OUT_B': dict(pieces=['J3'], reservations=['J3'])}
    view = State(timestamp=7, pieces=pieces, buffers=buffers)
    static = SimpleNamespace(
        buffers=[SimpleNamespace(id='IN_A', capacity=1), SimpleNamespace(id='OUT_A', capacity=1),
                 SimpleNamespace(id='IN_B', capacity=2), SimpleNamespace(id='OUT_B', capacity=2)],
        machines=[SimpleNamespace(id='MA', in_buffer='IN_A', out_buffer='OUT_A'),
                  SimpleNamespace(id='MB', in_buffer='IN_B', out_buffer='OUT_B')])
    return view, static


def ids(order):
    return [jid for jid, _ in order]


OLD = pi.get_policy('pick', 'oldest_request')
BBF = pi.get_policy('pick', 'blocking_buffer_first')


def test_identity_and_record():
    assert (BBF.kind, BBF.name, BBF.version) == ('pick', 'blocking_buffer_first', 1)
    assert pi.record(BBF, pi.NEAREST_FREE)['pick'] == {'name': 'blocking_buffer_first', 'version': 1}


def test_policies_differ_on_saturated_output_buffer():
    view, static = scenario()
    before = deepcopy((view.pieces, view.buffers))
    assert ids(OLD(view, view.pieces.items(), instance=static)) == ['J1', 'J4', 'J3', 'J2']
    assert ids(OLD(view, view.pieces.items())) == ['J1', 'J4', 'J3', 'J2']
    assert ids(BBF(view, list(view.pieces.items()), instance=static)) == ['J2', 'J1', 'J4', 'J3']
    assert deepcopy((view.pieces, view.buffers)) == before


def test_blocking_ties_broken_by_job_id():
    view, static = scenario()
    view.buffers['OUT_B'] = dict(pieces=['J3', 'J9'], reservations=['J3', 'J9'])
    cands = deepcopy(dict(view.pieces))
    cands['J3']['ready'] = 5
    assert ids(BBF(view, list(cands.items()), instance=static)) == ['J2', 'J3', 'J1', 'J4']
    assert ids(BBF(view, list(reversed(list(cands.items()))), instance=static)) == ['J2', 'J3', 'J1', 'J4']


def test_order_depends_on_observed_view():
    view, static = scenario()
    cands = list(view.pieces.items())
    observed = deepcopy(view)
    observed.buffers['OUT_B'] = dict(pieces=['J3', 'J9'], reservations=['J3', 'J9'])
    assert ids(BBF(view, cands, instance=static)) == ['J2', 'J1', 'J4', 'J3']
    assert ids(BBF(observed, cands, instance=static)) == ['J3', 'J2', 'J1', 'J4']
    free = deepcopy(view)
    free.buffers['OUT_A'] = dict(pieces=[], reservations=[])
    assert ids(BBF(free, cands, instance=static)) == ids(OLD(free, cands))


@pytest.mark.parametrize('ticks', [0, 8])
def test_pick_policy_uses_observation(ticks, monkeypatch):
    instance = load_instance(CELL)
    c = Controller(instance, latency(ticks), code_snapshot=SNAP)
    seen = []
    real = pi.get_policy('pick', 'blocking_buffer_first')

    def spy(view, candidates, inst):
        seen.append(view)
        return real.decide(view, candidates, inst)

    spied = pi.Policy('pick', 'blocking_buffer_first', 1, spy, uses_instance=True)
    monkeypatch.setitem(pi._REGISTRY, ('pick', 'blocking_buffer_first'), spied)
    receipt = local.dispatch(instance, controller=c, code_snapshot=SNAP, work_budget=S1_WORK_BUDGET,
                             pick_policy='blocking_buffer_first')
    assert seen
    assert all(view is not c.engine.state and view is not c.engine for view in seen)
    assert receipt['status'] == 'FEASIBLE'
    assert receipt['policies']['pick'] == {'name': 'blocking_buffer_first', 'version': 1}


@pytest.mark.parametrize('bad', ['no_such_policy', 'nearest_free', None, ['oldest_request']])
def test_unknown_pick_policy_raises(bad):
    instance = load_instance(CELL)
    with pytest.raises(ValueError):
        local.dispatch(instance, code_snapshot=SNAP, work_budget=S1_WORK_BUDGET, pick_policy=bad)
    with pytest.raises(ValueError):
        policies.dispatch(instance, code_snapshot=SNAP, pick_policy=bad)
