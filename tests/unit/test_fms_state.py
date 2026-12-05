"""P13-T01: FMSState built from real engine snapshots, canonical JSON and validation."""
import copy
import json
from pathlib import Path

import pytest

from fms.domain.schemas import Calendar, load_instance
from fms.simulation.fms_state import FMSState
from fms.simulation.replay import replay

ROOT = Path(__file__).resolve().parents[2]
PROCESS = 'action:["j1","o1","PROCESS"]'


def _replay(inst_rel, plan_rel):
    inst = load_instance(ROOT / inst_rel)
    trace = replay(inst, json.loads((ROOT / plan_rel).read_text()))
    assert trace.status == 'COMPLETED'
    return inst, trace.snapshots


@pytest.fixture(scope='module')
def p4():
    return _replay('instances/tiny/p3_single.yaml', 'instances/regression/p4_fleet_plan.json')


@pytest.fixture(scope='module')
def p5():
    return _replay('instances/tiny/p5_spatial.yaml', 'instances/regression/p5_spatial_plan.json')


def _at(snaps, t):
    return next(s for s in snaps if s['timestamp'] == t)


@pytest.mark.parametrize('case', ['p4', 'p5'])
def test_every_snapshot_round_trips_and_matches_engine(case, request):
    inst, snaps = request.getfixturevalue(case)
    for snap in snaps:
        before = copy.deepcopy(snap)
        state = FMSState.from_engine_snapshot(inst, snap)
        assert snap == before
        js = state.to_json()
        assert js == state.to_json() == FMSState.from_engine_snapshot(inst, snap).to_json()
        assert js == json.dumps(json.loads(js), sort_keys=True, separators=(',', ':'))
        back = FMSState.from_json(js)
        assert back == state and back.to_json() == js
        assert state.time == snap['timestamp'] and state.instance_hash == inst.content_hash()
        assert set(state.running) == set(snap['active'])
        assert state.completed_actions == snap['completed']
        for vid, v in snap['vehicles'].items():
            a = state.amrs[vid]
            assert (a.cargo, a.mission_id, a.active_action, a.available_from) == (v['cargo'], v['mission'], v['active'], v['ready'])
            assert a.location.model_dump() == v['location']
        for mid, owner in snap['machines'].items():
            assert state.machines[mid].job_id == owner
            assert (state.machines[mid].status == 'BUSY') == (owner is not None)


def test_initial_and_final_states(p4):
    inst, snaps = p4
    first = FMSState.from_engine_snapshot(inst, snaps[0])
    assert all(o.status == 'PENDING' for o in first.operations.values())
    last = FMSState.from_engine_snapshot(inst, snaps[-1])
    assert all(j.status == 'COMPLETED' for j in last.jobs.values())
    assert all(o.status == 'COMPLETED' for o in last.operations.values())
    assert last.running == {} and last.transports == {}


def test_running_operation(p4):
    inst, snaps = p4
    s = FMSState.from_engine_snapshot(inst, _at(snaps, 10))
    assert s.operations['j1/o1'].status == 'RUNNING' and s.operations['j1/o1'].machine_id == 'm1'
    assert s.jobs['j1'].status == 'IN_PROGRESS'
    r = s.running[PROCESS]
    assert (r.type, r.start, r.planned_end, r.machine_id, r.job_id) == ('PROCESS', 10, 13, 'm1', 'j1')
    assert s.machines['m1'].status == 'BUSY' and s.machines['m1'].job_id == 'j1'


def test_piece_on_board(p4):
    inst, snaps = p4
    snap = next(x for x in snaps if x['vehicles']['v1']['cargo'] == 'j1')
    s = FMSState.from_engine_snapshot(inst, snap)
    assert s.amrs['v1'].cargo == 'j1' and s.jobs['j1'].location.model_dump() == {'kind': 'vehicle', 'id': 'v1'}
    mission = snap['vehicles']['v1']['mission']
    assert s.transports[mission].vehicle_id == 'v1' and s.transports[mission].job_id == 'j1'


def test_machine_unavailable_in_calendar_window(p4):
    inst, snaps = p4
    inst = inst.model_copy(deep=True)
    inst.machines[0].calendar = [Calendar(start=0, end=2)]
    s = FMSState.from_engine_snapshot(inst, snaps[0])
    assert s.machines['m1'].status == 'UNAVAILABLE' and s.machines['m1'].job_id is None


def _snap_reject(inst, snap, mutate):
    m = copy.deepcopy(snap)
    mutate(m)
    with pytest.raises(ValueError):
        FMSState.from_engine_snapshot(inst, m)


def test_incoherent_snapshots_rejected(p4):
    inst, snaps = p4
    onboard = next(x for x in snaps if x['vehicles']['v1']['cargo'] == 'j1')
    _snap_reject(inst, onboard, lambda m: m['vehicles']['v1'].update(cargo=None, mission=None))
    _snap_reject(inst, onboard, lambda m: m['buffers']['in1'].update(pieces=['j1', 'j1']))
    _snap_reject(inst, onboard, lambda m: m['machines'].__setitem__('zz', None))
    _snap_reject(inst, onboard, lambda m: m.__setitem__('timestamp', -1))
    _snap_reject(inst, onboard, lambda m: m.pop('active'))
    _snap_reject(inst, onboard, lambda m: m['pieces'].pop('j1'))


def _first_dock(x):
    return next(iter(x['docks']))


MUTATIONS = {
    'unknown field': lambda x: x.__setitem__('extra_field', 1),
    'schema_version 2': lambda x: x.__setitem__('schema_version', '2'),
    'negative time': lambda x: x.__setitem__('time', -1),
    'piece on vehicle without cargo': lambda x: x['jobs']['j1'].__setitem__('location', {'kind': 'vehicle', 'id': 'v1'}),
    'cargo of piece elsewhere': lambda x: x['amrs']['v1'].__setitem__('cargo', 'j1'),
    'buffer lists piece elsewhere': lambda x: x['buffers']['in1'].__setitem__('pieces', ['j1']),
    'piece in buffer not listed': lambda x: x['jobs']['j1'].__setitem__('location', {'kind': 'buffer', 'id': 'in1'}),
    'pieces over capacity': lambda x: x['buffers']['in1'].__setitem__('capacity', 1) or x['buffers']['in1'].__setitem__('pieces', ['a', 'b']),
    'reservations over capacity': lambda x: x['buffers']['in1'].__setitem__('reservations', ['j1'] * (x['buffers']['in1']['capacity'] + 1)),
    'unknown reserved job': lambda x: x['buffers']['in1'].__setitem__('reservations', ['jX']),
    'machine idle with PROCESS running': lambda x: x['machines']['m1'].update(status='IDLE', job_id=None),
    'machine busy without job': lambda x: x['machines']['m1'].update(job_id=None),
    'machine unavailable with job': lambda x: x['machines']['m1'].update(status='UNAVAILABLE'),
    'operation pending while PROCESS runs': lambda x: x['operations']['j1/o1'].__setitem__('status', 'PENDING'),
    'running operation of pending job': lambda x: x['jobs']['j1'].__setitem__('status', 'PENDING'),
    'completed job with open operation': lambda x: x['jobs']['j1'].__setitem__('status', 'COMPLETED'),
    'time after planned_end': lambda x: x.__setitem__('time', 14),
    'time before start': lambda x: x.__setitem__('time', 9),
    'running and completed': lambda x: x['completed_actions'].append(PROCESS),
    'duplicated completed action': lambda x: x['completed_actions'].append(x['completed_actions'][0]),
    'active action not running': lambda x: x['amrs']['v1'].__setitem__('active_action', 'no-such-action'),
    'unknown machine in running': lambda x: x['running'][PROCESS].__setitem__('machine_id', 'zz'),
    'unknown resource in running': lambda x: x['running'][PROCESS]['resources'].append({'kind': 'arm', 'id': 'zz'}),
    'unknown job in running': lambda x: x['running'][PROCESS].__setitem__('job_id', 'jX'),
    'running key mismatch': lambda x: x['running'][PROCESS].__setitem__('action_id', 'other'),
    'dock with absent vehicle': lambda x: x['docks'][_first_dock(x)].__setitem__('vehicles', ['v1', 'v1']),
    'dock over capacity': lambda x: x['docks'][_first_dock(x)].update(capacity=0),
    'operation of unknown job': lambda x: x['operations'].__setitem__('jX/o1', dict(x['operations']['j1/o1'], job_id='jX')),
    'operation key mismatch': lambda x: x['operations']['j1/o1'].__setitem__('operation_id', 'o9'),
    'arm busy without action': lambda x: x['arms'][next(iter(x['arms']))].update(status='BUSY', action_id=None),
    'arm action not running': lambda x: x['arms'][next(iter(x['arms']))].update(status='BUSY', action_id='zz'),
    'transport of unknown vehicle': lambda x: x['transports'].__setitem__('m', {'mission_id': 'm', 'job_id': 'j1', 'vehicle_id': 'zz'}),
    'mission without transport': lambda x: x['amrs']['v1'].__setitem__('mission_id', 'ghost'),
}


@pytest.mark.parametrize('name', sorted(MUTATIONS))
def test_incoherent_json_rejected(p4, name):
    inst, snaps = p4
    good = json.loads(FMSState.from_engine_snapshot(inst, _at(snaps, 10)).to_json())
    FMSState.from_json(json.dumps(good))
    bad = copy.deepcopy(good)
    MUTATIONS[name](bad)
    with pytest.raises(ValueError):
        FMSState.from_json(json.dumps(bad))


def test_completed_job_with_pending_operation_and_absent_dock_vehicle_rejected(p4):
    inst, snaps = p4
    good = json.loads(FMSState.from_engine_snapshot(inst, snaps[0]).to_json())
    bad = copy.deepcopy(good)
    bad['jobs']['j1']['status'] = 'COMPLETED'
    with pytest.raises(ValueError, match='COMPLETED with operation'):
        FMSState.from_json(json.dumps(bad))
    bad = copy.deepcopy(good)
    dock = next(d for d in bad['docks'] if bad['amrs']['v1']['location'] != {'kind': 'dock', 'id': d})
    bad['docks'][dock]['vehicles'] = ['v1']
    with pytest.raises(ValueError, match='differ from AMR locations'):
        FMSState.from_json(json.dumps(bad))
