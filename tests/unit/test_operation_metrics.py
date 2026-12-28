"""P17-T05: operation metrics computed by the independent checker from the trace (rule v1)."""
import ast
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from fms.validation.operation_metrics import SCHEMA, operation_metrics

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / 'src/fms/validation/operation_metrics.py'


def act(aid, typ, *, v=None, job=None, mission=None, res=(), origin=None, dest=None, ddock=None):
    a = dict(id=aid, type=typ, vehicle_id=v, job_id=job, mission_id=mission,
             resources=[dict(kind=k, id=i) for k, i in res])
    if origin:
        a['origin'] = dict(kind=origin[0], id=origin[1])
    if dest:
        a['destination'] = dict(kind=dest[0], id=dest[1])
    if ddock:
        a['destination_dock_id'] = ddock
    return a


def make_trace(spec):
    evs = []
    for s, e, a in spec:
        evs.append((s, 1, dict(timestamp=s, type='START', action=dict(a, start=s, end=e))))
        evs.append((e, 0, dict(timestamp=e, type='END', action=dict(a, start=s, end=e))))
    evs.sort(key=lambda x: (x[0], x[1]))
    return dict(status='COMPLETED', events=[x[2] for x in evs])


INST = NS(vehicles=[NS(id='V0'), NS(id='V1'), NS(id='V2'), NS(id='V3')],
          machines=[NS(id='M0', in_buffer='IN0', out_buffer='OUT0')],
          buffers=[NS(id='IN0', capacity=1), NS(id='OUT0', capacity=1)])

SPEC = [
    # V0 reaches dock D at 2 and is served there at 10: window [2, 10).
    (0, 2, act('m0', 'MOVE', v='V0', job='A', mission='A/m', res=[('vehicle', 'V0')], ddock='D')),
    (10, 11, act('cA', 'C', v='V0', job='A', mission='A/m', res=[('dock', 'D'), ('vehicle', 'V0')],
                 origin=('buffer', 'OUT0'), dest=('vehicle', 'V0'))),
    # V2 occupies D on [1, 5) (partially before the window), V1 on [4, 7): union [2, 7) = 5, not 3 + 3.
    (0, 1, act('e2', 'EMPTY_MOVE', v='V2', res=[('vehicle', 'V2')], origin=('initial', 'V2'), dest=('dock', 'D'))),
    (1, 5, act('cZ', 'C', v='V2', job='Z', mission='Z/m', res=[('dock', 'D'), ('vehicle', 'V2')],
               origin=('buffer', 'IN0'), dest=('vehicle', 'V2'))),
    (0, 4, act('m1', 'MOVE', v='V1', job='X', mission='X/m', res=[('vehicle', 'V1')], ddock='D')),
    (4, 7, act('dX', 'D', v='V1', job='X', mission='X/m', res=[('dock', 'D'), ('vehicle', 'V1')],
               origin=('vehicle', 'V1'), dest=('buffer', 'IN0'))),
    # M0: A unloaded into OUT0 (capacity 1) at 3, picked up at [10, 11) -> OUT0 full on [3, 11).
    (0, 3, act('pA', 'PROCESS', job='A', res=[('machine', 'M0')], origin=('machine', 'M0'), dest=('machine', 'M0'))),
    (3, 4, act('uA', 'U', job='A', res=[('machine', 'M0')], origin=('machine', 'M0'), dest=('buffer', 'OUT0'))),
    # B ends at 8 and is unloaded at 12: blocked only on [8, 11) = 3.
    (4, 8, act('pB', 'PROCESS', job='B', res=[('machine', 'M0')], origin=('machine', 'M0'), dest=('machine', 'M0'))),
    (12, 13, act('uB', 'U', job='B', res=[('machine', 'M0')], origin=('machine', 'M0'), dest=('buffer', 'OUT0'))),
    (13, 14, act('cB', 'C', v='V1', job='B', mission='B/m', res=[('dock', 'D'), ('vehicle', 'V1')],
                 origin=('buffer', 'OUT0'), dest=('vehicle', 'V1'))),
    # C ends at 15 and is unloaded at 17 with OUT0 empty: gap without a full buffer, 0.
    (13, 15, act('pC', 'PROCESS', job='C', res=[('machine', 'M0')], origin=('machine', 'M0'), dest=('machine', 'M0'))),
    (17, 18, act('uC', 'U', job='C', res=[('machine', 'M0')], origin=('machine', 'M0'), dest=('buffer', 'OUT0'))),
]

PLAN = dict(actions=[
    dict(id='p0', type='C', vehicle_id='V0', mission_id='A/m', start=9, end=10),
    dict(id='p1', type='C', vehicle_id='V1', mission_id='B/m', start=2, end=3),
    dict(id='p2', type='D', vehicle_id='V1', mission_id='X/m', start=6, end=7),
    dict(id='p3', type='PROCESS', vehicle_id=None, mission_id=None, start=0, end=3),
])
REPLANS = [dict(decided_at=2, effective_at=5), dict(decided_at=4, effective_at=None), dict(tick=1)]


def test_synthetic_metrics():
    trace = make_trace(SPEC)
    before = deepcopy((trace, PLAN, REPLANS))
    got = operation_metrics(INST, trace, PLAN, REPLANS)
    assert (trace, PLAN, REPLANS) == before
    assert got == {
        'schema': SCHEMA,
        'dock_wait': {'total': 5, 'by_vehicle': {'V0': 5, 'V1': 0, 'V2': 0, 'V3': 0}},
        'machine_blocked': {'total': 3, 'by_machine': {'M0': 3}},
        'empty_trips': {'count': 1, 'time': 1, 'by_vehicle': {
            'V0': {'count': 0, 'time': 0}, 'V1': {'count': 0, 'time': 0},
            'V2': {'count': 1, 'time': 1}, 'V3': {'count': 0, 'time': 0}}},
        # V1 executes X then B against the planned B then X (reordering: 2); V2 runs an unplanned mission.
        'mission_changes': {'total': 3, 'by_vehicle': {'V0': 0, 'V1': 2, 'V2': 1, 'V3': 0}},
        'decision_time': {'decisions': 1, 'ticks': 3},
    }
    assert SCHEMA == 'operation-metrics-v1'
    assert json.loads(json.dumps(got)) == got
    bare = operation_metrics(INST, trace)
    assert bare['mission_changes'] is None and bare['decision_time'] == {'decisions': 0, 'ticks': 0}
    assert all(bare[k] == got[k] for k in ('dock_wait', 'machine_blocked', 'empty_trips'))


def test_full_output_buffer_blocks_machine():
    # Without the pickup of B, B stays in OUT0 until T_fin = 18, so the gap of C [15, 17) is blocked too.
    spec = [x for x in SPEC if x[2]['id'] != 'cB']
    assert operation_metrics(INST, make_trace(spec))['machine_blocked'] == {'total': 5, 'by_machine': {'M0': 5}}
    # With capacity 2 OUT0 never fills: no blocking at all.
    inst2 = NS(vehicles=INST.vehicles, machines=INST.machines,
               buffers=[NS(id='IN0', capacity=1), NS(id='OUT0', capacity=2)])
    assert operation_metrics(inst2, make_trace(SPEC))['machine_blocked'] == {'total': 0, 'by_machine': {'M0': 0}}


def test_rejects_unfinished_or_duplicate_actions():
    unfinished = make_trace(SPEC)
    unfinished['events'] = [e for e in unfinished['events'] if not (e['type'] == 'END' and e['action']['id'] == 'uC')]
    with pytest.raises(ValueError):
        operation_metrics(INST, unfinished)
    dup = make_trace(SPEC)
    dup['events'] += [dict(timestamp=30, type='START', action=SPEC[0][2]), dict(timestamp=31, type='END', action=SPEC[0][2])]
    with pytest.raises(ValueError):
        operation_metrics(INST, dup)
    orphan = make_trace(SPEC)
    orphan['events'].append(dict(timestamp=40, type='END', action=dict(id='ghost', type='U')))
    with pytest.raises(ValueError):
        operation_metrics(INST, orphan)
    assert operation_metrics(INST, dict(events=[]))['empty_trips']['count'] == 0


def test_real_runs_deterministic(tmp_path):
    from fms.cli import load_instance, main
    from fms.simulation.strategies import run_strategy
    rel = 'instances/tiny/parallel_two_jobs_d05.json'
    out = tmp_path / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    inst, plan = load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())
    cfg = dict(seed=3, realization_key='job_sequence', process=dict(distribution='uniform', minimum=0, maximum=3))
    for strategy, extra in (('S0', {}), ('S3', {'replan': dict(decision_ticks=2)})):
        r = run_strategy(inst, deepcopy(plan), deepcopy(cfg), strategy, code_snapshot='0' * 64, **extra)
        assert r['status'] == 'FEASIBLE'
        trace = deepcopy(r['actual_trace'])
        m = operation_metrics(inst, r['actual_trace'], plan, r['replans'])
        assert r['actual_trace'] == trace
        assert m == operation_metrics(inst, deepcopy(trace), deepcopy(plan), deepcopy(r['replans']))
        assert set(m['dock_wait']['by_vehicle']) == {v.id for v in inst.vehicles}
        assert set(m['machine_blocked']['by_machine']) == {x.id for x in inst.machines}
        assert m['empty_trips']['count'] == sum(1 for e in trace['events']
                                                if e['type'] == 'START' and e['action']['type'] == 'EMPTY_MOVE')
        d = m['decision_time']
        if strategy == 'S0':
            assert d == {'decisions': 0, 'ticks': 0}
        else:
            assert d['ticks'] == 2 * d['decisions']


def test_no_engine_imports():
    tree = ast.parse(MODULE.read_text())
    assert not any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(tree))
    mods = [n.module or '' for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    mods += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    for m in mods:
        assert m.split('.')[0] not in ('time', 'random', 'datetime', 'secrets', 'uuid'), m
        assert not m.startswith('fms') or m.startswith('fms.validation'), m
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert not any('simulation' in s for s in strings)
