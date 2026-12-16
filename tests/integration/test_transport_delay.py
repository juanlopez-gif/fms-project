"""P13-T04b: seeded TRANSPORT_DELAY (category ``transport``) on MOVE / EMPTY_MOVE.

A movement with delay d > 0 is realized by the world as a stationary hold of the vehicle at
its origin pose during [start, start+d], then the nominal route shifted d ticks. The
dispatcher decides with the nominal duration and only learns d by observing the arrival;
the recorded trajectory (paths, checkpoints, trajectories.json) is the realized one.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from fms.domain.schemas import load_instance
from fms.simulation.controller import Controller, run
from fms.simulation.perturbations import PerturbationConfig, draw, duration_delay, realize_movement
from fms.simulation.plan_execution import plan_actions, run_plan
from fms.validation.perturbations import verify_execution, verify_hold
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
PORTABLE = ROOT / 'instances/perturbations/portable_cell_d05.json'
NARROW = ROOT / 'instances/perturbations/narrow_access_d05.json'
CELL = ROOT / 'instances/demo/cell_d05.yaml'
# P14-T00g5d (D-05): the two-retained-movements case of test_plan_multi_vehicle_outcome_is_honest only occurs on
# the pre-rule demo; no *_d05 instance reproduces it (measured in P14-T00g5d), so that test stays on cell.yaml
# (KEEP_PRE_RULE, P14-T00j).
CELL_PRE_RULE = ROOT / 'instances/demo/cell.yaml'
SNAPSHOT = '0' * 64
MOVES = {'MOVE', 'EMPTY_MOVE'}


def const(v):
    return {'distribution': 'constant', 'minimum': v, 'maximum': v}


_CACHE = {}


def simulate(cfg, instance=PORTABLE):
    key = (str(instance), json.dumps(cfg, sort_keys=True))
    if key not in _CACHE:
        _CACHE[key] = run(load_instance(instance), cfg, max_seconds=10, code_snapshot=SNAPSHOT)
    return _CACHE[key]


def starts(result):
    return [e['action'] for e in result['actual_trace']['events'] if e['type'] == 'START']


def segments_of(result, action_id):
    return sorted([s for s in result['bundle']['trajectories']['segments'] if s.get('action_id') == action_id],
                  key=lambda s: (s['start'], s['end']))


def assert_executable(result, instance):
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert result['executable'] is True
    assert verify_execution(load_instance(instance), result['bundle'])['executable']


# ---------- schema ----------

def test_dump_without_transport_is_unchanged():
    for cfg in ({}, {'seed': 3, 'process': const(1)}):
        plain = PerturbationConfig.model_validate(cfg)
        zero = PerturbationConfig.model_validate(dict(cfg, transport=const(0)))
        assert 'transport' not in plain.model_dump(mode='json')
        assert zero.model_dump(mode='json') == plain.model_dump(mode='json')
        assert digest(zero) == digest(plain)
    dumped = PerturbationConfig.model_validate({'transport': const(2)}).model_dump(mode='json')
    assert dumped['transport'] == const(2)
    assert PerturbationConfig.model_validate(dumped).transport.minimum == 2


@pytest.mark.parametrize('bad', [
    {'transport': dict(const(1), extra=1)},
    {'transport': {'distribution': 'uniform', 'minimum': 3, 'maximum': 1}},
    {'transport': {'distribution': 'constant', 'minimum': 1, 'maximum': 2}},
    {'transport': {'distribution': 'constant', 'minimum': -1, 'maximum': -1}},
    {'transport_delay': const(1)},
])
def test_bad_transport_is_rejected(bad):
    with pytest.raises(ValidationError):
        PerturbationConfig.model_validate(bad)


def test_uniform_draw_is_deterministic_and_bounded():
    cfg = {'seed': 11, 'transport': {'distribution': 'uniform', 'minimum': 0, 'maximum': 3}}
    values = [duration_delay(cfg, {'id': f'a{i}', 'type': kind}) for i in range(60) for kind in sorted(MOVES)]
    assert values == [duration_delay(cfg, {'id': f'a{i}', 'type': kind}) for i in range(60) for kind in sorted(MOVES)]
    assert set(values) <= {0, 1, 2, 3} and 0 in values and len(set(values)) > 1
    assert values[0] == draw(cfg, 'transport', 'a0')
    # Process and handling draws are untouched by the new category.
    both = {'seed': 11, 'process': const(2), 'handling': const(1), 'transport': const(5)}
    assert duration_delay(both, {'id': 'p', 'type': 'PROCESS'}) == 2
    assert duration_delay(both, {'id': 'h', 'type': 'C'}) == 1


def test_realize_movement_holds_at_origin_then_shifts():
    seg = dict(vehicle_id='V', type='MOVE', start=4, end=7, start_position=[1.0, 2.0], end_position=[4.0, 2.0],
               start_yaw=0.5, end_yaw=0.5, action_id='m', job_id='J', loaded=True)
    action = {'id': 'm', 'type': 'MOVE', 'start': 4, 'end': 7}
    assert realize_movement({}, action, [seg]) == [seg]
    hold, moved = realize_movement({'transport': const(2)}, action, [seg])
    assert (hold['start'], hold['end'], moved['start'], moved['end']) == (4, 6, 6, 9)
    assert hold['start_position'] == hold['end_position'] == seg['start_position']
    assert hold['start_yaw'] == hold['end_yaw'] == seg['start_yaw']
    assert (hold['type'], hold['action_id'], hold['job_id'], hold['loaded'], hold['vehicle_id']) == ('MOVE', 'm', 'J', True, 'V')


# ---------- residual dispatch (one vehicle) ----------

@pytest.mark.parametrize('instance', [PORTABLE, NARROW])
def test_constant_transport_delay_realization(instance):
    d = 3
    base = simulate({'seed': 3}, instance)
    late = simulate({'seed': 3, 'transport': const(d)}, instance)
    assert_executable(base, instance); assert_executable(late, instance)
    base_moves = [a for a in starts(base) if a['type'] in MOVES]
    late_moves = [a for a in starts(late) if a['type'] in MOVES]
    assert base_moves and len(base_moves) == len(late_moves)
    for a, b in zip(base_moves, late_moves):
        assert b['end'] - b['start'] == a['end'] - a['start'] + d
        nominal, realized = segments_of(base, a['id']), segments_of(late, b['id'])
        hold, rest = realized[0], realized[1:]
        assert (hold['start'], hold['end']) == (b['start'], b['start'] + d)
        assert hold['start_position'] == hold['end_position'] == nominal[0]['start_position']
        assert hold['start_yaw'] == hold['end_yaw'] == nominal[0]['start_yaw']
        assert hold['type'] == nominal[0]['type'] and hold['job_id'] == b['job_id']
        shift = b['start'] - a['start']
        assert [(s['start'], s['end'], s['start_position'], s['end_position']) for s in rest] == \
               [(s['start'] + shift + d, s['end'] + shift + d, s['start_position'], s['end_position']) for s in nominal]
        assert rest[-1]['end'] == b['end']
    # The dispatcher does not know the delay before the first movement starts.
    first = late_moves[0]['start']
    assert first == base_moves[0]['start']
    prefix = lambda r: [e for e in r['actual_trace']['events'] if e['timestamp'] < first]
    assert prefix(late) == prefix(base)
    # Serial single-vehicle cell: makespan grows by d per movement.
    assert late['actual_trace']['events'][-1]['timestamp'] == base['actual_trace']['events'][-1]['timestamp'] + d * len(base_moves)


def test_mixed_uniform_delay_with_latency():
    cfg = {'seed': 4, 'transport': {'distribution': 'uniform', 'minimum': 0, 'maximum': 3}, 'observation': const(8)}
    result = simulate(cfg)
    assert_executable(result, PORTABLE)
    for a in (a for a in starts(result) if a['type'] in MOVES):
        assert segments_of(result, a['id'])[-1]['end'] == a['end']
    again = run(load_instance(PORTABLE), cfg, max_seconds=10, code_snapshot=SNAPSHOT)
    assert again['actual_trace'] == result['actual_trace']
    assert again['bundle']['trajectories'] == result['bundle']['trajectories']


def test_latency_hides_delay_until_arrival_is_observed():
    d = 2
    result = simulate({'seed': 3, 'transport': const(d), 'observation': const(8)})
    assert_executable(result, PORTABLE)
    events = result['actual_trace']['events']
    for a in (a for a in starts(result) if a['type'] in MOVES):
        # Next start of the same vehicle waits for the observed (delayed) arrival.
        later = [e for e in events if e['type'] == 'START' and e['timestamp'] >= a['end']
                 and e['action'].get('vehicle_id') == a['vehicle_id']]
        if later:
            assert later[0]['timestamp'] >= a['end'] + 8


def test_cli_accepts_transport(tmp_path):
    cfg = tmp_path / 'transport.json'
    cfg.write_text(json.dumps({'seed': 3, 'transport': const(3)}))
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    out = tmp_path / 'out'
    proc = subprocess.run([sys.executable, '-m', 'fms.cli', '--root', str(ROOT), 'simulate', '--instance', str(PORTABLE),
                           '--perturbations', str(cfg), '--replan', '--out', str(out)],
                          capture_output=True, text=True, env=env, cwd=tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    trajectories = json.loads((out / 'trajectories.json').read_text())
    trace = json.loads((out / 'actual_trace.json').read_text())
    moves = [e['action'] for e in trace['events'] if e['type'] == 'START' and e['action']['type'] in MOVES]
    for a in moves:
        own = sorted([s for s in trajectories['segments'] if s.get('action_id') == a['id']], key=lambda s: s['start'])
        assert own[0]['start_position'] == own[0]['end_position'] and own[0]['end'] - own[0]['start'] == 3


# ---------- EMPTY_MOVE through Controller.execute ----------

def test_empty_move_delay_and_midway_checkpoint():
    instance = load_instance(PORTABLE)
    seg = dict(vehicle_id='AMR0', type='EMPTY_MOVE', start=0.0, end=2.0, start_position=[1.0, 1.0], end_position=[3.0, 1.0],
               start_yaw=1.5707963267948966, end_yaw=1.5707963267948966, loaded=False)
    action = dict(id='empty/0', type='EMPTY_MOVE', job_id=None, origin={'kind': 'dock', 'id': 'source_dock'},
                  destination={'kind': 'dock', 'id': 'dock_M0'}, resources=[{'kind': 'vehicle', 'id': 'AMR0'}],
                  start=0, end=2, operation_id=None, machine_id=None, mission_id=None, vehicle_id='AMR0',
                  origin_dock_id=None, destination_dock_id=None)
    c = Controller(instance, {'seed': 1, 'transport': const(3)}, code_snapshot=SNAPSHOT)
    done = c.execute(action, [seg])
    assert done['end'] == 5
    hold, moved = c.realized_movement
    assert (hold['start'], hold['end'], moved['start'], moved['end']) == (0, 3, 3.0, 5.0)
    assert hold['type'] == 'EMPTY_MOVE' and hold['start_position'] == hold['end_position'] == [1.0, 1.0]
    # The midway checkpoint (t=2) falls inside the hold: the vehicle is still at its origin.
    midway = [cp for cp in c.checkpoints if cp['timestamp'] == 2]
    assert midway, [cp['timestamp'] for cp in c.checkpoints]
    pose = midway[0]['poses']['AMR0']
    assert pose['position'] == [1.0, 1.0]
    assert [(s['start'], s['end']) for s in midway[0]['pending_segments']] == [(0, 3), (3.0, 5.0)]
    assert c.engine.state.vehicles['AMR0']['location'] == {'kind': 'dock', 'id': 'dock_M0'}


# ---------- --plan: deviation, no retiming, honest outcome ----------

def _solve(tmp_path_factory, path):
    from fms.cli import main
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(path), '--out', str(out)]) == 0
    plan_path = out / 'plan.json'
    return load_instance(path), json.loads(plan_path.read_text()), plan_path


@pytest.fixture(scope='module')
def canonical(tmp_path_factory):
    return _solve(tmp_path_factory, CELL)


def _solve_rejected(tmp_path_factory, path):
    """P14-T00j (D-05 blocking): solve on a pre-rule instance publishes no plan (exit 4).

    Returns the instance, a FEASIBLE candidate of the search whose only validation diagnostics are
    ARM_SEPARATION (the cause of the rejection) and that candidate written to a file."""
    from fms.cli import main
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(path), '--out', str(out)]) == 4
    assert not (out / 'plan.json').exists()
    unvalidated = json.loads((out / 'unvalidated_plan.json').read_text())
    assert not unvalidated['validation_report']['executable']
    found = []

    def walk(node):
        if isinstance(node, dict):
            codes = {d.get('code') for d in node.get('diagnostics') or [] if isinstance(d, dict)}
            if isinstance(node.get('candidate'), dict) and codes == {'ARM_SEPARATION'}:
                found.append(node['candidate'])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(unvalidated['metadata'])
    assert found, 'no search candidate rejected only by ARM_SEPARATION'
    plan_path = out / 'arm_separation_candidate.json'
    plan_path.write_text(json.dumps(found[0]))
    return load_instance(path), found[0], plan_path


@pytest.fixture(scope='module')
def canonical_pre_rule(tmp_path_factory):
    return _solve_rejected(tmp_path_factory, CELL_PRE_RULE)


def test_plan_execution_with_transport_delay(canonical, tmp_path):
    instance, plan, plan_path = canonical
    cfg = {'seed': 0, 'transport': const(1)}
    receipt = run_plan(instance, plan, cfg)
    planned = {a['id']: a for a in plan_actions(plan)}
    trace = receipt['actual_trace']
    started = [e['action'] for e in trace['events'] if e['type'] == 'START']
    assert started and all(a['start'] == planned[a['id']]['start'] for a in started)
    assert any(a['type'] in MOVES and a['end'] > planned[a['id']]['end'] for a in started)
    (stop,) = receipt['safe_stops']
    assert stop['reason'].startswith('PLAN_DEVIATION')
    assert all(a['start'] < stop['timestamp'] + 1 for a in started)
    assert not receipt['executable'] and 'bundle' not in receipt
    report = receipt['safe_stop_report']
    assert report == verify_hold(instance, receipt['checkpoint'])
    if report['valid']:
        assert receipt['status'] == 'SAFE_STOP'
    else:
        assert receipt['status'] == trace['status'] == 'SAFE_STOP_FAILED'
        text = json.dumps(report['diagnostics'])
        assert 'ACTION_LINK' not in text and 'ACTION_COVERAGE' not in text
        assert 'COLLISION' in text or 'CAPACITY' in text
    # Pending segments of moving vehicles in the checkpoint are the realized ones.
    for s in receipt['checkpoint']['pending_segments']:
        assert s.get('action_id')
    # CLI: exit 4, PLAN_DEVIATION recorded, no executable bundle published.
    from fms.cli import main
    cfg_path = tmp_path / 'transport.json'; cfg_path.write_text(json.dumps(cfg))
    out = tmp_path / 'p'
    assert main(['simulate', '--instance', str(CELL), '--plan', str(plan_path), '--perturbations', str(cfg_path),
                 '--out', str(out)]) == 4
    assert 'PLAN_DEVIATION' in (out / 'safe_stops.jsonl').read_text()
    assert (out / 'actual_trace.json').exists()
    assert (out / 'checkpoint.json').exists() != (out / 'rejected_checkpoint.json').exists()


FALSE_CAUSES = ('ACTION_LINK', 'ACTION_COVERAGE', 'CONTINUITY')


@pytest.mark.parametrize('seed', range(8))
def test_plan_multi_vehicle_outcome_is_honest(canonical_pre_rule, seed):
    """Several vehicles under --plan on the pre-rule demo: the outcome is honest, i.e. rejected.

    P14-T00j (D-05 blocking): cell.yaml violates arm separation (KEEP_PRE_RULE), so the independent validator
    rejects every plan before execution, whatever the seeded transport delay; no hold is ever published.
    """
    instance, plan, _ = canonical_pre_rule
    with pytest.raises(ValueError, match='plan is not executable.*ARM_SEPARATION'):
        run_plan(instance, plan, {'seed': seed, 'transport': {'distribution': 'uniform', 'minimum': 0, 'maximum': 3}})
