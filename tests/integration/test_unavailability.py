"""P13-T04a2: seeded, nonpreemptive MACHINE_UNAVAILABLE / AMR_UNAVAILABLE windows.

A realized window [start, end) forbids STARTing an action that uses the resource; begun work
continues. The residual dispatcher never reads the windows: the world refuses a start inside one
and reports an observation at the window end.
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
from fms.simulation.perturbations import PerturbationConfig, realize_unavailability
from fms.validation.perturbations import replay_prefix, verify_execution
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
PORTABLE = ROOT / 'instances/perturbations/portable_cell_d05.json'
NARROW = ROOT / 'instances/perturbations/narrow_access_d05.json'
SNAPSHOT = '0' * 64


def const(v):
    return {'distribution': 'constant', 'minimum': v, 'maximum': v}


def window(resource, start, duration):
    return {'resource_id': resource, 'start': const(start), 'duration': const(duration)}


BASE = {'seed': 3, 'process': const(1)}


def machine(start, duration, **extra):
    return dict(BASE, machine_unavailable=[window('M0', start, duration)], **extra)


def amr(start, duration, **extra):
    return dict(BASE, amr_unavailable=[window('AMR0', start, duration)], **extra)


_CACHE = {}


def simulate(cfg, instance=PORTABLE):
    key = (str(instance), json.dumps(cfg, sort_keys=True))
    if key not in _CACHE:
        _CACHE[key] = run(load_instance(instance), cfg, max_seconds=10, code_snapshot=SNAPSHOT)
    return _CACHE[key]


def starts(result):
    return [e for e in result['actual_trace']['events'] if e['type'] == 'START']


def uses(event, kind, rid):
    return any(r['kind'] == kind and r['id'] == rid for r in event['action']['resources'])


def resource_starts(result, kind, rid):
    return sorted(e['timestamp'] for e in starts(result) if uses(e, kind, rid))


def prefix(result, before):
    return [e for e in result['actual_trace']['events'] if e['timestamp'] < before]


def assert_executable(result, instance=PORTABLE):
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert result['executable'] is True
    assert verify_execution(load_instance(instance), result['bundle'])['executable']


# ---------- schema and realization ----------

def test_constant_realization_is_exact_and_ordered_machine_first():
    cfg = PerturbationConfig.model_validate({'seed': 3, 'amr_unavailable': [window('AMR0', 20, 3)],
                                             'machine_unavailable': [window('M0', 4, 6), window('M1', 1, 2)]})
    assert realize_unavailability(cfg) == [
        {'kind': 'MACHINE_UNAVAILABLE', 'resource_id': 'M0', 'start': 4, 'end': 10},
        {'kind': 'MACHINE_UNAVAILABLE', 'resource_id': 'M1', 'start': 1, 'end': 3},
        {'kind': 'AMR_UNAVAILABLE', 'resource_id': 'AMR0', 'start': 20, 'end': 23}]


def test_uniform_realization_is_reproducible_bounded_and_seeded():
    def cfg(seed):
        return PerturbationConfig.model_validate({'seed': seed, 'machine_unavailable': [
            {'resource_id': 'M0', 'start': {'distribution': 'uniform', 'minimum': 0, 'maximum': 50},
             'duration': {'distribution': 'uniform', 'minimum': 1, 'maximum': 20}}]})
    first = [realize_unavailability(cfg(s)) for s in range(1, 21)]
    assert first == [realize_unavailability(cfg(s)) for s in range(1, 21)]
    flat = [w for ws in first for w in ws]
    assert len(flat) == 20
    assert all(0 <= w['start'] <= 50 and 1 <= w['end'] - w['start'] <= 20 for w in flat)
    assert len({(w['start'], w['end']) for w in flat}) >= 5


def test_no_rules_realize_nothing_and_keep_the_historical_dump():
    cfg = PerturbationConfig.model_validate({'seed': 3, 'process': const(1)})
    assert realize_unavailability(cfg) == []
    dumped = cfg.model_dump(mode='json')
    assert 'machine_unavailable' not in dumped and 'amr_unavailable' not in dumped


def test_existing_draws_do_not_change_with_windows():
    from fms.simulation.perturbations import draw
    plain = PerturbationConfig.model_validate(dict(BASE, process={'distribution': 'uniform', 'minimum': 0, 'maximum': 9}))
    windowed = PerturbationConfig.model_validate(dict(plain.model_dump(mode='json'), machine_unavailable=[window('M0', 4, 6)]))
    for i in range(30):
        assert draw(plain, 'process', f'a{i}') == draw(windowed, 'process', f'a{i}')


@pytest.mark.parametrize('bad', [
    {'machine_unavailable': [window('M0', 1, 0)]},
    {'amr_unavailable': [dict(window('AMR0', 1, 2), x=1)]},
    {'machine_unavailable': [{'resource_id': 'M0', 'start': const(1)}]},
])
def test_invalid_rules_are_rejected(bad):
    with pytest.raises(ValidationError):
        PerturbationConfig.model_validate(bad)


@pytest.mark.parametrize('cfg', [
    {'machine_unavailable': [window('M9', 1, 2)]},
    {'amr_unavailable': [window('AMR9', 1, 2)]},
    {'amr_unavailable': [window('M0', 1, 2)]},
    {'machine_unavailable': [window('AMR0', 1, 2)]},
])
def test_controller_rejects_resources_of_the_wrong_kind_or_unknown(cfg):
    with pytest.raises(ValueError):
        Controller(load_instance(PORTABLE), cfg, code_snapshot=SNAPSHOT)


# ---------- world rule and realistic information ----------

def test_baseline_uses_m0_and_amr0_inside_the_tested_windows():
    base = simulate(BASE)
    assert_executable(base)
    assert any(4 <= t < 10 for t in resource_starts(base, 'machine', 'M0'))
    assert any(2 <= t < 6 for t in resource_starts(base, 'vehicle', 'AMR0'))


@pytest.mark.parametrize('cfg,kind,rid,s,e', [
    (machine(4, 6), 'machine', 'M0', 4, 10),
    (machine(6, 4), 'machine', 'M0', 6, 10),
    (amr(2, 4), 'vehicle', 'AMR0', 2, 6),
])
def test_window_is_respected_resumes_at_end_and_is_unknown_before(cfg, kind, rid, s, e):
    base, result = simulate(BASE), simulate(cfg)
    assert_executable(result)
    times = resource_starts(result, kind, rid)
    assert not [t for t in times if s <= t < e]
    assert [t for t in times if t >= s][0] == e
    assert prefix(result, s) == prefix(base, s)
    assert result['metrics']['makespan'] > base['metrics']['makespan']


def test_window_is_nonpreemptive_for_begun_processing():
    base, result = simulate(BASE), simulate(machine(6, 4))
    def proc(r):
        return [(e['action']['start'], e['action']['end']) for e in starts(r) if e['action']['type'] == 'PROCESS']
    began = [(a, b) for a, b in proc(base) if a < 6 < b]
    assert began, 'vacuous: no processing spans the window start'
    assert proc(result) == proc(base)
    assert all(e['action']['type'] == 'PROCESS' or e['timestamp'] < 6 or e['timestamp'] >= 10
               for e in starts(result) if uses(e, 'machine', 'M0'))


def test_observation_latency_delays_resumption_but_never_inside_window():
    result = simulate(machine(4, 6, observation=const(8)))
    assert_executable(result)
    times = resource_starts(result, 'machine', 'M0')
    assert not [t for t in times if 4 <= t < 10]
    assert [t for t in times if t >= 4][0] >= 10


def test_overlapping_windows_of_the_same_resource():
    result = simulate(dict(BASE, machine_unavailable=[window('M0', 4, 6), window('M0', 8, 7)]))
    assert_executable(result)
    times = resource_starts(result, 'machine', 'M0')
    assert not [t for t in times if 4 <= t < 15]
    assert [t for t in times if t >= 4][0] == 15


@pytest.mark.parametrize('start', [50, 500])
def test_window_after_makespan_has_no_effect(start):
    base, result = simulate(BASE), simulate(machine(start, 5))
    assert start > base['metrics']['makespan']
    assert_executable(result)
    for field in ('actual_trace', 'commands', 'observations', 'acknowledgements', 'metrics'):
        assert result[field] == base[field], field


def test_narrow_access_amr_window_is_respected():
    base = simulate({'seed': 5}, NARROW)
    vs = sorted({e['timestamp'] for e in starts(base) if uses(e, 'vehicle', 'AMR0')})
    s = vs[1]
    result = simulate({'seed': 5, 'amr_unavailable': [window('AMR0', s, 5)]}, NARROW)
    assert_executable(result, NARROW)
    assert not [t for t in resource_starts(result, 'vehicle', 'AMR0') if s <= t < s + 5]
    assert prefix(result, s) == prefix(base, s)


def test_two_runs_are_identical():
    instance = load_instance(PORTABLE)
    a, b = (run(instance, machine(4, 6), max_seconds=10, code_snapshot=SNAPSHOT) for _ in range(2))
    for field in ('commands', 'observations', 'actual_trace', 'metrics', 'acknowledgements', 'checkpoints'):
        assert a[field] == b[field], field


def test_checkpoints_resume_with_windows_in_the_configuration():
    instance = load_instance(PORTABLE)
    result = simulate(machine(4, 6))
    assert result['checkpoints']
    for cp in result['checkpoints']:
        assert cp['config']['machine_unavailable']
        resumed = run(instance, None, checkpoint=json.loads(json.dumps(cp)), max_seconds=10, code_snapshot=SNAPSHOT)
        assert resumed['status'] == 'FEASIBLE' and resumed['executable'] is True
        assert resumed['actual_trace']['events'] == result['actual_trace']['events']


# ---------- independent validator replay enforces declared windows ----------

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


def test_validator_rejects_a_trace_that_starts_inside_a_declared_window():
    instance = load_instance(PORTABLE)
    bundle = simulate(BASE)['bundle']
    assert bundle.get('checkpoints')
    replay_prefix(instance, bundle['trace'], bundle['config'])
    forged_cfg = dict(bundle['config'], machine_unavailable=[window('M0', 4, 6)])
    with pytest.raises(Exception):
        replay_prefix(instance, bundle['trace'], forged_cfg)
    assert verify_execution(instance, reforge(bundle, bundle['config']))['executable']
    forged = verify_execution(instance, reforge(bundle, forged_cfg))
    assert not forged['executable']
    assert not any('digest differs' in str(d) for d in forged['diagnostics'])
    assert any('MACHINE_UNAVAILABLE M0' in str(d) for d in forged['diagnostics'])
    benign = reforge(bundle, dict(bundle['config'], machine_unavailable=[window('M0', 150, 5)]))
    assert verify_execution(instance, benign)['executable']


# ---------- CLI: unknown resource exits 2 without publishing ----------

@pytest.mark.parametrize('cfg', [
    dict(BASE, machine_unavailable=[window('M9', 1, 2)]),
    dict(BASE, amr_unavailable=[window('M0', 1, 2)]),
])
def test_cli_unknown_resource_exits_2_without_report(tmp_path, cfg):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps(cfg))
    out = tmp_path / 'out'
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    p = subprocess.run([sys.executable, '-m', 'fms.cli', 'simulate', '--instance', str(PORTABLE),
                        '--perturbations', str(config), '--replan', '--out', str(out)],
                       cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=300)
    assert p.returncode == 2, p.stdout + p.stderr
    assert not (out / 'report.json').exists()
