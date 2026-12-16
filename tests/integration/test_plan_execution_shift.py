"""P13-T07d4: D-04 S0, run_plan(..., on_deviation='shift') right-shifts the nominal plan (no replanning)."""
import json
from copy import deepcopy
from pathlib import Path

import pytest
import fms.validation.perturbations as validation_perturbations
from fms.cli import main, load_instance
from fms.simulation import plan_execution
from fms.simulation.plan_execution import plan_actions, run_plan
from fms.validation.order_deadlock import verify_order_deadlock
from fms.validation.perturbations import verify_execution

ROOT = Path(__file__).resolve().parents[2]
MOVES = {'MOVE', 'EMPTY_MOVE'}
PROCESS = dict(seed=17, process=dict(distribution='uniform', minimum=1, maximum=3))
HANDLING = dict(seed=1, handling=dict(distribution='uniform', minimum=1, maximum=2))
TRANSPORT = dict(seed=3, transport=dict(distribution='uniform', minimum=1, maximum=4))
# P14-T00g5h (D-05): on cell_d05 a process delay makes the default-mode drain unsafe (P14-T00g5f-NF1);
# a one-tick handling delay is the safe deviation case there (measured in P14-T00g5f and P14-T00g5h).
DEFAULT_MODE = dict(seed=17, handling=dict(distribution='uniform', minimum=1, maximum=1))
ALL3 = dict(seed=1, realization_key='job_sequence', process=dict(distribution='uniform', minimum=0, maximum=3),
            handling=dict(distribution='uniform', minimum=0, maximum=2),
            transport=dict(distribution='uniform', minimum=0, maximum=3))


def _solve(factory, rel):
    out = factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


@pytest.fixture(scope='module')
def cell(tmp_path_factory):
    """Canonical cell.yaml plan: its nominal dock order contains a cycle with a strict edge."""
    return _solve(tmp_path_factory, 'instances/demo/cell_d05.yaml')


@pytest.fixture(scope='module')
def two(tmp_path_factory):
    """Two-AMR plan without a dock-precedence cycle."""
    return _solve(tmp_path_factory, 'instances/tiny/parallel_two_jobs_d05.json')


def _by_id(plan):
    return {a['id']: a for a in plan_actions(plan)}


def _order_violations(nominal_plan, terminal_plan):
    """Semantics (10). (O1): every pair of actions sharing a resource and strictly ordered in the nominal
    plan (end(a) <= start(b) and not end(b) <= start(a)) keeps that order without overlap; no tie-break
    by id. (O2): per AMR, non-WAIT vehicle_timeline rows keep the nominal order and are chronological."""
    nominal, term = _by_id(nominal_plan), _by_id(terminal_plan)
    by_resource = {}
    for a in nominal.values():
        for r in a['resources']:
            by_resource.setdefault((r['kind'], r['id']), []).append(a)
    bad = [(res, a['id'], b['id']) for res, rows in by_resource.items() for a in rows for b in rows
           if a['id'] != b['id'] and a['end'] <= b['start'] and not b['end'] <= a['start']
           and not term[a['id']]['end'] <= term[b['id']]['start']]

    def rows(plan):
        out = {}
        for r in plan['vehicle_timeline']:
            out.setdefault(r['vehicle_id'], []).append(r)
        return out
    nom_rows, term_rows = rows(nominal_plan), rows(terminal_plan)
    for v in set(nom_rows) | set(term_rows):
        ids = [[r.get('action_id') or r['id'] for r in rs.get(v, []) if r['type'] != 'WAIT'] for rs in (nom_rows, term_rows)]
        if ids[0] != ids[1]:
            bad.append((v, 'row order'))
        own = term_rows.get(v, [])
        bad += [(v, x['id'], y['id']) for x, y in zip(own, own[1:]) if not x['start'] <= x['end'] <= y['start']]
    return bad


def _check_feasible(instance, plan, receipt):
    """FEASIBLE S0 run: accepted, same actions/assignments/vehicles/routes order, right-shifted, physical."""
    assert receipt['status'] == 'FEASIBLE' and receipt['executable'] and receipt['on_deviation'] == 'shift'
    bundle = receipt['bundle']
    assert verify_execution(instance, bundle)['executable'] is True
    assert bundle['trace']['status'] == 'COMPLETED' and not receipt['safe_stops']
    terminal = bundle['plan']
    assert terminal == receipt['plan'] and terminal['assignments'] == plan['assignments']
    assert terminal['vehicle_sequences'] == plan['vehicle_sequences']
    nominal, term = _by_id(plan), _by_id(terminal)
    assert set(term) == set(nominal)
    for aid, a in term.items():
        n = nominal[aid]
        assert (a['type'], a['resources'], a.get('vehicle_id')) == (n['type'], n['resources'], n.get('vehicle_id'))
        assert a['start'] >= n['start']  # right-shift: never earlier than planned
    assert _order_violations(plan, terminal) == []
    events = bundle['trace']['events']
    starts = {e['action']['id']: e['timestamp'] for e in events if e['type'] == 'START'}
    ends = {e['action']['id']: e['timestamp'] for e in events if e['type'] == 'END'}
    assert all((starts[i], ends[i]) == (a['start'], a['end']) for i, a in term.items())
    return nominal, term


def _honest_stop(receipt, instance=None):
    """Honest stop: DEADLOCK with an order_wait certificate accepted by verify_order_deadlock (P13-T09c), or
    the custody certificate (DEADLOCK/UNKNOWN of classify_dispatch_wait); always a valid verify_hold."""
    assert receipt['status'] in {'DEADLOCK', 'UNKNOWN'} and not receipt['executable'] and 'bundle' not in receipt
    assert receipt['safe_stop_report']['valid'] is True
    assert receipt['actual_trace']['status'] == receipt['status']
    certificate = receipt['certificate']
    if certificate.get('kind') == 'order_wait':
        assert receipt['status'] == 'DEADLOCK' and instance is not None
        assert verify_order_deadlock(instance, certificate, receipt['checkpoint'])['valid'] is True
    else:
        assert certificate['status']


def test_unknown_mode_rejected_and_default_mode_unchanged(two, cell):
    instance, plan = two
    with pytest.raises(ValueError, match='on_deviation'):
        run_plan(instance, plan, deepcopy(PROCESS), on_deviation='bogus')
    instance, plan = cell
    receipt = run_plan(instance, plan, deepcopy(DEFAULT_MODE))
    assert receipt['status'] == 'SAFE_STOP' and 'on_deviation' not in receipt


@pytest.mark.parametrize('extra', [dict(fail_action_type='PROCESS'),
                                   dict(job_cancelled=[{'job_id': 'J0', 'at': {'distribution': 'constant', 'minimum': 0, 'maximum': 0}}]),
                                   dict(new_job=[{'job_id': 'N0', 'template_job_id': 'J0',
                                                  'at': {'distribution': 'constant', 'minimum': 3, 'maximum': 3}}])])
def test_replanning_inputs_rejected_in_shift_mode(two, extra):
    instance, plan = two
    with pytest.raises(ValueError):
        run_plan(instance, plan, dict(seed=1, **extra), on_deviation='shift')


@pytest.mark.parametrize('name', ['cell', 'two'])
def test_without_declared_perturbation_the_nominal_plan_is_reproduced(request, name):
    instance, plan = request.getfixturevalue(name)
    receipt = run_plan(instance, plan, dict(seed=5), on_deviation='shift')
    assert receipt['status'] == 'FEASIBLE' and receipt['executable']
    assert receipt['bundle']['plan']['actions'] == plan['actions']
    nominal = _by_id(plan)
    assert all(e['timestamp'] == nominal[e['action']['id']]['start']
               for e in receipt['bundle']['trace']['events'] if e['type'] == 'START')


@pytest.mark.parametrize('config', [PROCESS, HANDLING], ids=['process', 'handling'])
def test_delayed_durations_are_right_shifted_to_completion(two, config):
    instance, plan = two
    nominal, term = _check_feasible(instance, plan, run_plan(instance, plan, deepcopy(config), on_deviation='shift'))
    assert any(term[i]['start'] > nominal[i]['start'] for i in nominal)  # something actually shifted
    assert max(a['end'] for a in term.values()) > max(a['end'] for a in nominal.values())


def test_transport_delay_lengthens_movements_and_zero_duration_row_keeps_physical_order(two):
    instance, plan = two
    nominal, term = _check_feasible(instance, plan, run_plan(instance, plan, deepcopy(TRANSPORT), on_deviation='shift'))
    assert any(a['type'] in MOVES and a['end'] - a['start'] > nominal[i]['end'] - nominal[i]['start']
               for i, a in term.items())
    # Regression of the P13-T07d3 SAFE_STOP_FAILED: an EMPTY_MOVE of nominal duration 0 delayed by transport
    # (minimum 1) is FEASIBLE and ends before the next action of the same AMR that started at its tick.
    zero = [n for n in nominal.values() if n['type'] == 'EMPTY_MOVE' and n['start'] == n['end']]
    assert zero
    for z in zero:
        assert term[z['id']]['end'] - term[z['id']]['start'] >= 1
        tied = [n for n in nominal.values() if n['id'] != z['id'] and n.get('vehicle_id') == z['vehicle_id']
                and n['start'] == z['start'] and n['end'] > n['start']]
        assert tied and all(term[z['id']]['end'] <= term[n['id']]['start'] for n in tied)


def test_job_sequence_realization_with_all_three_delays(two):
    instance, plan = two
    receipt = run_plan(instance, plan, deepcopy(ALL3), on_deviation='shift')
    assert receipt['config']['realization_key'] == 'job_sequence'
    _check_feasible(instance, plan, receipt)


def test_shift_is_deterministic(two):
    instance, plan = two
    first = run_plan(instance, plan, deepcopy(ALL3), on_deviation='shift')
    second = run_plan(instance, deepcopy(plan), deepcopy(ALL3), on_deviation='shift')
    assert first['status'] == second['status'] == 'FEASIBLE'
    assert first['bundle']['plan'] == second['bundle']['plan'] and first['actual_trace'] == second['actual_trace']
    assert first['terminal_plan_hash'] == second['terminal_plan_hash']


def test_canonical_dock_cycle_stops_honestly(cell):
    instance, plan = cell
    receipt = run_plan(instance, plan, deepcopy(PROCESS), on_deviation='shift')
    _honest_stop(receipt, instance)
    nominal = _by_id(plan)
    assert all(e['timestamp'] >= nominal[e['action']['id']]['start']
               for e in receipt['actual_trace']['events'] if e['type'] == 'START')


def test_interlock_is_what_keeps_the_canonical_stop_safe(cell, monkeypatch):
    """Without the interlock (every start admitted) the perturbed canonical plan is no longer an honest,
    certified stop: the Engine rejects a start or the hold is unsafe."""
    instance, plan = cell
    monkeypatch.setattr(plan_execution.NominalOrderInterlock, 'admits', lambda self, run, a, t, batch: True)
    receipt = run_plan(instance, plan, deepcopy(PROCESS), on_deviation='shift')
    assert not (receipt['status'] in {'DEADLOCK', 'UNKNOWN'} and receipt.get('safe_stop_report', {}).get('valid'))


def test_all_actions_executed_but_bundle_rejected_is_invalid(two, monkeypatch):
    instance, plan = two
    monkeypatch.setattr(validation_perturbations, 'verify_execution',
                        lambda instance, bundle: dict(executable=False, diagnostics=[dict(code='FORCED')]))
    receipt = run_plan(instance, plan, deepcopy(PROCESS), on_deviation='shift')
    assert receipt['status'] == 'INVALID' and not receipt['executable'] and not receipt['safe_stops']
    assert 'safe_stop_report' not in receipt and receipt['actual_trace']['status'] == 'INVALID'
