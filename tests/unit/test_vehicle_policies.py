"""P17-T03: vehicle policy earliest_completion v1 next to nearest_free v1 (ADR D-10)."""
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

NEAR = pi.get_policy('vehicle', 'nearest_free')
EC = pi.get_policy('vehicle', 'earliest_completion')
VIEW = State(timestamp=3)


def latency(ticks):
    return {'seed': 1, 'observation': {'distribution': 'constant', 'minimum': ticks, 'maximum': ticks}}


def vids(order):
    return [vid for _, vid in order]


def request(speed, unit=1.0, deliveries=((12.0, 0.0),), pickup=(0.0, 0.0)):
    return SimpleNamespace(pickup=pickup, deliveries=list(deliveries), speed=dict(speed), unit=unit)


def test_identity_and_record():
    assert (EC.kind, EC.name, EC.version, EC.uses_instance) == ('vehicle', 'earliest_completion', 1, True)
    assert (NEAR.kind, NEAR.name, NEAR.version) == ('vehicle', 'nearest_free', 1)
    assert pi.record(pi.OLDEST_REQUEST, EC)['vehicle'] == {'name': 'earliest_completion', 'version': 1}


def test_nearest_is_slow_and_not_first():
    # V1 is 2 ticks away but slow (12 m at 0.5 m/s -> 24 ticks); V2 is 6 ticks away at 2 m/s (6 ticks).
    options = [(2, 'V1'), (6, 'V2')]
    req = request({'V1': 0.5, 'V2': 2.0})
    before = deepcopy((options, req.__dict__))
    assert vids(NEAR(VIEW, options)) == ['V1', 'V2']
    got = EC(VIEW, options, instance=req)
    assert vids(got) == ['V2', 'V1']
    assert sorted(got) == sorted(options) and got is not options
    assert deepcopy((options, req.__dict__)) == before


def test_nearest_delivery_dock_and_time_unit():
    # Nearest delivery dock is 12 m away; at 0.5 s/tick V0 (1 m/s) needs 24 ticks, V1 (3 m/s) 8.
    req = request({'V0': 1.0, 'V1': 3.0}, unit=0.5, deliveries=[(40.0, 0.0), (12.0, 0.0)])
    assert vids(EC(VIEW, [(10, 'V0'), (25, 'V1')], instance=req)) == ['V1', 'V0']
    # With 1 s/tick: V0 10+12=22, V1 25+4=29.
    req.unit = 1.0
    assert vids(EC(VIEW, [(10, 'V0'), (25, 'V1')], instance=req)) == ['V0', 'V1']


def test_ties_by_empty_trip_then_vehicle_id():
    # Estimates all 12: Va 0+12, Vb 6+6, Vc 6+6, Vd 0+12.
    req = request({'Va': 1.0, 'Vb': 2.0, 'Vc': 2.0, 'Vd': 1.0})
    options = [(6, 'Vc'), (0, 'Vd'), (6, 'Vb'), (0, 'Va')]
    assert vids(EC(VIEW, options, instance=req)) == ['Va', 'Vd', 'Vb', 'Vc']
    assert vids(EC(VIEW, list(reversed(options)), instance=req)) == ['Va', 'Vd', 'Vb', 'Vc']


def test_equal_speeds_equal_nearest_free():
    options = [(9, 'V2'), (4, 'V3'), (4, 'V1'), (0, 'V0'), (13, 'V4')]
    req = request({v: 1.5 for _, v in options}, unit=0.25, deliveries=[(3.0, 4.0), (7.0, 1.0)])
    assert vids(EC(VIEW, options, instance=req)) == vids(NEAR(VIEW, options)) == ['V0', 'V1', 'V3', 'V2', 'V4']


def test_delivery_request_uses_static_destinations():
    instance = load_instance(CELL)
    job = instance.jobs[0]
    docks = {d.id: tuple(d.position) for d in instance.docks}
    first = pi.delivery_request(instance, instance.layout.source_dock_id, job, 0, 0.5)
    assert first.pickup == docks[instance.layout.source_dock_id] and first.unit == 0.5
    machines = {m.id: m.dock for m in instance.machines}
    assert first.deliveries == [docks[machines[a.machine_id]] for a in job.operations[0].alternatives]
    assert first.speed == {v.id: v.profile.speed for v in instance.vehicles}
    last = pi.delivery_request(instance, instance.layout.source_dock_id, job, len(job.operations), 1.0)
    assert last.deliveries == [docks[instance.layout.sink_dock_id]]


@pytest.mark.parametrize('ticks', [0, 8])
def test_vehicle_policy_uses_observation(ticks, monkeypatch):
    instance = load_instance(CELL)
    c = Controller(instance, latency(ticks), code_snapshot=SNAP)
    seen = []
    real = pi.get_policy('vehicle', 'earliest_completion')

    def spy(view, options, req):
        seen.append(view)
        return real.decide(view, options, req)

    spied = pi.Policy('vehicle', 'earliest_completion', 1, spy, uses_instance=True)
    monkeypatch.setitem(pi._REGISTRY, ('vehicle', 'earliest_completion'), spied)
    receipt = local.dispatch(instance, controller=c, code_snapshot=SNAP, work_budget=S1_WORK_BUDGET,
                             vehicle_policy='earliest_completion')
    assert seen
    assert all(view is not c.engine.state and view is not c.engine for view in seen)
    assert receipt['status'] == 'FEASIBLE'
    assert receipt['policies']['vehicle'] == {'name': 'earliest_completion', 'version': 1}


@pytest.mark.parametrize('bad', ['no_such_policy', 'oldest_request', None, ['nearest_free']])
def test_unknown_vehicle_policy_raises(bad):
    instance = load_instance(CELL)
    with pytest.raises(ValueError):
        local.dispatch(instance, code_snapshot=SNAP, work_budget=S1_WORK_BUDGET, vehicle_policy=bad)
    with pytest.raises(ValueError):
        policies.dispatch(instance, code_snapshot=SNAP, vehicle_policy=bad)
