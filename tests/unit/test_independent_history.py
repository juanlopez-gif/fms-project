"""P13-T05 (audit P-18): the validation layer replays executions without the producing Engine.

* the validation package neither imports nor names the engine or the producers;
* real perturbed executions replay identically with the engine modules blocked;
* an Engine with an injected fault produces a coherent trace that the real Engine
  rejects for the same actions and that the independent history also rejects.
"""
import ast
import sys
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
    base = load_instance(ROOT / 'instances/tiny/mission_interleaving.json')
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


def check_fault(monkeypatch, inst, cfg, actions, faulty, engine_code, history_code):
    real = Engine(inst, spatial=True, code_snapshot=SNAP, perturbations=cfg).run(actions)
    assert real.status == 'INVALID_PLAN' and real.diagnostics[0]['code'] == engine_code   # (i) the fault is real
    broken = faulty(inst, spatial=True, code_snapshot=SNAP, perturbations=cfg).run(actions)
    assert broken.status == 'COMPLETED' and broken.diagnostics == []                      # (ii) coherent trace
    trace = broken.model_dump(mode='json')
    assert len(trace['events']) == 2 * len(actions) and trace['snapshots']
    block_engine(monkeypatch)
    h = History(inst, config=cfg, mode=trace['mode'], code_snapshot=SNAP)
    assert h.state.export() == trace['initial_state']
    with pytest.raises(HistoryViolation) as exc:                                             # (iii) rejected
        extend(h, trace)
    assert exc.value.diagnostic['code'] == history_code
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
    check_fault(monkeypatch, instance(machines=calendar), {}, nominal, Faulty, 'CALENDAR', 'CALENDAR')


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
