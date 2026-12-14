"""P13-T09c (D-04, amendments P13-T09, P13-T09b and P13-T09c).

S0/S2: when the right-shift stops with no possible start, nothing in progress and no future event, the
production builds an ``order_wait`` certificate over the NOMINAL plan and publishes DEADLOCK only if the
independent checker ``verify_order_deadlock`` accepts it on the receipt's own checkpoint; otherwise the
previous honest UNKNOWN stays. S3 (P13-T09d) certifies its own stop on its current plan. S1: deterministic ``work_budget`` in work units
(``S1_WORK_BUDGET``); the wall clock (``max_seconds``) decides nothing.
"""
import json
from copy import deepcopy
from pathlib import Path

import pytest
import fms.validation.order_deadlock as order_deadlock
from fms.cli import main, load_instance
from fms.orchestration.snapshot import build_snapshot
from fms.simulation import strategies
from fms.simulation.controller import run as controller_run
from fms.simulation.strategies import S1_WORK_BUDGET, run_strategy
from fms.validation.order_deadlock import verify_order_deadlock
from fms.validation.perturbations import verify_hold
from fms.validation.spacetime import digest, plan_digest

ROOT = Path(__file__).resolve().parents[2]
UNI = lambda a, b: dict(distribution='uniform', minimum=a, maximum=b)
DELAY_LOW = dict(process=UNI(0, 2), handling=UNI(0, 1), transport=UNI(0, 1), seed=0, realization_key='job_sequence')


def _solve(factory, rel):
    out = factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


@pytest.fixture(scope='module')
def cell(tmp_path_factory):
    return _solve(tmp_path_factory, 'instances/demo/cell_d05.yaml')


@pytest.fixture(scope='module')
def portable(tmp_path_factory):
    return _solve(tmp_path_factory, 'instances/perturbations/portable_cell_d05.json')


@pytest.fixture(scope='module')
def snap():
    return build_snapshot()


def _json(x):
    return json.loads(json.dumps(x))


@pytest.fixture(scope='module')
def stops(cell):
    instance, plan = cell
    return {st: _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), st)) for st in ('S0', 'S2')}


@pytest.mark.parametrize('strategy', ['S0', 'S2'])
def test_dock_cycle_is_a_deadlock_accepted_by_verify_order_deadlock(cell, stops, strategy):
    instance, plan = cell
    r = stops[strategy]
    cert = r['certificate']
    assert r['status'] == r['actual_trace']['status'] == 'DEADLOCK' and not r['executable']
    assert cert['kind'] == 'order_wait' and cert['schema_version'] == 1 and cert['strategy'] == strategy
    # The certificate carries the NOMINAL plan (also for S2, which only retimes).
    assert cert['plan_digest'] == plan_digest(plan) == plan_digest(cert['plan'])
    assert strategy in cert['scope'] and cert['active'] == []
    assert verify_order_deadlock(instance, cert, r['checkpoint']) == dict(valid=True, diagnostics=[])
    assert r['safe_stop_report']['valid'] is True and verify_hold(instance, r['checkpoint'])['valid'] is True
    assert all(d.startswith('DEADLOCK: ') and 'INFEASIBLE' not in d.upper() for d in r['diagnostics'])
    assert r['custody_certificate']['status'] != 'DEADLOCK'
    # Removing any single witness list breaks the certificate.
    bad = deepcopy(cert)
    bad['witnesses'][cert['pending'][0]] = []
    assert verify_order_deadlock(instance, bad, r['checkpoint'])['valid'] is False


def test_order_wait_certificate_is_deterministic(cell, stops):
    instance, plan = cell
    again = _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S0'))
    assert digest(again['certificate']) == digest(stops['S0']['certificate'])
    assert again['actual_trace'] == stops['S0']['actual_trace']


def test_rejected_certificate_keeps_the_honest_unknown(cell, stops, monkeypatch):
    """DEADLOCK is never published without the checker's acceptance; execution itself is unchanged."""
    instance, plan = cell
    calls = []

    def reject(instance, certificate, checkpoint):
        calls.append(certificate['strategy'])
        bad = deepcopy(certificate)
        bad['witnesses'][bad['pending'][0]] = []
        return order_deadlock._verify_order_deadlock(instance, bad, checkpoint)
    monkeypatch.setattr(order_deadlock, 'verify_order_deadlock', reject)
    for strategy in ('S0', 'S2'):
        r = _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), strategy))
        assert r['status'] == r['actual_trace']['status'] == 'UNKNOWN'
        assert r['certificate'].get('kind') != 'order_wait' and r['certificate']['status'] != 'DEADLOCK'
        assert 'custody_certificate' not in r and r['safe_stop_report']['valid'] is True
        assert r['actual_trace']['events'] == stops[strategy]['actual_trace']['events']
    assert calls == ['S0', 'S2']


def test_s3_stop_is_complete_with_its_own_certificate(cell):
    """P13-T09d replaces the UNKNOWN of S3: FEASIBLE accepted by verify_execution, or DEADLOCK with an S3
    order_wait certificate on the current plan accepted by verify_order_deadlock (never labelled S0/S2)."""
    from fms.validation.perturbations import verify_execution
    instance, plan = cell
    r = _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S3'))
    assert r['status'] in ('FEASIBLE', 'DEADLOCK')
    if r['status'] == 'FEASIBLE':
        assert r['executable'] and verify_execution(instance, r['bundle'])['executable'] is True
        return
    cert = r['certificate']
    adopted = [x for x in r['replans'] if x['adopted']]
    assert cert['kind'] == 'order_wait' and cert['strategy'] == 'S3' and 'S3' in cert['scope']
    assert cert['plan_digest'] == plan_digest(cert['plan']) == (adopted[-1]['plan_digest'] if adopted else plan_digest(plan))
    assert verify_order_deadlock(instance, cert, r['checkpoint']) == dict(valid=True, diagnostics=[])
    assert any(x.get('trigger') == 'STALL' for x in r['replans'])


def _budget(r, limit):
    b = r['budget']
    assert b['type'] == 'deterministic' and b['unit'] == 'work_units' and b['limit'] == limit
    assert type(b['used']) is int and 0 < b['used'] <= limit
    return b['used']


def test_s1_wall_clock_decides_nothing(portable, snap):
    instance, plan = portable
    assert S1_WORK_BUDGET == 20_000_000
    runs = [run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S1', max_seconds=0.0, code_snapshot=snap)
            for _ in range(2)]
    assert all(r['status'] == 'FEASIBLE' and r['executable'] for r in runs)
    assert _budget(runs[0], S1_WORK_BUDGET) == _budget(runs[1], S1_WORK_BUDGET)
    assert runs[0]['actual_trace']['events'] == runs[1]['actual_trace']['events']


def test_s1_exhausted_work_budget_is_timeout_and_repeatable(cell, snap):
    """Two runs in one process (no graph cache across runs) stop at the same point, never over the limit.

    P13-T10b: with the GOAL_HELD shortcut this run stops certified in about 2 001 units, so a budget well
    below that (1 000) keeps testing an exhausted budget."""
    instance, plan = cell
    runs = [_json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S1', max_seconds=0.0,
                               work_budget=1_000, code_snapshot=snap)) for _ in range(2)]
    assert all(r['status'] == 'TIMEOUT' and 'certificate' not in r for r in runs)
    assert _budget(runs[0], 1_000) == _budget(runs[1], 1_000)
    assert runs[0]['actual_trace'] == runs[1]['actual_trace']
    assert verify_hold(instance, runs[0]['checkpoint'])['valid'] is True


def test_s1_default_budget_and_invalid_budget(portable, snap, monkeypatch):
    instance, plan = portable
    seen = {}

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return controller_run(*args, **kwargs)
    monkeypatch.setattr('fms.simulation.controller.run', spy)
    strategies.run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S1', code_snapshot=snap)
    assert seen['work_budget'] == S1_WORK_BUDGET
    with pytest.raises(ValueError, match='work_budget'):
        controller_run(instance, deepcopy(DELAY_LOW), work_budget=0, code_snapshot=snap)


def test_dispatch_without_work_budget_keeps_wall_budget(portable, snap):
    """Callers outside run_strategy (simulate --replan) keep the existing wall-clock budget record."""
    instance, _ = portable
    r = controller_run(instance, deepcopy(DELAY_LOW), max_seconds=60, code_snapshot=snap)
    assert r['status'] == 'FEASIBLE' and r['budget'] == dict(wall_seconds=60, max_events=100000)
