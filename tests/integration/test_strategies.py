"""P13-T07e: D-04 common interface run_strategy (S0, S1) and the completion-delay/stability metrics."""
import json
from copy import deepcopy
from pathlib import Path

import pytest
from fms.cli import main, load_instance
from fms.orchestration.snapshot import build_snapshot
from fms.simulation.controller import run as controller_run
from fms.simulation.plan_execution import run_plan
from fms.simulation.strategies import run_strategy, strategy_metrics

ROOT = Path(__file__).resolve().parents[2]
PROC_HANDLING = dict(seed=1, realization_key='job_sequence', process=dict(distribution='uniform', minimum=0, maximum=3),
                     handling=dict(distribution='uniform', minimum=0, maximum=2))
ALL3 = dict(PROC_HANDLING, seed=4, transport=dict(distribution='uniform', minimum=0, maximum=3))
ZERO_VS = dict(machine_changes=0, vehicle_changes=0, unmatched_nominal=0, unmatched_actual=0)


def _solve(factory, rel):
    out = factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


@pytest.fixture(scope='module')
def portable(tmp_path_factory):
    return _solve(tmp_path_factory, 'instances/perturbations/portable_cell_d05.json')


@pytest.fixture(scope='module')
def two(tmp_path_factory):
    return _solve(tmp_path_factory, 'instances/tiny/parallel_two_jobs_d05.json')


@pytest.fixture(scope='module')
def snap():
    return build_snapshot()


def _run(case, cfg, strategy, snap):
    instance, plan = case
    return run_strategy(instance, plan, deepcopy(cfg), strategy, max_seconds=60, code_snapshot=snap)


def _direct(case, cfg, strategy, snap):
    instance, plan = case
    if strategy == 'S0':
        return run_plan(instance, plan, deepcopy(cfg), on_deviation='shift')
    return controller_run(instance, deepcopy(cfg), max_seconds=60, code_snapshot=snap)


def _same_as_direct(receipt, direct):
    """The wrapper only adds two keys. S1 receipts carry wall-clock telemetry ('elapsed'), so physical
    content is compared: status, executable, diagnostics and the physical trace."""
    assert set(receipt) - set(direct) == {'strategy', 'strategy_metrics'} and set(direct) <= set(receipt)
    for k in ('status', 'executable', 'diagnostics', 'actual_trace', 'replans', 'safe_stops'):
        assert receipt.get(k) == direct.get(k), k
    return True


@pytest.mark.parametrize('strategy', ['S0', 'S1'])
def test_portable_unperturbed_zero_delay(portable, snap, strategy):
    r = _run(portable, {}, strategy, snap)
    m = r['strategy_metrics']
    assert r['strategy'] == strategy and m['strategy'] == strategy
    assert r['status'] == m['status'] == 'FEASIBLE'
    assert m['completion_delay']['sum'] == 0 and m['completion_delay']['max'] == 0
    assert set(m['completion_delay']['per_job'].values()) == {0}
    assert m['makespan'] == max(a['end'] for a in portable[1]['actions'] if a['type'] == 'D_sink')
    assert m['stability']['vs_nominal'] == ZERO_VS
    assert m['reconciliations'] == len(r['replans'])
    expected = 0 if strategy == 'S0' else None
    for k in ('replanifications', 'machine_changes', 'vehicle_changes', 'start_changes', 'abs_start_shift'):
        assert m['stability'][k] == expected


@pytest.mark.parametrize('strategy', ['S0', 'S1'])
def test_portable_seeded_delay_and_same_receipt_as_direct_call(portable, snap, strategy):
    r = _run(portable, PROC_HANDLING, strategy, snap)
    m = r['strategy_metrics']
    assert r['status'] == 'FEASIBLE'
    assert m['completion_delay']['sum'] > 0
    assert m['completion_delay']['sum'] == sum(m['completion_delay']['per_job'].values())
    assert m['completion_delay']['max'] == max(m['completion_delay']['per_job'].values())
    assert _same_as_direct(r, _direct(portable, PROC_HANDLING, strategy, snap))
    again = _run(portable, PROC_HANDLING, strategy, snap)
    assert again['strategy_metrics'] == m and again['actual_trace'] == r['actual_trace']


def test_two_jobs_s0_feasible(two, snap):
    r = _run(two, ALL3, 'S0', snap)
    m = r['strategy_metrics']
    assert r['status'] == 'FEASIBLE' and r['on_deviation'] == 'shift'
    assert None not in m['completion_delay']['per_job'].values()
    assert m['makespan'] is not None and m['stability']['replanifications'] == 0
    assert _same_as_direct(r, _direct(two, ALL3, 'S0', snap))


@pytest.mark.parametrize('cfg', [{}, ALL3], ids=['unperturbed', 'all3_seed4'])
def test_two_jobs_s1_honest_status(two, snap, cfg):
    """S1 stops on parallel_two_jobs even unperturbed: J1 is aboard an AMR whose only destination, the sink
    dock, is held by a parked AMR (D-04, Enmienda P13-T10). The stop is published DEADLOCK with a dock_wait
    certificate that the independent checker accepts again here; incomplete metrics are None, never 0."""
    from fms.validation.order_deadlock import verify_dock_deadlock
    r = _run(two, cfg, 'S1', snap)
    m = r['strategy_metrics']
    assert r['status'] == m['status'] == 'DEADLOCK'
    assert r['certificate']['kind'] == 'dock_wait'
    assert r['certificate']['closed'] == r['certificate']['pending_jobs'] == ['J1']
    assert verify_dock_deadlock(two[0], r['certificate'], r['checkpoint']) == {'valid': True, 'diagnostics': []}
    assert r['safe_stop_report']['valid'] is not None
    assert None in m['completion_delay']['per_job'].values()
    assert m['completion_delay']['sum'] is None and m['completion_delay']['max'] is None and m['makespan'] is None
    assert m['stability']['replanifications'] is None
    assert _same_as_direct(r, _direct(two, cfg, 'S1', snap))


@pytest.mark.parametrize('bad,exc', [('S9', ValueError), ('s0', ValueError), ('s3', ValueError)])
def test_rejected_strategies(portable, bad, exc):
    with pytest.raises(exc):
        run_strategy(portable[0], portable[1], {}, bad)


# ---- metrics on hand-built traces ---------------------------------------------------------------------

def _act(aid, typ, job, start, end, **kw):
    return dict(id=aid, type=typ, job_id=job, start=start, end=end, **kw)


NOMINAL = dict(actions=[
    _act('m1', 'MOVE', 'J1', 0, 2, vehicle_id='A1'),
    _act('p1', 'PROCESS', 'J1', 2, 5, machine_id='M1'),
    _act('m2', 'MOVE', 'J1', 5, 7, vehicle_id='A1'),
    _act('e1', 'EMPTY_MOVE', None, 7, 8, vehicle_id='A1'),
    _act('s1', 'D_sink', 'J1', 7, 8),
])


def _trace(actions):
    """START/END events in the given order; each action lasts as in its (start, end)."""
    events = []
    for a in actions:
        events.append(dict(type='START', timestamp=a['start'], action=a))
        events.append(dict(type='END', timestamp=a['end'], action=a))
    return dict(status='FEASIBLE', actual_trace=dict(events=events), replans=[1, 2])


def test_metrics_count_machine_and_vehicle_change_by_physical_key():
    actual = [_act('policy/1', 'MOVE', 'J1', 0, 2, vehicle_id='A1'),
              _act('policy/2', 'PROCESS', 'J1', 2, 6, machine_id='M2'),
              _act('policy/3', 'MOVE', 'J1', 6, 8, vehicle_id='A2'),
              _act('policy/4', 'EMPTY_MOVE', None, 8, 9, vehicle_id='A3'),
              _act('policy/5', 'D_sink', 'J1', 8, 10)]
    m = strategy_metrics('S1', _trace(actual), NOMINAL)
    assert m['stability']['vs_nominal'] == dict(machine_changes=1, vehicle_changes=1, unmatched_nominal=0, unmatched_actual=0)
    assert m['completion_delay'] == dict(per_job={'J1': 2}, sum=2, max=2) and m['makespan'] == 10
    assert m['reconciliations'] == 2 and m['stability']['replanifications'] is None


def test_metrics_ids_differ_but_physical_keys_match():
    actual = [dict(a, id=f'policy/{i}') for i, a in enumerate(NOMINAL['actions'])]
    m = strategy_metrics('S1', _trace(actual), NOMINAL)
    assert m['stability']['vs_nominal'] == ZERO_VS
    assert m['completion_delay'] == dict(per_job={'J1': 0}, sum=0, max=0)


def test_metrics_incomplete_run_is_none_not_zero():
    partial = dict(_trace(NOMINAL['actions'][:2]), status='DEADLOCK')
    m = strategy_metrics('S0', partial, NOMINAL)
    assert m['status'] == 'DEADLOCK'
    assert m['completion_delay'] == dict(per_job={'J1': None}, sum=None, max=None) and m['makespan'] is None
    assert m['stability']['vs_nominal'] == dict(machine_changes=0, vehicle_changes=0, unmatched_nominal=2, unmatched_actual=0)
    assert m['stability']['replanifications'] == 0
