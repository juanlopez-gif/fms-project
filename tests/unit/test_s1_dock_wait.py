"""P13-T10b (D-04, amendment P13-T10): S1 stop certified by a ``dock_wait`` certificate.

* GOAL_HELD: with ``work_budget`` only, a search towards a destination endpoint held to the horizon by another
  stopped AMR is answered "not found" for exactly 1 work unit (``fms.experiments.local.goal_held``).
  Counterexamples where the shortcut must NOT act: a hold that ends before the horizon (M8), an AMR farther
  than the threshold, the vehicle itself, a hold that starts later, a moving segment, no ``work_budget``.
* ``verify_dock_deadlock`` (independent checker): M6 (a blocking AMR moved, its dock free), M7 (an action in
  progress, a future event) must be rejected.
* completeness.run_verdict: explicit dispatch by kind; M5 (a dock_wait counted without re-running the
  checker) is detected.
"""
import copy
import importlib.util
import json
from pathlib import Path

import pytest
import fms.experiments.local as local
import fms.routing.work_budget as work_clock
import fms.validation.order_deadlock as order_deadlock
from fms.cli import load_instance
from fms.routing.reservations import stationary
from fms.simulation.controller import run as controller_run
from fms.validation.order_deadlock import verify_dock_deadlock
from fms.validation.perturbations import verify_hold
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
UNI = lambda a, b: dict(distribution='uniform', minimum=a, maximum=b)
DELAY_LOW = dict(process=UNI(0, 2), handling=UNI(0, 1), transport=UNI(0, 1), seed=0, realization_key='job_sequence')
SNAP = '0' * 64
_spec = importlib.util.spec_from_file_location('p13_completeness_t10b', ROOT / 'tools/p13_evaluation/completeness.py')
completeness = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(completeness)


@pytest.fixture(scope='module')
def cell():
    return load_instance(ROOT / 'instances/demo/cell.yaml')


def _json(x):
    return json.loads(json.dumps(x))


@pytest.fixture(scope='module')
def stop(cell):
    """S1 on cell delay_low/0 with a small budget, with spies on goal_held, route and the work clock."""
    seen = dict(held=0, charges=[], routed=[])
    real_held, real_route, real_charge = local.goal_held, local.route, work_clock.charge
    flag = []

    def held(*a, **k):
        out = real_held(*a, **k)
        if out:
            seen['held'] += 1
            flag.append(True)
        return out

    def charge(units):
        if flag:
            seen['charges'].append(units)
            flag.clear()
        return real_charge(units)

    def route(instance, vehicle, origin, destination, **k):
        seen['routed'].append((k['start_time'], vehicle.id, destination))
        return real_route(instance, vehicle, origin, destination, **k)
    local.goal_held, local.route, work_clock.charge = held, route, charge
    try:
        r = controller_run(cell, copy.deepcopy(DELAY_LOW), max_seconds=0.0, work_budget=200_000, code_snapshot=SNAP)
    finally:
        local.goal_held, local.route, work_clock.charge = real_held, real_route, real_charge
    return _json(r), seen


# ------------------------------------------------------------------ GOAL_HELD (fms.experiments.local.goal_held)
def _vehicles(cell):
    v, w = cell.vehicles[0], cell.vehicles[1]
    threshold = v.profile.radius + v.profile.margin + w.profile.radius + w.profile.margin
    return v, w, threshold, max(1e-8, cell.spatial_config.tolerance)


def test_goal_held_acts_on_a_hold_to_the_horizon(cell):
    v, w, threshold, tol = _vehicles(cell)
    goal = [5.0, 5.0]
    for gap in (0.0, threshold, threshold + tol / 2):
        hold = stationary(w.id, [5.0 + gap, 5.0], 0.0, 3, cell.horizon)
        assert local.goal_held(cell, v.id, goal, [hold], 7) is True
    # A hold that started earlier and lasts beyond the horizon also counts.
    assert local.goal_held(cell, v.id, goal, [stationary(w.id, goal, 0.0, 0, cell.horizon + 5)], 7) is True


def _hold_ends_before_horizon(goal_held, cell):
    """Counterexample (M8): another AMR on the goal, but its hold ends before the horizon."""
    v, w, _, _ = _vehicles(cell)
    hold = stationary(w.id, [5.0, 5.0], 0.0, 0, cell.horizon - 1)
    assert goal_held(cell, v.id, [5.0, 5.0], [hold], 7) is False


def test_goal_held_does_not_act_when_the_hold_ends_before_the_horizon(cell):
    _hold_ends_before_horizon(local.goal_held, cell)


def test_M8_a_shortcut_ignoring_the_end_of_the_hold_fails_the_counterexample(cell):
    def mutant(instance, vehicle_id, goal, segments, tick):  # "the shortcut ignores the end of the hold"
        return local.goal_held(instance, vehicle_id, goal, [dict(s, end=instance.horizon) for s in segments], tick)
    with pytest.raises(AssertionError):
        _hold_ends_before_horizon(mutant, cell)


def test_goal_held_does_not_act_beyond_the_threshold_own_vehicle_later_or_moving(cell):
    v, w, threshold, tol = _vehicles(cell)
    goal = [5.0, 5.0]
    far = stationary(w.id, [5.0 + threshold + 2 * tol + 1e-6, 5.0], 0.0, 0, cell.horizon)
    assert local.goal_held(cell, v.id, goal, [far], 7) is False
    own = stationary(v.id, goal, 0.0, 0, cell.horizon)
    assert local.goal_held(cell, v.id, goal, [own], 7) is False
    later = stationary(w.id, goal, 0.0, 8, cell.horizon)
    assert local.goal_held(cell, v.id, goal, [later], 7) is False
    moving = dict(stationary(w.id, goal, 0.0, 0, cell.horizon), end_position=[9.0, 9.0])
    assert local.goal_held(cell, v.id, goal, [moving], 7) is False
    assert local.goal_held(cell, v.id, goal, [], 7) is False


def test_goal_held_acts_with_a_charge_of_one_unit_and_never_searches(stop):
    r, seen = stop
    held = [a for a in r['route_attempts'] if a['result']['status'] == 'GOAL_HELD']
    assert held and seen['held'] == len(held) and seen['charges'] == [1] * len(held)
    assert all(a['result']['expanded_states'] == 0 and a['result']['duration'] is None for a in held)
    searched = {(t, vid, dest) for t, vid, dest in seen['routed']}
    for a in held:
        t, vid, _, _, _, kind, ident = a['key']
        assert (t, vid, kind + ':' + ident) not in searched


def test_goal_held_never_acts_without_work_budget(cell, monkeypatch):
    calls = []
    monkeypatch.setattr(local, 'goal_held', lambda *a, **k: calls.append(a) or True)
    r = controller_run(cell, copy.deepcopy(DELAY_LOW), max_seconds=3.0, code_snapshot=SNAP)
    assert calls == []
    assert r['route_attempts'] and all(a['result']['status'] != 'GOAL_HELD' for a in r['route_attempts'])
    assert r['budget'] == dict(wall_seconds=3.0, max_events=100000)


# ------------------------------------------------------------------ the certified stop
def test_s1_cell_small_budget_stops_in_a_dock_wait_deadlock(cell, stop):
    r, _ = stop
    cert, cp = r['certificate'], r['checkpoint']
    assert r['status'] == r['actual_trace']['status'] == 'DEADLOCK' and r['status'] != 'INFEASIBLE'
    assert r['budget']['used'] < 1_000_000
    assert cert['kind'] == 'dock_wait' and cert['schema_version'] == 1 and cert['strategy'] == 'S1'
    assert cert['tick'] == cp['timestamp'] and cert['active'] == []
    assert cert['pending_jobs'] and sorted(cert['closed']) == sorted(cert['pending_jobs'])
    assert 'S1' in cert['scope'] and set(cert['alternatives']) >= {'piece:' + j for j in cert['pending_jobs']}
    assert verify_dock_deadlock(cell, cert, cp) == dict(valid=True, diagnostics=[])
    assert verify_hold(cell, cp)['valid'] is True and r['safe_stop_report']['valid'] is True
    assert completeness.run_verdict(cell, None, r) == (True, 'DEADLOCK: verify_dock_deadlock accepts the saved certificate')


def _codes(result):
    assert result['valid'] is False and result['diagnostics']
    return {d['code'] for d in result['diagnostics']}


def _blocker(cert):
    """A stopped AMR whose pose holds a dock some choice of the certificate is waiting for."""
    return next(b[len('vehicle:'):] for rows in cert['alternatives'].values() for row in rows
                for b in row['blocked_by'] if b.startswith('vehicle:'))


def test_M6_a_moved_blocking_amr_is_rejected(cell, stop, monkeypatch):
    r, _ = stop
    cert, cp = r['certificate'], r['checkpoint']
    w = _blocker(cert)
    moved = copy.deepcopy(cp)
    moved['positions'][w] = [-1000.0, -1000.0]
    # Re-signed: the authentication recomputes the dispatch pose from the paths and rejects it.
    signed = dict(moved)
    signed.pop('digest')
    signed['digest'] = digest(signed)
    assert 'CHECKPOINT_INVALID' in _codes(verify_dock_deadlock(cell, cert, signed))
    # Past the authentication (replay of the genuine prefix), the closure itself opens: its dock is free.
    genuine = order_deadlock._replay
    monkeypatch.setattr(order_deadlock, '_replay', lambda instance, checkpoint: genuine(instance, cp))
    codes = _codes(verify_dock_deadlock(cell, cert, moved))
    assert 'DOCK_WAIT_OPEN' in codes
    assert verify_dock_deadlock(cell, cert, cp)['valid'] is True


def test_M7_an_action_in_progress_is_rejected(cell, stop):
    r, _ = stop
    cert, cp = r['certificate'], r['checkpoint']
    assert 'DOCK_WAIT_ACTIVE' in _codes(verify_dock_deadlock(cell, dict(cert, active=['policy/999999']), cp))
    mid = [c for c in r['checkpoints'] if c['state']['active']]
    assert mid
    c = mid[-1]
    assert 'DOCK_WAIT_ACTIVE' in _codes(verify_dock_deadlock(cell, dict(cert, tick=c['timestamp']), c))


def test_M7_a_future_event_is_rejected(cell, stop, monkeypatch):
    import fms.simulation.perturbations as world
    r, _ = stop
    cert, cp = r['certificate'], r['checkpoint']
    t = cp['timestamp']
    monkeypatch.setattr(world, 'realize_path_blocks', lambda config: [dict(kind='PATH_BLOCKED', start=0, end=t + 1)])
    assert 'DOCK_WAIT_FUTURE_EVENT' in _codes(verify_dock_deadlock(cell, cert, cp))


def test_closed_set_tick_and_malformed_certificates_are_rejected_without_raising(cell, stop):
    r, _ = stop
    cert, cp = r['certificate'], r['checkpoint']
    assert 'DOCK_WAIT_CLOSED_SET_MISMATCH' in _codes(verify_dock_deadlock(cell, dict(cert, closed=cert['closed'][1:]), cp))
    assert 'DOCK_WAIT_CLOSED_SET_MISMATCH' in _codes(verify_dock_deadlock(cell, dict(cert, closed=[], pending_jobs=[]), cp))
    alt = copy.deepcopy(cert['alternatives'])
    alt[sorted(alt)[0]][0]['blocked_by'] = ['piece:nobody']
    assert 'DOCK_WAIT_CLOSED_SET_MISMATCH' in _codes(verify_dock_deadlock(cell, dict(cert, alternatives=alt), cp))
    assert 'CHECKPOINT_INVALID' in _codes(verify_dock_deadlock(cell, dict(cert, tick=cert['tick'] - 1), cp))
    tampered = copy.deepcopy(cp)
    tampered['trace']['events'][-1]['timestamp'] += 1
    assert 'CHECKPOINT_INVALID' in _codes(verify_dock_deadlock(cell, cert, tampered))
    for c, k in ((None, cp), ({}, cp), (dict(cert, kind='order_wait'), cp), (dict(cert, strategy='S3'), cp),
                 (dict(cert, alternatives=None), cp), (cert, {}), (cert, None), (dict(cert, closed=None), cp)):
        assert verify_dock_deadlock(cell, copy.deepcopy(c), copy.deepcopy(k))['valid'] is False


# ------------------------------------------------------------------ completeness.run_verdict
def test_M5_run_verdict_always_runs_verify_dock_deadlock_again(cell, stop, monkeypatch):
    r, _ = stop
    calls = []

    def refuse(instance, certificate, checkpoint):
        calls.append(certificate['kind'])
        return dict(valid=False, diagnostics=[dict(code='REFUSED', detail='test')])
    monkeypatch.setattr(order_deadlock, 'verify_dock_deadlock', refuse)
    complete, reason = completeness.run_verdict(cell, dict(status='DEADLOCK'), r)
    assert complete is False and calls == ['dock_wait'] and 'verify_dock_deadlock' in reason


def test_run_verdict_dispatches_by_kind_and_rejects_unknown_kinds(cell, stop, monkeypatch):
    r, _ = stop
    for kind in ('dock_wait_v0', 'custody', None, ['dock_wait']):
        complete, reason = completeness.run_verdict(cell, None, dict(r, certificate=dict(r['certificate'], kind=kind)))
        assert complete is False and 'unknown certificate kind' in reason
    seen = []
    for name in ('verify_order_deadlock', 'verify_custody_deadlock', 'verify_dock_deadlock'):
        monkeypatch.setattr(order_deadlock, name, lambda i, c, k, name=name: seen.append(name) or dict(valid=True, diagnostics=[]))
    custody = {k: v for k, v in r['certificate'].items() if k != 'kind'}
    for cert in (dict(r['certificate'], kind='order_wait'), custody, r['certificate']):
        assert completeness.run_verdict(cell, None, dict(r, certificate=cert))[0] is True
    assert seen == ['verify_order_deadlock', 'verify_custody_deadlock', 'verify_dock_deadlock']
    assert completeness.run_verdict(cell, None, dict(r, status='TIMEOUT'))[0] is False
    assert completeness.run_verdict(cell, None, dict(r, status='UNKNOWN'))[0] is False


def _exhausted(instance, vehicle, origin, destination, **k):
    return dict(status='BUDGET_EXHAUSTED', segments=[], duration=None, executable=False, diagnostics=['test'],
                expanded_states=0, reservation_conflicts=0)


def test_only_searches_of_the_stop_tick_decide_a_timeout(cell, stop, monkeypatch):
    """P13-T10a-NF2: an exhausted search of an earlier tick no longer turns the certified stop into TIMEOUT;
    an exhausted search of the stop tick still does."""
    r0, _ = stop
    t_stop = r0['checkpoint']['timestamp']
    real, calls = local.route, []

    def first_exhausted(instance, vehicle, origin, destination, **k):
        calls.append(k['start_time'])
        return _exhausted(instance, vehicle, origin, destination) if len(calls) == 1 else real(instance, vehicle, origin, destination, **k)
    monkeypatch.setattr(local, 'route', first_exhausted)
    r = _json(controller_run(cell, copy.deepcopy(DELAY_LOW), max_seconds=0.0, work_budget=200_000, code_snapshot=SNAP))
    early = [a['key'] for a in r['route_attempts'] if a['result']['status'] == 'BUDGET_EXHAUSTED']
    assert early and all(key[0] < r['checkpoint']['timestamp'] for key in early)
    assert r['status'] == 'DEADLOCK' and r['certificate']['kind'] == 'dock_wait'

    real_held = local.goal_held
    monkeypatch.setattr(local, 'goal_held', lambda instance, vid, goal, segs, tick: tick < t_stop and real_held(instance, vid, goal, segs, tick))
    monkeypatch.setattr(local, 'route', lambda instance, vehicle, origin, destination, **k: (
        _exhausted(instance, vehicle, origin, destination) if k['start_time'] >= t_stop else real(instance, vehicle, origin, destination, **k)))
    r = _json(controller_run(cell, copy.deepcopy(DELAY_LOW), max_seconds=0.0, work_budget=200_000, code_snapshot=SNAP))
    assert r['checkpoint']['timestamp'] == t_stop and r['status'] == 'TIMEOUT' and 'certificate' not in r
    assert r['actual_trace']['events'] == r0['actual_trace']['events']
