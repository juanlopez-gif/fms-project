"""P13-T05 (audit P-18): the validation layer replays executions without the producing Engine.

* the validation package neither imports nor names the engine or the producers;
* real perturbed executions replay identically with the engine modules blocked;
* an Engine with an injected fault produces a coherent trace that the real Engine
  rejects for the same actions and that the independent history also rejects.
"""
import ast
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.simulation.controller import run
from fms.simulation.engine import Engine
from fms.simulation.perturbations import extended_instance
from fms.validation.history import History, HistoryViolation, extend
from fms.validation.perturbations import verify_checkpoint, verify_execution

ROOT = Path(__file__).resolve().parents[2]
SNAP = '0' * 64
BLOCKED = ['fms.simulation.engine', 'fms.simulation.state', 'fms.simulation.controller',
           'fms.simulation.policies', 'fms.simulation.plan_execution', 'fms.simulation.replay',
           'fms.simulation.spatial_replay', 'fms.simulation.spacetime_replay',
           'fms.scheduling', 'fms.experiments', 'fms.cli']


def const(v):
    return {'distribution': 'constant', 'minimum': v, 'maximum': v}


def uniform(a, b):
    return {'distribution': 'uniform', 'minimum': a, 'maximum': b}


def instance(**changes):
    base = load_instance(ROOT / 'instances/tiny/mission_interleaving_d05.json')
    data = dict(base.model_dump(mode='json'), horizon=300)
    for key, value in changes.items():
        data[key] = value(data[key]) if callable(value) else value
    return type(base).model_validate(data)


def block_engine(monkeypatch):
    for name in list(sys.modules):
        if any(name == b or name.startswith(b + '.') for b in BLOCKED):
            monkeypatch.setitem(sys.modules, name, None)
    for name in BLOCKED:
        monkeypatch.setitem(sys.modules, name, None)


def bad(name):
    return name == 'fms.simulation' or any(name == b or name.startswith(b + '.') for b in BLOCKED)


# ------------------------------------------------------------------- (a) static
def test_validation_does_not_import_engine():
    subs = {b.rsplit('.', 1)[1] for b in BLOCKED if b.startswith('fms.simulation.')}
    found = []
    for path in sorted((ROOT / 'src/fms/validation').rglob('*.py')):
        for node in ast.walk(ast.parse(path.read_text(), str(path))):
            if isinstance(node, ast.Import):
                found += [(path.name, a.name) for a in node.names if bad(a.name)]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    parts = ['fms', 'validation'][:3 - node.level]
                    mod = '.'.join(parts + ([node.module] if node.module else []))
                else:
                    mod = node.module or ''
                if mod != 'fms.simulation' and bad(mod):
                    found.append((path.name, mod))
                if mod == 'fms.simulation':
                    found += [(path.name, a.name) for a in node.names if a.name in subs | {'Engine', 'replay', 'dispatch', '*'}]
                if mod == 'fms':
                    found += [(path.name, a.name) for a in node.names if a.name in {'simulation', 'scheduling', 'experiments', 'cli'}]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if 'simulation.engine' in node.value or any(b in node.value for b in BLOCKED if '.' in b[4:]):
                    found.append((path.name, node.value[:60]))
    assert found == []
    assert (ROOT / 'src/fms/validation/history.py').exists()


# ----------------------------------------------------------- (b) real traces
@pytest.fixture(scope='module')
def executions():
    cases = {
        'delays': (instance(), {'seed': 5, 'process': uniform(0, 3), 'handling': uniform(0, 2)}),
        'unavailable': (instance(), {'seed': 3, 'process': const(1),
                                     'machine_unavailable': [{'resource_id': 'M0', 'start': const(12), 'duration': const(6)}],
                                     'amr_unavailable': [{'resource_id': 'AMR0', 'start': const(40), 'duration': const(3)}]}),
        'new_job': (instance(), {'seed': 3, 'process': const(1),
                                 'new_job': [{'job_id': 'N0', 'template_job_id': 'J1', 'at': const(5)}]}),
    }
    out = {}
    for name, (inst, cfg) in cases.items():
        result = run(inst, cfg, max_seconds=10, code_snapshot=SNAP)
        assert result['executable'], (name, result.get('diagnostics'))
        out[name] = (inst, cfg, result['bundle'])
    return out


def test_valid_traces_match_snapshots_with_engine_blocked(executions, monkeypatch):
    block_engine(monkeypatch)
    for name, (inst, cfg, bundle) in executions.items():
        trace = bundle['trace']
        world = extended_instance(inst, cfg)
        h = History(world, config=cfg, mode=trace['mode'], code_snapshot=trace['code_snapshot'])
        assert h.state.export() == trace['initial_state'], name
        extend(h, trace)
        assert h.trace.snapshots == trace['snapshots'], name
        assert h.trace.events == trace['events'], name
        assert h.intervals == bundle['physical_actions'], name
        assert verify_execution(inst, bundle)['executable'], name
        assert bundle['checkpoints'] and all(verify_checkpoint(inst, cp)['valid'] for cp in bundle['checkpoints']), name


# --------------------------------------------------------- (c) injected faults
@pytest.fixture(scope='module')
def nominal():
    """Physical actions of a real unperturbed execution (two jobs, one AMR, M0 and M1)."""
    inst = instance()
    result = run(inst, {}, max_seconds=10, code_snapshot=SNAP)
    assert result['executable']
    return result['bundle']['physical_actions']


def find(actions, kind, job):
    return next(a for a in actions if a['type'] == kind and a.get('job_id') == job)


def check_fault(monkeypatch, inst, cfg, actions, faulty, engine_code, history_code, action_id=None):
    real = Engine(inst, spatial=True, code_snapshot=SNAP, perturbations=cfg).run(actions)
    assert real.status == 'INVALID_PLAN' and real.diagnostics[0]['code'] == engine_code   # (i) the fault is real
    if action_id is not None:
        assert real.diagnostics[0]['action_id'] == action_id
    broken = faulty(inst, spatial=True, code_snapshot=SNAP, perturbations=cfg).run(actions)
    assert broken.status == 'COMPLETED' and broken.diagnostics == []                      # (ii) coherent trace
    trace = broken.model_dump(mode='json')
    assert len(trace['events']) == 2 * len(actions) and trace['snapshots']
    block_engine(monkeypatch)
    h = History(inst, config=cfg, mode=trace['mode'], code_snapshot=SNAP)
    assert h.state.export() == trace['initial_state']
    with pytest.raises(HistoryViolation) as exc:                                             # (iii) rejected
        extend(h, trace)
        h.finish()
    assert exc.value.diagnostic['code'] == history_code
    if action_id is not None:
        assert exc.value.diagnostic['action_id'] == action_id
    return exc.value


def ignoring(*codes):
    class Faulty(Engine):
        def fail(self, code, detail, a, resource=None):
            if code not in codes:
                super().fail(code, detail, a, resource)
    return Faulty


def test_engine_fault_seeded_delay_ignored(monkeypatch, nominal):
    class Faulty(Engine):
        def actual_duration(self, a, nominal):
            return nominal
    cfg = {'seed': 3, 'process': const(2)}
    check_fault(monkeypatch, instance(), cfg, nominal, Faulty, 'DURATION', 'DURATION')


def test_engine_fault_unavailability_window_ignored(monkeypatch, nominal):
    class Faulty(Engine):
        def windows(self):
            return []
    process = find(nominal, 'PROCESS', 'J0')
    cfg = {'machine_unavailable': [{'resource_id': process['machine_id'], 'start': const(process['start']), 'duration': const(1)}]}
    check_fault(monkeypatch, instance(), cfg, nominal, Faulty, 'UNAVAILABLE', 'UNAVAILABLE')


def test_engine_fault_machine_calendar_ignored(monkeypatch, nominal):
    class Faulty(Engine):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.ms = {k: m.model_copy(update={'calendar': []}) for k, m in self.ms.items()}
    process = find(nominal, 'PROCESS', 'J0')
    middle = (process['start'] + process['end']) // 2

    def calendar(machines):
        return [dict(m, calendar=[{'start': middle, 'end': middle + 1}]) if m['id'] == process['machine_id'] else m for m in machines]
    check_fault(monkeypatch, instance(machines=calendar), {}, nominal, Faulty, 'CALENDAR', 'CALENDAR', process['id'])


def test_engine_fault_vehicle_mission_unchecked(monkeypatch, nominal):
    mission = find(nominal, 'C_source', 'J1')['mission_id']
    actions = [dict(a, mission_id='J1/mission/7') if a.get('mission_id') == mission else a for a in nominal]
    check_fault(monkeypatch, instance(), {}, actions, ignoring('MISSION', 'CARGO'), 'MISSION', 'MISSION')


def test_engine_fault_piece_release_ignored(monkeypatch, nominal):
    first = find(nominal, 'C_source', 'J1')
    inst = instance()
    seconds = inst.time_unit.seconds_per_tick * (first['start'] + 3)

    def late(jobs):
        return [dict(j, release=seconds) if j['id'] == 'J1' else j for j in jobs]
    check_fault(monkeypatch, instance(jobs=late), {}, nominal, ignoring('RELEASE'), 'RELEASE', 'RELEASE')


def test_engine_fault_end_before_declared_end(monkeypatch, nominal):
    process = find(nominal, 'PROCESS', 'J0')
    unload = find(nominal, 'U', 'J0')
    shift = unload['start'] - (process['end'] - 1)
    actions = [dict(a, start=a['start'] - shift, end=a['end'] - shift) if a['id'] == unload['id'] else a for a in nominal]

    class Faulty(Engine):
        # Completes a PROCESS one tick before its declared end when a batch occurs then.
        def advance(self, t, starts):
            early = [a for a in self.state.active.values() if a['type'] == 'PROCESS' and a['end'] == t + 1]
            if early and isinstance(t, int) and t >= self.state.timestamp:
                self.state.timestamp = t
                for a in early:
                    self.complete(a)
            super().advance(t, starts)
    exc = check_fault(monkeypatch, instance(), {}, actions, Faulty, 'PRECONDITION', 'PRECONDITION')
    assert exc.diagnostic['action_id'] == unload['id']


def test_history_rejects_tampered_snapshot_and_restores_state(monkeypatch, executions):
    inst, cfg, bundle = executions['delays']
    trace = bundle['trace']
    block_engine(monkeypatch)
    forged = dict(trace, snapshots=[dict(s) for s in trace['snapshots']])
    forged['snapshots'][3] = dict(forged['snapshots'][3], machines={k: 'J9' for k in forged['snapshots'][3]['machines']})
    h = History(inst, config=cfg, mode=trace['mode'], code_snapshot=SNAP)
    with pytest.raises(HistoryViolation):
        extend(h, forged)
    # A rejected batch is transactional: the state stays as before.
    h = History(inst, config=cfg, mode=trace['mode'], code_snapshot=SNAP)
    before = h.state.export()
    start = next(e['action'] for e in trace['events'] if e['type'] == 'START' and e['action']['start'] > 0)
    with pytest.raises(HistoryViolation):
        h.advance(0, [start])
    assert h.state.export() == before and h.trace.events == [] and h.trace.snapshots == []


# ------------------------------------- (c) one injected fault per replay check
# Each test below targets one check of the history replay: the real Engine
# rejects the action list at that action, an Engine that ignores the same rule
# produces a complete and coherent trace, and the history rejects it with the
# same code at the same action (so removing that check from the history fails).
def edit(actions, action_id, **changes):
    assert any(a['id'] == action_id for a in actions)
    return [dict(a, **changes) if a['id'] == action_id else a for a in actions]


RENAME = {'M1': 'M0', 'IN_M1': 'IN_M0', 'OUT_M1': 'OUT_M0', 'dock_M1': 'dock_M0', 'R1': 'R0'}


def rename(value):
    if isinstance(value, dict):
        return {k: rename(v) for k, v in value.items()}
    if isinstance(value, list):
        return [rename(v) for v in value]
    return RENAME.get(value, value) if isinstance(value, str) else value


def same_machine(nominal):
    """J1 also runs on M0 (its buffers, dock and arm); the nominal schedule stays feasible."""
    def jobs(items):
        return [dict(j, operations=[dict(o, alternatives=rename(o['alternatives'])) for o in j['operations']])
                if j['id'] == 'J1' else j for j in items]
    return instance(jobs=jobs), [rename(a) if a.get('job_id') == 'J1' or a['type'] == 'EMPTY_MOVE' else a for a in nominal]


def test_engine_fault_machine_shared_by_two_pieces(monkeypatch, nominal):
    inst, actions = same_machine(nominal)
    j0_unload, j1_load = find(actions, 'U', 'J0'), find(actions, 'L', 'J1')
    # J1 is loaded on M0 while J0 still owns it (processed, not yet unloaded).
    actions = edit(actions, j0_unload['id'], start=j1_load['end'], end=j1_load['end'] + 1)
    check_fault(monkeypatch, inst, {}, actions, ignoring('MACHINE_CAPACITY'), 'MACHINE_CAPACITY', 'MACHINE_CAPACITY', j1_load['id'])


def test_engine_fault_arm_double_booked(monkeypatch, nominal):
    inst, actions = same_machine(nominal)
    j0_unload, j1_drop = find(actions, 'U', 'J0'), find(actions, 'D', 'J1')
    # R0 unloads J0 and drops J1 into IN_M0 during the same tick.
    actions = edit(actions, j0_unload['id'], start=j1_drop['start'], end=j1_drop['end'])
    second = max(j0_unload['id'], j1_drop['id'])   # starts of one tick are replayed in id order
    check_fault(monkeypatch, inst, {}, actions, ignoring('ARM_BUSY'), 'ARM_BUSY', 'ARM_BUSY', second)


def test_engine_fault_arm_out_of_reach(monkeypatch, nominal):
    drop = find(nominal, 'D', 'J0')
    resources = [dict(r, id='R1') if r['kind'] == 'arm' else r for r in drop['resources']]
    actions = edit(nominal, drop['id'], resources=resources)
    check_fault(monkeypatch, instance(), {}, actions, ignoring('ARM_COMPATIBILITY'), 'ARM_COMPATIBILITY', 'ARM_COMPATIBILITY', drop['id'])


def test_engine_fault_handling_delay_ignored(monkeypatch, nominal):
    class Faulty(Engine):
        def actual_duration(self, a, nominal):
            return nominal if a['type'] != 'PROCESS' else super().actual_duration(a, nominal)
    cfg = {'seed': 3, 'handling': const(1)}
    first = min(nominal, key=lambda a: (a['start'], a['id']))
    assert first['type'] == 'C_source'
    check_fault(monkeypatch, instance(), cfg, nominal, Faulty, 'DURATION', 'DURATION', first['id'])


def test_engine_fault_service_resource_missing(monkeypatch, nominal):
    drop = find(nominal, 'D', 'J0')
    actions = edit(nominal, drop['id'], resources=[r for r in drop['resources'] if r['kind'] != 'dock'])
    check_fault(monkeypatch, instance(), {}, actions, ignoring('RESOURCES'), 'RESOURCES', 'RESOURCES', drop['id'])


def test_engine_fault_service_resource_duplicated(monkeypatch, nominal):
    drop = find(nominal, 'D', 'J0')
    actions = edit(nominal, drop['id'], resources=drop['resources'] + [drop['resources'][-1]])
    check_fault(monkeypatch, instance(), {}, actions, ignoring('RESOURCES'), 'RESOURCES', 'RESOURCES', drop['id'])


def test_engine_fault_empty_move_extra_resource(monkeypatch, nominal):
    empty = next(a for a in nominal if a['type'] == 'EMPTY_MOVE')
    actions = edit(nominal, empty['id'], resources=empty['resources'] + [{'kind': 'dock', 'id': empty['origin']['id']}])
    check_fault(monkeypatch, instance(), {}, actions, ignoring('RESOURCES'), 'RESOURCES', 'RESOURCES', empty['id'])


def test_engine_fault_empty_move_of_loaded_vehicle(monkeypatch, nominal):
    pick = find(nominal, 'C_source', 'J1')
    dock = {'kind': 'dock', 'id': 'source_dock'}
    hop = {'id': 'fault/hop', 'type': 'EMPTY_MOVE', 'start': pick['end'], 'end': pick['end'], 'job_id': None,
           'vehicle_id': pick['vehicle_id'], 'machine_id': None, 'operation_id': None, 'mission_id': None,
           'resources': [{'kind': 'vehicle', 'id': pick['vehicle_id']}], 'origin': dock, 'destination': dock}
    template = next(a for a in nominal if a['type'] == 'EMPTY_MOVE')
    hop = {k: hop.get(k, template[k]) for k in template}
    check_fault(monkeypatch, instance(), {}, nominal + [hop], ignoring('VEHICLE_BUSY'), 'VEHICLE_BUSY', 'VEHICLE_BUSY', hop['id'])


def test_engine_fault_empty_move_wrong_origin(monkeypatch, nominal):
    empty = next(a for a in nominal if a['type'] == 'EMPTY_MOVE')
    actions = edit(nominal, empty['id'], origin={'kind': 'dock', 'id': 'dock_M1'})
    check_fault(monkeypatch, instance(), {}, actions, ignoring('POSITION'), 'POSITION', 'POSITION', empty['id'])


def test_engine_fault_loaded_move_wrong_dock(monkeypatch, nominal):
    move = find(nominal, 'MOVE', 'J1')
    actions = edit(nominal, move['id'], origin_dock_id='dock_M0')
    check_fault(monkeypatch, instance(), {}, actions, ignoring('POSITION'), 'POSITION', 'POSITION', move['id'])


def test_engine_fault_piece_origin_mismatch(monkeypatch, nominal):
    pick = find(nominal, 'C_source', 'J0')
    actions = edit(nominal, pick['id'], origin={'kind': 'source', 'id': 'elsewhere'})
    check_fault(monkeypatch, instance(), {}, actions, ignoring('PIECE_LOCATION'), 'PIECE_LOCATION', 'PIECE_LOCATION', pick['id'])


def test_engine_fault_service_destination_mismatch(monkeypatch, nominal):
    drop = find(nominal, 'D_sink', 'J0')
    actions = edit(nominal, drop['id'], destination={'kind': 'sink', 'id': 'elsewhere'})
    check_fault(monkeypatch, instance(), {}, actions, ignoring('PIECE_LOCATION'), 'PIECE_LOCATION', 'PIECE_LOCATION', drop['id'])


def test_engine_fault_operation_id_mismatch(monkeypatch, nominal):
    drop = find(nominal, 'D', 'J0')
    actions = edit(nominal, drop['id'], operation_id='J1_O0')
    check_fault(monkeypatch, instance(), {}, actions, ignoring('OPERATION'), 'OPERATION', 'OPERATION', drop['id'])


def test_engine_fault_machine_on_transport_step(monkeypatch, nominal):
    move = find(nominal, 'MOVE', 'J0')
    actions = edit(nominal, move['id'], machine_id='M0')
    check_fault(monkeypatch, instance(), {}, actions, ignoring('ACTION_LINK'), 'ACTION_LINK', 'ACTION_LINK', move['id'])


def test_engine_fault_mission_on_machine_step(monkeypatch, nominal):
    load = find(nominal, 'L', 'J0')
    actions = edit(nominal, load['id'], mission_id='J0/mission/0')
    check_fault(monkeypatch, instance(), {}, actions, ignoring('ACTION_LINK'), 'ACTION_LINK', 'ACTION_LINK', load['id'])


def test_engine_fault_terminal_parking_missed(monkeypatch, nominal):
    last = max(nominal, key=lambda a: a['end'])
    assert last['type'] == 'EMPTY_MOVE' and last['destination']['kind'] == 'parking'
    actions = [a for a in nominal if a['id'] != last['id']]
    before = max(actions, key=lambda a: a['end'])
    check_fault(monkeypatch, instance(), {}, actions, ignoring('TERMINAL_PARKING'), 'TERMINAL_PARKING', 'TERMINAL_PARKING', before['id'])


def test_engine_fault_parking_capacity(monkeypatch, nominal):
    last = max(nominal, key=lambda a: a['end'])
    parking = last['destination']

    spot = next(p for p in instance().parking_slots if p.id == 'park1').position

    def second(vehicles):
        extra = dict(vehicles[0], id='AMRX', initial_location_ref={'kind': 'parking', 'id': 'park1'},
                     initial_position=list(spot), terminal_parking_id=None)
        return vehicles + [extra]
    inst = instance(vehicles=second)
    extra = dict(last, id='fault/park', vehicle_id='AMRX', start=last['end'], end=last['end'] + 2,
                 resources=[{'kind': 'vehicle', 'id': 'AMRX'}], origin={'kind': 'parking', 'id': 'park1'}, destination=parking)
    check_fault(monkeypatch, inst, {}, nominal + [extra], ignoring('LOCATION_CAPACITY'), 'LOCATION_CAPACITY', 'LOCATION_CAPACITY')


def test_engine_fault_arm_not_permitted(monkeypatch, nominal):
    def arms(items):
        return [dict(r, compatible_machines=[]) if r['id'] == 'R0' else r for r in items]
    drop = find(nominal, 'D', 'J0')           # R0 reaches M0 but is no longer allowed to serve it
    check_fault(monkeypatch, instance(arms=arms), {}, nominal, ignoring('ARM_COMPATIBILITY'),
                'ARM_COMPATIBILITY', 'ARM_COMPATIBILITY', drop['id'])


def test_engine_fault_two_arms_on_one_service(monkeypatch, nominal):
    drop = find(nominal, 'D', 'J0')
    actions = edit(nominal, drop['id'], resources=drop['resources'] + [{'kind': 'arm', 'id': 'R1'}])
    check_fault(monkeypatch, instance(), {}, actions, ignoring('ARM', 'RESOURCES'), 'ARM', 'ARM', drop['id'])


def test_engine_fault_arm_workspace_obstacle(monkeypatch, nominal):
    box = [{'id': 'B0', 'minimum': [0.0, 1.8], 'maximum': [0.2, 2.0]}]   # within reach of R_source only
    pick = find(nominal, 'C_source', 'J0')
    check_fault(monkeypatch, instance(obstacles=box), {}, nominal, ignoring('ARM_OBSTACLE'),
                'ARM_OBSTACLE', 'ARM_OBSTACLE', pick['id'])


def test_engine_fault_load_class_not_carried(monkeypatch, nominal):
    def jobs(items):
        return [dict(j, load_class='heavy') if j['id'] == 'J0' else j for j in items]
    pick = find(nominal, 'C_source', 'J0')
    check_fault(monkeypatch, instance(jobs=jobs), {}, nominal, ignoring('LOAD_COMPATIBILITY'),
                'LOAD_COMPATIBILITY', 'LOAD_COMPATIBILITY', pick['id'])


def test_engine_fault_vehicle_still_moving(monkeypatch, nominal):
    pick, empty = find(nominal, 'C_source', 'J1'), next(a for a in nominal if a['type'] == 'EMPTY_MOVE')
    actions = edit(nominal, pick['id'], start=empty['end'] - 1, end=empty['end'])
    check_fault(monkeypatch, instance(), {}, actions, ignoring('VEHICLE_BUSY', 'POSITION'), 'VEHICLE_BUSY', 'VEHICLE_BUSY', pick['id'])


def test_engine_fault_service_vehicle_off_dock(monkeypatch, nominal):
    empty, pick = next(a for a in nominal if a['type'] == 'EMPTY_MOVE'), find(nominal, 'C_source', 'J1')
    actions = edit(nominal, empty['id'], destination={'kind': 'dock', 'id': 'dock_M1'})
    check_fault(monkeypatch, instance(), {}, actions, ignoring('POSITION'), 'POSITION', 'POSITION', pick['id'])


def test_engine_fault_loaded_move_destination(monkeypatch, nominal):
    move = find(nominal, 'MOVE', 'J0')
    actions = edit(nominal, move['id'], destination={'kind': 'dock', 'id': move['destination_dock_id']})
    check_fault(monkeypatch, instance(), {}, actions, ignoring('PIECE_LOCATION', 'CONSERVATION'),
                'PIECE_LOCATION', 'PIECE_LOCATION', move['id'])


def test_engine_fault_process_destination(monkeypatch, nominal):
    process = find(nominal, 'PROCESS', 'J0')
    actions = edit(nominal, process['id'], destination={'kind': 'machine', 'id': 'M1'})
    check_fault(monkeypatch, instance(), {}, actions, ignoring('PIECE_LOCATION'), 'PIECE_LOCATION', 'PIECE_LOCATION', process['id'])


def test_engine_fault_buffer_over_capacity(monkeypatch, nominal):
    inst, actions = same_machine(nominal)
    pick, move, drop, load = (find(actions, k, j) for k, j in (('C_source', 'J1'), ('MOVE', 'J1'), ('D', 'J1'), ('L', 'J0')))
    # J1 is dropped into IN_M0 while J0 still waits there (capacity 1); J0 is loaded just after.
    t = pick['end']
    actions = edit(actions, move['id'], start=t, end=t + 1)
    actions = edit(actions, drop['id'], start=t + 1, end=t + 2)
    actions = edit(actions, load['id'], start=t + 2, end=t + 3)
    check_fault(monkeypatch, inst, {}, actions, ignoring('BUFFER_CAPACITY'), 'BUFFER_CAPACITY', 'BUFFER_CAPACITY', drop['id'])


def test_engine_fault_calendar_window_at_a_batch(monkeypatch, nominal):
    class Faulty(Engine):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.ms = {k: m.model_copy(update={'calendar': []}) for k, m in self.ms.items()}
    unload, collect = find(nominal, 'U', 'J0'), find(nominal, 'C', 'J0')
    actions = edit(nominal, unload['id'], start=collect['start'] - 1, end=collect['start'])
    process = find(nominal, 'PROCESS', 'J0')
    batch = min(x for a in actions for x in (a['start'], a['end']) if x > process['end'])

    def calendar(machines):
        return [dict(m, calendar=[{'start': batch, 'end': batch + 1}]) if m['id'] == 'M0' else m for m in machines]
    inst = instance(machines=calendar)
    check_fault(monkeypatch, inst, {}, actions, Faulty, 'CALENDAR', 'CALENDAR', 'machine/M0')
    # The window is seen at the batch inside it, not later as a crossed window.
    h = History(inst, code_snapshot=SNAP)
    trace = Faulty(inst, spatial=True, code_snapshot=SNAP).run(actions).model_dump(mode='json')
    with pytest.raises(HistoryViolation):
        extend(h, trace)
    assert h.trace.snapshots and h.trace.snapshots[-1]['timestamp'] < batch


# ----------------------------------------- (d) direct batches the Engine never emits
def rejected(h, t, starts):
    before, n = h.state.export(), len(h.trace.events)
    with pytest.raises(HistoryViolation) as exc:
        h.advance(t, starts)
    assert h.state.export() == before and len(h.trace.events) == n      # transactional
    return exc.value.diagnostic


def test_history_rejects_malformed_batches(nominal):
    inst = instance()
    first = find(nominal, 'C_source', 'J0')
    h = History(inst, code_snapshot=SNAP)
    assert rejected(h, 0, [dict(first, type='BOGUS')])['code'] == 'ACTION_TYPE'
    assert rejected(h, 0, [dict(first, start=first['start'] + 5, end=first['end'] + 5)])['code'] == 'TIME'
    assert rejected(h, 0, [dict(first, end=inst.horizon + 1)])['code'] == 'TIME'
    assert rejected(h, inst.horizon + 1, [])['code'] == 'CLOCK'
    assert rejected(h, 1.0, [])['code'] == 'CLOCK'
    h.advance(0, [first])
    assert rejected(h, first['end'] + 1, [])['code'] == 'MISSED_EVENT'        # its END was skipped
    h.advance(first['end'], [])
    assert rejected(h, 0, [])['code'] == 'CLOCK'
    again = dict(first, start=first['end'], end=first['end'] + 1)
    assert rejected(h, first['end'], [again])['code'] == 'ACTION_ID'
    # Loading a second piece on a vehicle that already carries one.
    other = dict(find(nominal, 'C_source', 'J1'), start=first['end'], end=first['end'] + 1)
    diag = rejected(h, first['end'], [other])
    assert (diag['code'], diag['action_id']) == ('VEHICLE_CAPACITY', other['id'])
    # A failing batch after a valid start of the same batch leaves no trace of either.
    move = find(nominal, 'MOVE', 'J0')
    rejected(h, move['start'], [move, dict(other, start=move['start'], end=move['start'] + 1)])
    assert h.state.timestamp == first['end']


def test_history_rejects_move_of_another_vehicle(nominal):
    h = History(second_vehicle(), code_snapshot=SNAP)
    pick, move = find(nominal, 'C_source', 'J0'), find(nominal, 'MOVE', 'J0')
    h.advance(0, [pick])
    h.advance(pick['end'], [])
    stolen = dict(move, vehicle_id='AMRX', resources=[{'kind': 'vehicle', 'id': 'AMRX'}])
    diag = rejected(h, move['start'], [stolen])
    assert (diag['code'], diag['action_id']) == ('CARGO', move['id'])


def test_history_rejects_tampered_trace_records(executions, monkeypatch):
    inst, cfg, bundle = executions['delays']
    trace = bundle['trace']
    block_engine(monkeypatch)

    def code(forged, prefix=None):
        h = History(inst, config=cfg, mode=trace['mode'], code_snapshot=SNAP)
        if prefix is not None:
            extend(h, prefix)
        with pytest.raises(HistoryViolation) as exc:
            extend(h, forged)
        return exc.value.diagnostic['code'], exc.value.diagnostic['action_id']

    events = deepcopy(trace['events'])
    start = next(i for i, e in enumerate(events) if e['type'] == 'START' and e['timestamp'] > 0)
    assert code(dict(trace, events=events[:start + 1] + [events[start]] + events[start + 1:])) == ('ACTION_ID', 'trace')
    events = deepcopy(trace['events'])
    events[start]['action']['start'] = float(events[start]['action']['start'])
    assert code(dict(trace, events=events)) == ('TICKS', 'trace')
    events = deepcopy(trace['events'])
    end = max(i for i, e in enumerate(events) if e['type'] == 'END')
    events[end]['action']['note'] = 'rewritten'
    assert code(dict(trace, events=events)) == ('EVENTS', 'trace')
    half = len(trace['snapshots']) // 2
    stamp = trace['snapshots'][half - 1]['timestamp']
    prefix = dict(trace, snapshots=trace['snapshots'][:half], events=[e for e in trace['events'] if e['timestamp'] <= stamp])
    snapshots = deepcopy(trace['snapshots'])
    snapshots[0]['timestamp'] = -1
    assert code(dict(trace, snapshots=snapshots), prefix) == ('PREFIX', 'trace')


def test_history_rejects_machine_not_an_alternative(nominal):
    # The Engine cannot even produce this trace (it has no duration for the wrong machine).
    _, actions = same_machine(nominal)        # J1 runs on M0, but the instance only allows M1
    h = History(instance(), code_snapshot=SNAP)
    with pytest.raises(HistoryViolation) as exc:
        for t in sorted({x for a in actions for x in (a['start'], a['end'])}):
            h.advance(t, [a for a in actions if a['start'] == t])
    assert (exc.value.diagnostic['code'], exc.value.diagnostic['action_id']) == ('OPERATION', find(actions, 'D', 'J1')['id'])


def drive(h, actions, times=None):
    for t in sorted(times or {x for a in actions for x in (a['start'], a['end'])}):
        h.advance(t, [a for a in actions if a['start'] == t])


def test_history_rejects_calendar_window_crossed_between_batches(nominal):
    # A trace with no batch inside the window (an Engine that does not stop at
    # window starts): the ownership across [previous batch, next batch) is checked.
    unload, collect = find(nominal, 'U', 'J0'), find(nominal, 'C', 'J0')
    actions = edit(nominal, unload['id'], start=collect['start'] - 1, end=collect['start'])
    owned = (find(nominal, 'PROCESS', 'J0')['end'], collect['start'] - 1)   # J0 owns M0, processed, not unloaded
    batches = sorted({x for a in actions for x in (a['start'], a['end']) if owned[0] <= x <= owned[1]})
    before, after = next((a, b) for a, b in zip(batches, batches[1:]) if b - a >= 2)

    def calendar(machines):
        return [dict(m, calendar=[{'start': before + 1, 'end': before + 2}]) if m['id'] == 'M0' else m for m in machines]
    h = History(instance(machines=calendar), code_snapshot=SNAP)
    with pytest.raises(HistoryViolation) as exc:
        drive(h, actions)
    d = exc.value.diagnostic
    assert (d['code'], d['action_id'], d['timestamp'], h.state.timestamp) == ('CALENDAR', 'machine/M0', before + 1, before)


def test_history_rejects_machine_changed_within_operation(nominal):
    def jobs(items):
        return [dict(j, operations=[dict(o, alternatives=o['alternatives'] + [dict(o['alternatives'][0], machine_id='M1')])
                                    for o in j['operations']]) if j['id'] == 'J0' else j for j in items]
    load = find(nominal, 'L', 'J0')
    h = History(instance(jobs=jobs), code_snapshot=SNAP)
    drive(h, [a for a in nominal if a['end'] <= load['start']], {x for a in nominal for x in (a['start'], a['end']) if x <= load['start']} - {load['start']})
    other = dict(load, machine_id='M1', resources=[{'kind': 'arm', 'id': 'R1'}, {'kind': 'machine', 'id': 'M1'}],
                 destination={'kind': 'machine', 'id': 'M1'})
    diag = rejected(h, load['start'], [a for a in nominal if a['start'] == load['start'] and a['id'] != load['id']] + [other])
    assert (diag['code'], diag['action_id']) == ('MACHINE_LINK', load['id'])


# ------------------------- (c) checks only reachable with a second AMR, a reduced
# reach, a late vehicle availability or non-integer durations (cycle-2 mutants)
def second_vehicle(availability=0.0):
    spot = next(p for p in instance().parking_slots if p.id == 'park1').position

    def second(vehicles):
        return vehicles + [dict(vehicles[0], id='AMRX', initial_location_ref={'kind': 'parking', 'id': 'park1'},
                                initial_position=list(spot), terminal_parking_id=None, availability=availability)]
    return instance(vehicles=second)


def hop(nominal, start, destination):
    template = next(a for a in nominal if a['type'] == 'EMPTY_MOVE')
    return dict(template, id='fault/hop', vehicle_id='AMRX', start=start, end=start + 2,
                resources=[{'kind': 'vehicle', 'id': 'AMRX'}], origin={'kind': 'parking', 'id': 'park1'},
                destination=destination)


def test_engine_fault_dock_capacity(monkeypatch, nominal):
    # AMRX waits on dock_M1 (capacity 1) when AMR0 arrives there with J1.
    extra = hop(nominal, 0, {'kind': 'dock', 'id': 'dock_M1'})
    check_fault(monkeypatch, second_vehicle(), {}, nominal + [extra], ignoring('LOCATION_CAPACITY'),
                'LOCATION_CAPACITY', 'LOCATION_CAPACITY')


def test_engine_fault_arm_reach(monkeypatch, nominal):
    def arms(items):   # R0 keeps its permission on M0, but its docks are now out of reach
        return [dict(r, reach=0.9) if r['id'] == 'R0' else r for r in items]
    drop = find(nominal, 'D', 'J0')
    check_fault(monkeypatch, instance(arms=arms), {}, nominal, ignoring('ARM_COMPATIBILITY'),
                'ARM_COMPATIBILITY', 'ARM_COMPATIBILITY', drop['id'])


def test_engine_fault_vehicle_not_yet_available(monkeypatch, nominal):
    def vehicles(items):
        return [dict(items[0], availability=5.0)] + items[1:]
    pick = min(nominal, key=lambda a: (a['start'], a['id']))
    assert pick['type'] == 'C_source' and pick['start'] < 5
    # (the empty move at t=4 is also early: the faulty Engine ignores both rules)
    check_fault(monkeypatch, instance(vehicles=vehicles), {}, nominal, ignoring('VEHICLE_BUSY', 'POSITION'),
                'VEHICLE_BUSY', 'VEHICLE_BUSY', pick['id'])


def test_engine_fault_empty_move_before_availability(monkeypatch, nominal):
    extra = hop(nominal, 1, {'kind': 'parking', 'id': 'park1'})
    check_fault(monkeypatch, second_vehicle(availability=50.0), {}, nominal + [extra], ignoring('POSITION'),
                'POSITION', 'POSITION', extra['id'])


def test_engine_fault_duration_rounded_down(monkeypatch):
    def jobs(items):   # x.5 durations: PROCESS lasts ceil(x.5) ticks, never floor(x.5)
        return [dict(j, operations=[dict(o, alternatives=[dict(a, duration=a['duration'] + 0.5) for a in o['alternatives']])
                                    for o in j['operations']]) for j in items]
    inst = instance(jobs=jobs)
    good = run(inst, {}, max_seconds=10, code_snapshot=SNAP)
    assert good['executable']
    actions = [dict(a, end=a['end'] - 1) if a['type'] == 'PROCESS' else a for a in good['bundle']['physical_actions']]
    first = min((a for a in actions if a['type'] == 'PROCESS'), key=lambda a: (a['start'], a['id']))
    check_fault(monkeypatch, inst, {}, actions, ignoring('DURATION'), 'DURATION', 'DURATION', first['id'])
