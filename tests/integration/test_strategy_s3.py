"""P13-T07h: D-04 S3 (residual CP-SAT reoptimization) through run_strategy(..., 'S3') and run_reoptimization."""
import json
from copy import deepcopy
from pathlib import Path

import pytest
from fms.cli import main, load_instance
from fms.scheduling.residual import solve_residual
from fms.simulation.plan_execution import plan_actions
from fms.simulation.reoptimization import MAX_REOPTIMIZATIONS, run_reoptimization
from fms.simulation.strategies import run_strategy, strategy_metrics
from fms.validation.perturbations import verify_execution
from fms.validation.spacetime import plan_digest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope='module')
def two(tmp_path_factory):
    rel = 'instances/tiny/parallel_two_jobs_d05.json'
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


def _delays(seed, maximum=3):
    return dict(seed=seed, realization_key='job_sequence', process=dict(distribution='uniform', minimum=0, maximum=maximum))


def _se(receipt):
    return [(ev['type'], ev['timestamp'], ev['action']['id']) for ev in receipt['actual_trace']['events']
            if ev['type'] in ('START', 'END')]


def _not_in_bundle(receipt):
    for where in ('bundle', 'checkpoint'):
        assert not any(x.get('strategy') == 'S3' for x in (receipt.get(where) or {}).get('replans', []))


def _replay(case, receipt, max_deterministic_time=10.0):
    """Repeat every solver call with the causal prefix of its record; rebuild the current plan."""
    instance, plan = case
    events = receipt['actual_trace']['events']
    current = deepcopy(plan)
    for rec in receipt['replans']:
        assert rec['strategy'] == 'S3' and rec['triggers']
        prefix = events[:rec['prefix_events']]
        assert all(ev['timestamp'] <= rec['tick'] for ev in prefix)
        assert rec['started'] == sorted({ev['action']['id'] for ev in prefix if ev['type'] == 'START'})
        if rec['status'] == 'SKIPPED':
            assert not rec['adopted'] and rec['changes'] == {}
            continue
        out = solve_residual(instance, current, [ev for ev in prefix if ev['type'] in ('START', 'END')], rec['tick'],
                             max_deterministic_time=max_deterministic_time, seed=0)
        assert rec['status'] == out['status'] and rec['budget'] == out['budget'] and rec['scope']
        assert rec['plan_digest'] == (plan_digest(out['plan']) if out['plan'] is not None else None)
        assert rec['adopted'] == (rec['status'] in ('OPTIMAL', 'FEASIBLE'))
        if rec['adopted']:
            old = {a['id']: a for a in plan_actions(current)}; new = {a['id']: a for a in plan_actions(out['plan'])}
            assert rec['changes'] == {i: {'from': [a['start'], a['end']], 'to': [new[i]['start'], new[i]['end']]}
                                      for i, a in old.items() if i not in rec['started']
                                      and (a['start'], a['end']) != (new[i]['start'], new[i]['end'])}
            current = deepcopy(out['plan'])
        else:
            assert rec['changes'] == {}
    return current


def test_process_delay_adopted_and_feasible(two):
    instance, plan = two
    r = run_strategy(instance, plan, _delays(2), 'S3')
    assert r['status'] == 'FEASIBLE' and verify_execution(instance, r['bundle'])['executable']
    adopted = [x for x in r['replans'] if x['adopted'] and x['changes']]
    assert adopted and all(x['status'] in ('OPTIMAL', 'FEASIBLE') for x in adopted)
    _replay(two, r)
    _not_in_bundle(r)
    terminal = {a['id']: a for a in r['plan']['actions']}
    for a in plan['actions']:
        b = terminal[a['id']]
        assert (a.get('machine_id'), a.get('vehicle_id'), a['resources']) == (b.get('machine_id'), b.get('vehicle_id'), b['resources'])
    assert r['plan']['metadata']['execution']['strategy'] == 'S3_residual_reoptimization'
    m = r['strategy_metrics']; stab = m['stability']
    assert m['strategy'] == 'S3' and m['reconciliations'] == len(r['replans'])
    assert stab['replanifications'] == len(adopted) and stab['machine_changes'] == stab['vehicle_changes'] == 0
    assert stab['start_changes'] == sum(len(x['changes']) for x in adopted)
    assert stab['abs_start_shift'] == sum(abs(c['to'][0] - c['from'][0]) for x in adopted for c in x['changes'].values())


@pytest.mark.parametrize('cfg', [{}, dict(seed=0, realization_key='job_sequence')])
def test_without_perturbation_s3_equals_s0(two, cfg):
    s3 = run_strategy(two[0], two[1], deepcopy(cfg), 'S3')
    s0 = run_strategy(two[0], two[1], deepcopy(cfg), 'S0')
    assert s3['status'] == s0['status'] == 'FEASIBLE' and s3['replans'] == []
    assert _se(s3) == _se(s0)


def test_deterministic(two):
    a = run_strategy(two[0], two[1], _delays(3), 'S3')
    b = run_strategy(two[0], two[1], _delays(3), 'S3')
    assert _se(a) == _se(b) and a['replans'] == b['replans'] and a['strategy_metrics'] == b['strategy_metrics']


def test_tiny_budget_unknown_not_adopted(two):
    r = run_reoptimization(two[0], two[1], _delays(2), max_deterministic_time=1e-6)
    assert r['replans'] and all(x['status'] == 'UNKNOWN' and not x['adopted'] and x['changes'] == {} for x in r['replans'])
    assert r['status'] in ('FEASIBLE', 'DEADLOCK', 'UNKNOWN')
    _replay(two, r, max_deterministic_time=1e-6)
    _not_in_bundle(r)


def test_overrun_to_horizon_infeasible_and_max_reoptimizations(two):
    instance, plan = two
    capped = run_strategy(instance, plan, _delays(3, instance.horizon), 'S3')
    calls = [x for x in capped['replans'] if x['status'] != 'SKIPPED']
    assert len(calls) == MAX_REOPTIMIZATIONS
    assert any(x['status'] == 'SKIPPED' and x['reason'] == 'MAX_REOPTIMIZATIONS' for x in capped['replans'])
    r = run_reoptimization(instance, plan, _delays(3, instance.horizon), max_reoptimizations=200)
    infeasible = [x for x in r['replans'] if x['status'] == 'INFEASIBLE']
    assert infeasible and all(not x['adopted'] and x['changes'] == {} and x['scope'] for x in infeasible)
    assert r['status'] == 'FEASIBLE' or (r['status'] in ('DEADLOCK', 'UNKNOWN') and r['safe_stop_report']['valid'])
    for receipt in (capped, r):
        _not_in_bundle(receipt)
    m = strategy_metrics('S3', r, plan)
    assert m['reconciliations'] == len(r['replans'])
