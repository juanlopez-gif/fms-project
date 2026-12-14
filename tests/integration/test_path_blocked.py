"""P13-T04c1: seeded, nonpreemptive PATH_BLOCKED perturbation.

A realized block [start, end) forbids STARTing a MOVE/EMPTY_MOVE whose realized route (straight
segments, transport-delay hold included) passes within ``radius`` of ``center``. Begun movements
continue. The residual dispatcher never reads the blocks: the world refuses the start and reports
an observation at the block end. ``verify_execution`` rejects a bundle that violates a declared block.

portable_cell (seed 3, process 1): policy/2 MOVE (1,1)->(3,1) starts at t=1 (ends 3) and
policy/8 MOVE (3,1)->(5,1) starts at t=10.
"""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from fms.domain.schemas import load_instance
from fms.simulation.controller import Controller, run
from fms.simulation.engine import Violation
from fms.simulation.perturbations import (PerturbationConfig, blocking, draw, realize_path_blocks,
                                          realize_unavailability)
from fms.validation.perturbations import verify_execution
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
PORTABLE = ROOT / 'instances/perturbations/portable_cell_d05.json'
SNAPSHOT = '0' * 64
MOVES = ('MOVE', 'EMPTY_MOVE')


def const(v):
    return {'distribution': 'constant', 'minimum': v, 'maximum': v}


def block(cx, cy, r, s, d):
    return {'center': [cx, cy], 'radius': r, 'start': const(s), 'duration': const(d)}


BASE = {'seed': 3, 'process': const(1)}


def blocked(*blocks, **extra):
    return dict(BASE, path_blocked=list(blocks), **extra)


_CACHE = {}


def simulate(cfg):
    key = json.dumps(cfg, sort_keys=True)
    if key not in _CACHE:
        _CACHE[key] = run(load_instance(PORTABLE), cfg, max_seconds=10, code_snapshot=SNAPSHOT)
    return _CACHE[key]


def move_starts(result):
    return {e['action']['id']: e['timestamp'] for e in result['actual_trace']['events']
            if e['type'] == 'START' and e['action']['type'] in MOVES}


def move_times(result):
    """START ticks of the movements in order (action IDs are re-enumerated after a rejection)."""
    return sorted(move_starts(result).values())


def prefix(result, before):
    return [e for e in result['actual_trace']['events'] if e['timestamp'] < before]


def assert_executable(result):
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert result['executable'] is True
    assert verify_execution(load_instance(PORTABLE), result['bundle'])['executable']


def assert_no_forbidden_start(result, cfg):
    blocks = realize_path_blocks(cfg)
    segments = result['bundle']['plan']['trajectories']
    for aid, t in move_starts(result).items():
        assert not blocking(blocks, t, [s for s in segments if s.get('action_id') == aid]), aid


# ---------- schema and realization ----------

def test_constant_realization_is_exact_and_in_configuration_order():
    cfg = blocked(block(4, 3, 0.5, 7, 2), block(2, 1, 0.25, 1, 5))
    assert realize_path_blocks(cfg) == [
        {'kind': 'PATH_BLOCKED', 'index': 0, 'center': [4.0, 3.0], 'radius': 0.5, 'start': 7, 'end': 9},
        {'kind': 'PATH_BLOCKED', 'index': 1, 'center': [2.0, 1.0], 'radius': 0.25, 'start': 1, 'end': 6}]


def test_uniform_realization_is_reproducible_bounded_and_seeded():
    def cfg(seed):
        return {'seed': seed, 'path_blocked': [
            {'center': [2, 1], 'radius': 0.3, 'start': {'distribution': 'uniform', 'minimum': 0, 'maximum': 50},
             'duration': {'distribution': 'uniform', 'minimum': 1, 'maximum': 20}}]}
    first = [realize_path_blocks(cfg(s)) for s in range(1, 21)]
    assert first == [realize_path_blocks(cfg(s)) for s in range(1, 21)]
    flat = [b for bs in first for b in bs]
    assert all(0 <= b['start'] <= 50 and 1 <= b['end'] - b['start'] <= 20 for b in flat)
    assert len({(b['start'], b['end']) for b in flat}) >= 5


def test_no_blocks_keep_the_historical_dump_and_draws():
    plain = PerturbationConfig.model_validate(dict(BASE, process={'distribution': 'uniform', 'minimum': 0, 'maximum': 9}))
    assert realize_path_blocks(plain) == []
    assert 'path_blocked' not in plain.model_dump(mode='json')
    assert PerturbationConfig.model_validate(dict(plain.model_dump(mode='json'), path_blocked=[])).model_dump(mode='json') \
        == plain.model_dump(mode='json')
    with_block = PerturbationConfig.model_validate(dict(plain.model_dump(mode='json'), path_blocked=[block(2, 1, 0.3, 1, 5)],
                                                         machine_unavailable=[{'resource_id': 'M0', 'start': const(4), 'duration': const(6)}]))
    for i in range(30):
        assert draw(plain, 'process', f'a{i}') == draw(with_block, 'process', f'a{i}')
    assert realize_unavailability(with_block) == [{'kind': 'MACHINE_UNAVAILABLE', 'resource_id': 'M0', 'start': 4, 'end': 10}]


@pytest.mark.parametrize('bad', [
    {'path_blocked': [block(2, 1, 0, 1, 5)]},
    {'path_blocked': [block(2, 1, -1, 1, 5)]},
    {'path_blocked': [block(2, 1, 0.3, 1, 0)]},
    {'path_blocked': [dict(block(2, 1, 0.3, 1, 5), center=[2])]},
    {'path_blocked': [dict(block(2, 1, 0.3, 1, 5), center=[2, 1, 0])]},
    {'path_blocked': [dict(block(2, 1, 0.3, 1, 5), x=1)]},
    {'path_blocked': [{'center': [2, 1], 'radius': 0.3, 'start': const(1)}]},
])
def test_invalid_blocks_are_rejected(bad):
    with pytest.raises(ValidationError):
        PerturbationConfig.model_validate(bad)


@pytest.mark.parametrize('center', [[-0.1, 1], [6.1, 1], [2, -1], [2, 4.5]])
def test_controller_rejects_a_center_outside_the_instance(center):
    with pytest.raises(ValueError, match='PATH_BLOCKED'):
        Controller(load_instance(PORTABLE), blocked(dict(block(0, 0, 0.3, 1, 5), center=center)), code_snapshot=SNAPSHOT)


def test_geometry_is_inclusive_and_uses_every_segment():
    segs = [dict(start_position=[1.0, 1.0], end_position=[3.0, 1.0]), dict(start_position=[3.0, 1.0], end_position=[3.0, 3.0])]
    edge = realize_path_blocks(blocked(block(2, 1.5, 0.5, 0, 4)))
    assert blocking(edge, 0, segs) and blocking(edge, 3, segs)
    assert not blocking(edge, 4, segs)
    second = realize_path_blocks(blocked(block(3.4, 2.5, 0.4, 0, 4)))
    assert blocking(second, 1, segs) and not blocking(second, 1, segs[:1])
    assert not blocking(realize_path_blocks(blocked(block(2, 1.6, 0.5, 0, 4))), 0, segs)


# ---------- world rule ----------

def test_baseline_moves():
    base = simulate(BASE)
    assert_executable(base)
    assert move_starts(base) == {'policy/2': 1, 'policy/8': 10}


@pytest.mark.parametrize('cfg,k,s,e', [
    (blocked(block(2, 1, 0.25, 1, 5)), 0, 1, 6),
    (blocked(block(4, 1, 0.25, 9, 4)), 1, 9, 13),
])
def test_block_is_respected_and_resumes_exactly_at_its_end(cfg, k, s, e):
    base, result = simulate(BASE), simulate(cfg)
    assert_executable(result)
    assert move_times(result)[k] == e
    assert prefix(result, s) == prefix(base, s)
    assert_no_forbidden_start(result, cfg)
    assert result['metrics']['makespan'] > base['metrics']['makespan']


def test_block_is_nonpreemptive_for_a_begun_movement():
    base, cfg = simulate(BASE), blocked(block(2.5, 1, 0.25, 2, 5))
    result = simulate(cfg)
    assert_executable(result)
    assert move_starts(result)['policy/2'] == 1
    assert result['actual_trace'] == base['actual_trace']


@pytest.mark.parametrize('cfg', [blocked(block(4, 3, 0.5, 0, 50)), blocked(block(2, 1, 0.25, 3, 6))])
def test_innocuous_block_leaves_the_trace_identical(cfg):
    base, result = simulate(BASE), simulate(cfg)
    assert_executable(result)
    for field in ('actual_trace', 'commands', 'observations', 'acknowledgements', 'metrics'):
        assert result[field] == base[field], field


def test_observation_latency_never_starts_inside_the_block():
    cfg = blocked(block(2, 1, 0.25, 1, 5), observation=const(8))
    result = simulate(cfg)
    assert_executable(result)
    assert move_times(result)[0] >= 6
    assert_no_forbidden_start(result, cfg)


def test_block_combined_with_transport_delay():
    cfg = blocked(block(1, 1, 0.1, 1, 3), transport=const(2))
    result = simulate(cfg)
    assert_executable(result)
    (aid, t), = [(a, t) for a, t in move_starts(result).items() if t < 10]
    assert t == 4
    assert_no_forbidden_start(result, cfg)
    segs = [s for s in result['bundle']['plan']['trajectories'] if s.get('action_id') == aid]
    hold = min(segs, key=lambda s: s['start'])
    assert hold['start_position'] == hold['end_position'] == [1.0, 1.0] and hold['end'] - hold['start'] == 2


def test_world_rejects_an_empty_move_before_any_adapter_effect():
    instance = load_instance(PORTABLE)
    seg = dict(vehicle_id='AMR0', type='EMPTY_MOVE', start=0.0, end=2.0, start_position=[1.0, 1.0], end_position=[3.0, 1.0],
               start_yaw=1.5707963267948966, end_yaw=1.5707963267948966, loaded=False)
    action = dict(id='empty/0', type='EMPTY_MOVE', job_id=None, origin={'kind': 'dock', 'id': 'source_dock'},
                  destination={'kind': 'dock', 'id': 'dock_M0'}, resources=[{'kind': 'vehicle', 'id': 'AMR0'}],
                  start=0, end=2, operation_id=None, machine_id=None, mission_id=None, vehicle_id='AMR0',
                  origin_dock_id=None, destination_dock_id=None)
    c = Controller(instance, blocked(block(2, 1, 0.25, 0, 3)), code_snapshot=SNAPSHOT)
    before = c.engine.state.export()
    with pytest.raises(Violation) as exc:
        c.execute(action, [seg])
    assert exc.value.diagnostic['code'] == 'PATH_BLOCKED'
    assert c.hardware.commands() == [] and c.engine.state.export() == before and c.engine.trace.events == []


def test_two_runs_are_identical():
    instance, cfg = load_instance(PORTABLE), blocked(block(2, 1, 0.25, 1, 5))
    a, b = (run(instance, cfg, max_seconds=10, code_snapshot=SNAPSHOT) for _ in range(2))
    for field in ('commands', 'observations', 'actual_trace', 'metrics', 'acknowledgements', 'checkpoints'):
        assert a[field] == b[field], field


def test_checkpoints_resume_with_blocks_in_the_configuration():
    instance, result = load_instance(PORTABLE), simulate(blocked(block(2, 1, 0.25, 1, 5)))
    assert result['checkpoints']
    for cp in result['checkpoints']:
        assert cp['config']['path_blocked']
        resumed = run(instance, None, checkpoint=json.loads(json.dumps(cp)), max_seconds=10, code_snapshot=SNAPSHOT)
        assert resumed['status'] == 'FEASIBLE' and resumed['executable'] is True
        assert resumed['actual_trace']['events'] == result['actual_trace']['events']


# ---------- independent validator enforces declared blocks ----------

def reforge(bundle, cfg):
    b = copy.deepcopy(bundle)
    b['config'] = cfg
    b['config_hash'] = digest(cfg)
    for cp in b.get('checkpoints', []):
        cp['config'] = cfg
        if 'digest' in cp:
            cp.pop('digest')
            cp['digest'] = digest(cp)
    return b


@pytest.mark.parametrize('forged_block,aid', [(block(2, 1, 0.25, 1, 5), 'policy/2'), (block(5, 1, 0.1, 10, 1), 'policy/8')])
def test_validator_rejects_a_start_through_a_declared_block(forged_block, aid):
    instance, bundle = load_instance(PORTABLE), simulate(BASE)['bundle']
    assert bundle.get('checkpoints')
    assert verify_execution(instance, reforge(bundle, bundle['config']))['executable']
    forged = verify_execution(instance, reforge(bundle, dict(bundle['config'], path_blocked=[forged_block])))
    assert not forged['executable']
    text = json.dumps(forged['diagnostics'])
    assert 'digest differs' not in text and f'PATH_BLOCKED: {aid}' in text


@pytest.mark.parametrize('declared', [block(4, 3, 0.5, 0, 50), block(2.5, 1, 0.25, 2, 5), block(5, 1, 0.1, 11, 5)])
def test_validator_accepts_innocuous_and_nonpreemptive_blocks(declared):
    instance, bundle = load_instance(PORTABLE), simulate(BASE)['bundle']
    assert verify_execution(instance, reforge(bundle, dict(bundle['config'], path_blocked=[declared])))['executable']


# ---------- CLI: center outside the instance exits 2 without publishing ----------

def test_cli_center_outside_exits_2_without_report(tmp_path):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps(blocked(block(7, 1, 0.3, 1, 5))))
    out = tmp_path / 'out'
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    p = subprocess.run([sys.executable, '-m', 'fms.cli', 'simulate', '--instance', str(PORTABLE),
                        '--perturbations', str(config), '--replan', '--out', str(out)],
                       cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=300)
    assert p.returncode == 2, p.stdout + p.stderr
    assert not (out / 'report.json').exists()


# ---------- --plan: the world does not wait; the validator still enforces (EMPTY_MOVE link) ----------

def test_plan_execution_through_a_block_is_not_executable(tmp_path):
    from fms.cli import main
    from fms.simulation.plan_execution import plan_actions, run_plan
    cell = ROOT / 'instances/demo/cell_d05.yaml'
    out = tmp_path / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(cell), '--out', str(out)]) == 0
    instance, plan = load_instance(cell), json.loads((out / 'plan.json').read_text())
    empty = min((a for a in plan_actions(plan) if a['type'] == 'EMPTY_MOVE'), key=lambda a: a['start'])
    segs = [s for s in plan['trajectories'] if s.get('action_id') == 'timeline/' + empty['id']]
    assert segs, 'EMPTY_MOVE segments are linked as timeline/<id>'
    origin = min(segs, key=lambda s: s['start'])['start_position']
    receipt = run_plan(instance, plan, {'seed': 0, 'path_blocked': [
        {'center': origin, 'radius': 0.1, 'start': const(empty['start']), 'duration': const(1)}]})
    assert not receipt['executable']
    assert f"PATH_BLOCKED: {empty['id']}" in json.dumps(receipt['diagnostics'])
