"""P13-T09d (D-04, amendment P13-T09, decision S3; amendment P13-T09d): S3 STALL trigger.

At the S0 stop (no start, nothing running, no future event) S3 tries a deterministic detour of an empty AMR of
the closed set to a free parking, retimes it with ``solve_residual`` and adopts it only if the checker
``verify_order_deadlock`` does not close the wait derived from the adopted plan; at most
``MAX_STALL_REOPTIMIZATIONS`` STALL records per run and one per tick. Otherwise the run ends in the S0 stop and
publishes DEADLOCK (strategy S3, certificate on the CURRENT plan) only if ``verify_order_deadlock`` accepts it.
"""
import json
from copy import deepcopy
from pathlib import Path

import pytest
import fms.simulation.reoptimization as reoptimization
import fms.validation.order_deadlock as order_deadlock
from fms.cli import main, load_instance
from fms.simulation.plan_execution import plan_actions
from fms.simulation.strategies import run_strategy
from fms.validation.order_deadlock import verify_order_deadlock
from fms.validation.perturbations import verify_execution, verify_hold
from fms.validation.spacetime import digest, plan_digest

ROOT = Path(__file__).resolve().parents[2]
UNI = lambda a, b: dict(distribution='uniform', minimum=a, maximum=b)
DELAY_LOW = dict(process=UNI(0, 2), handling=UNI(0, 1), transport=UNI(0, 1), seed=0, realization_key='job_sequence')


def _solve(factory, rel):
    out = factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


def _json(x):
    return json.loads(json.dumps(x))


def _stalls(r):
    return [x for x in r['replans'] if x.get('trigger') == 'STALL']


@pytest.fixture(scope='module')
def cell(tmp_path_factory):
    return _solve(tmp_path_factory, 'instances/demo/cell_d05.yaml')


@pytest.fixture(scope='module')
def s3(cell):
    instance, plan = cell
    return [_json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S3')) for _ in range(2)]


def _moving_points(plan, key):
    return [(s['start_position'], s['end_position']) for s in plan['trajectories']
            if s.get('action_id') == key and s['start_position'] != s['end_position']]


def _check_stop(instance, plan, r):
    """FEASIBLE accepted by verify_execution, or DEADLOCK S3 accepted by verify_order_deadlock on the current plan."""
    adopted = [x for x in r['replans'] if x['adopted']]
    anchor = adopted[-1]['plan_digest'] if adopted else plan_digest(plan)
    if r['status'] == 'FEASIBLE':
        assert r['executable'] and verify_execution(instance, r['bundle'])['executable'] is True
        return r['plan']
    assert r['status'] == r['actual_trace']['status'] == 'DEADLOCK'
    cert = r['certificate']
    assert cert['kind'] == 'order_wait' and cert['strategy'] == 'S3' and 'S3' in cert['scope']
    assert cert['plan_digest'] == plan_digest(cert['plan']) == anchor
    assert verify_order_deadlock(instance, cert, r['checkpoint']) == dict(valid=True, diagnostics=[])
    assert r['safe_stop_report']['valid'] is True and verify_hold(instance, r['checkpoint'])['valid'] is True
    assert all('INFEASIBLE' not in d.upper() for d in r['diagnostics'])
    bad = deepcopy(cert)
    bad['witnesses'][cert['pending'][0]] = []
    assert verify_order_deadlock(instance, bad, r['checkpoint'])['valid'] is False
    return cert['plan']


def test_cell_delay_low_stall_ends_complete(cell, s3):
    instance, plan = cell
    r = s3[0]
    final = _check_stop(instance, plan, r)
    stalls = _stalls(r)
    assert 1 <= len(stalls) <= reoptimization.MAX_STALL_REOPTIMIZATIONS == 5
    assert len({x['tick'] for x in stalls}) == len(stalls)
    for x in stalls:
        assert x['strategy'] == 'S3' and x['triggers'] == ['STALL'] and isinstance(x['status'], str)
        assert isinstance(x['adopted'], bool) and x['reason']
        if x['adopted']:
            assert x['status'] in ('OPTIMAL', 'FEASIBLE') and len(x['plan_digest']) == 64
            assert x['closed_wait_check']['valid'] is False
            assert set(x['closed_wait_check']['codes']) <= {'ORDER_WAIT_UNCOVERED', 'ORDER_WAIT_FUTURE_EVENT'}
            d = x['detour']
            assert set(d['rows']) <= set(x['changes']) and d['vehicle'] in d['closed_vehicles']
    # Assignment kept: same actions, resources, AMR and machine; loaded moves keep their route.
    key = lambda a: (a.get('vehicle_id'), a.get('machine_id'), sorted((x['kind'], x['id']) for x in a['resources']))
    nominal = {a['id']: a for a in plan['actions']}
    after = {a['id']: a for a in final['actions']}
    assert set(after) == set(nominal) and all(key(nominal[i]) == key(after[i]) for i in nominal)
    for i, a in nominal.items():
        if a['type'] == 'MOVE':
            assert _moving_points(final, i) == _moving_points(plan, i)


def test_detour_is_an_empty_amr_only(cell, s3):
    """INV-010: the detoured AMR carries nothing; the two rows are unloaded EMPTY_MOVEs via the parking."""
    instance, plan = cell
    r = s3[0]
    adopted = [x for x in _stalls(r) if x['adopted']]
    assert adopted
    for x in adopted:
        d = x['detour']
        t = x['tick']
        starts = [ev for ev in r['actual_trace']['events'] if ev['type'] == 'START' and ev['timestamp'] <= t]
        loads = [ev['action'] for ev in starts if ev['action'].get('vehicle_id') == d['vehicle']]
        last = sorted(loads, key=lambda a: (a['start'], a['end'], a['id']))[-1]
        assert last['type'] in ('D', 'D_sink', 'EMPTY_MOVE')
        rows = {a['id']: a for a in plan_actions(r['certificate']['plan'] if r['status'] == 'DEADLOCK' else r['plan'])}
        park, back = d['rows']
        if park in rows:
            assert rows[park]['type'] == rows[back]['type'] == 'EMPTY_MOVE'
            assert not rows[park]['loaded'] and rows[park]['destination'] == dict(kind='parking', id=d['parking'])
            assert rows[back]['origin'] == dict(kind='parking', id=d['parking']) and d['row'] not in rows


def test_two_runs_are_identical(s3):
    a, b = s3
    view = lambda r: dict(status=r['status'], certificate=r.get('certificate'), replans=r['replans'],
                          events=r['actual_trace']['events'])
    assert digest(view(a)) == digest(view(b))


def test_stall_quota_is_respected(cell, monkeypatch):
    """With the quota at 0 no STALL record is written and the run ends in the S0 stop, certified on the current
    plan (the last adopted DEVIATION residual)."""
    instance, plan = cell
    monkeypatch.setattr(reoptimization, 'MAX_STALL_REOPTIMIZATIONS', 0)
    r = _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S3'))
    assert _stalls(r) == []
    assert r['status'] in ('DEADLOCK', 'UNKNOWN')
    if r['status'] == 'DEADLOCK':
        _check_stop(instance, plan, r)
    monkeypatch.setattr(reoptimization, 'MAX_STALL_REOPTIMIZATIONS', 1)
    r = _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S3'))
    assert len(_stalls(r)) == 1
    assert r['status'] in ('FEASIBLE', 'DEADLOCK', 'UNKNOWN')
    if r['status'] != 'UNKNOWN':
        _check_stop(instance, plan, r)


def test_rejecting_checker_leaves_unknown(cell, monkeypatch):
    """DEADLOCK is never published without the acceptance of verify_order_deadlock."""
    instance, plan = cell

    def reject(instance, certificate, checkpoint):
        bad = deepcopy(certificate)
        bad['witnesses'][bad['pending'][0]] = []
        return order_deadlock._verify_order_deadlock(instance, bad, checkpoint)
    monkeypatch.setattr(order_deadlock, 'verify_order_deadlock', reject)
    r = _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S3'))
    assert r['status'] == r['actual_trace']['status'] == 'UNKNOWN'
    assert (r.get('certificate') or {}).get('kind') != 'order_wait' and 'custody_certificate' not in r
    assert r['safe_stop_report']['valid'] is True


def test_no_stall_without_a_stop(cell):
    """Without perturbation S3 completes the nominal plan: no STALL record, FEASIBLE."""
    instance, plan = cell
    r = _json(run_strategy(instance, deepcopy(plan), {}, 'S3'))
    assert r['status'] == 'FEASIBLE' and r['executable'] and _stalls(r) == []


def test_portable_cell_does_not_stall(tmp_path_factory):
    instance, plan = _solve(tmp_path_factory, 'instances/perturbations/portable_cell_d05.json')
    r = _json(run_strategy(instance, deepcopy(plan), deepcopy(DELAY_LOW), 'S3'))
    assert r['status'] == 'FEASIBLE' and _stalls(r) == []
