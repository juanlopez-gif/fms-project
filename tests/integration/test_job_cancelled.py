"""P13-T04c2b: seeded JOB_CANCELLED perturbation (no custody).

A realized cancellation of job J at tick ``at`` is EFFECTIVE when J has no START with timestamp < at:
then no action of J starts at any tick >= at (the world refuses it), its piece stays at its origin and
it is no longer a completion obligation. Otherwise it is LATE and has no effect. The dispatcher learns
the order at ``at``, never before. ``verify_execution`` enforces declared cancellations.

mission_interleaving (seed 3, process 1): first START of J0 at t=0 and of J1 at t=6.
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
from fms.simulation.perturbations import PerturbationConfig, draw, realize_job_cancellations
from fms.simulation.plan_execution import run_plan
from fms.validation.perturbations import verify_execution
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
INST = ROOT / 'instances/tiny/mission_interleaving_d05.json'
SNAPSHOT = '0' * 64


def const(v):
    return {'distribution': 'constant', 'minimum': v, 'maximum': v}


BASE = {'seed': 3, 'process': const(1)}


def cancelled(*pairs, **extra):
    return dict(BASE, job_cancelled=[{'job_id': j, 'at': const(a)} for j, a in pairs], **extra)


_CACHE = {}


def simulate(cfg, instance=None):
    key = json.dumps([cfg, instance is not None], sort_keys=True)
    if key not in _CACHE:
        _CACHE[key] = run(instance or load_instance(INST), cfg, max_seconds=10, code_snapshot=SNAPSHOT)
    return _CACHE[key]


def events(result):
    return result['actual_trace']['events']


def starts(result, job):
    return sorted(e['timestamp'] for e in events(result) if e['type'] == 'START' and e['action'].get('job_id') == job)


def finished(result, job):
    return any(e['type'] == 'END' and e['action'].get('job_id') == job and e['action']['type'] == 'D_sink'
               for e in events(result))


def prefix(result, before):
    return [e for e in events(result) if e['timestamp'] < before]


def makespan(result):
    return max(e['timestamp'] for e in events(result) if e['type'] == 'END' and e['action']['type'] == 'D_sink')


def assert_effective(result, job, at, base, instance=None):
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert result['executable'] is True and result['actual_trace']['status'] == 'COMPLETED'
    assert verify_execution(instance or load_instance(INST), result['bundle'])['executable']
    assert starts(result, job) == [] and not finished(result, job)
    for other in {'J0', 'J1'} - {job}:
        assert finished(result, other)
    assert prefix(result, at) == prefix(base, at)


# ---------- schema and realization ----------

def test_realization_is_exact_seeded_and_in_configuration_order():
    cfg = cancelled(('J1', 6), ('J0', 2))
    assert realize_job_cancellations(cfg) == [
        {'kind': 'JOB_CANCELLED', 'index': 0, 'job_id': 'J1', 'at': 6},
        {'kind': 'JOB_CANCELLED', 'index': 1, 'job_id': 'J0', 'at': 2}]
    uniform = lambda s: {'seed': s, 'job_cancelled': [{'job_id': 'J0', 'at': {'distribution': 'uniform', 'minimum': 0, 'maximum': 40}}]}
    first = [realize_job_cancellations(uniform(s))[0]['at'] for s in range(1, 21)]
    assert first == [realize_job_cancellations(uniform(s))[0]['at'] for s in range(1, 21)]
    assert all(0 <= a <= 40 for a in first) and len(set(first)) >= 5


def test_no_cancellations_keep_the_historical_dump_and_draws():
    plain = PerturbationConfig.model_validate(dict(BASE, process={'distribution': 'uniform', 'minimum': 0, 'maximum': 9}))
    assert realize_job_cancellations(plain) == []
    assert 'job_cancelled' not in plain.model_dump(mode='json')
    assert PerturbationConfig.model_validate(dict(plain.model_dump(mode='json'), job_cancelled=[])).model_dump(mode='json') \
        == plain.model_dump(mode='json')
    with_c = PerturbationConfig.model_validate(dict(plain.model_dump(mode='json'), job_cancelled=[{'job_id': 'J0', 'at': const(3)}]))
    for i in range(30):
        assert draw(plain, 'process', f'a{i}') == draw(with_c, 'process', f'a{i}')


@pytest.mark.parametrize('bad', [
    [{'job_id': 'J0', 'at': const(1), 'extra': 1}],
    [{'at': const(1)}],
    [{'job_id': 'J0'}],
    [{'job_id': 7, 'at': const(1)}],
    [{'job_id': 'J0', 'at': const(1)}, {'job_id': 'J0', 'at': const(5)}],
])
def test_invalid_cancellations_are_rejected(bad):
    with pytest.raises(ValidationError):
        PerturbationConfig.model_validate(dict(BASE, job_cancelled=bad))


def test_controller_rejects_an_unknown_job():
    with pytest.raises(ValueError, match='JOB_CANCELLED'):
        Controller(load_instance(INST), cancelled(('J9', 1)), code_snapshot=SNAPSHOT)


# ---------- world and dispatcher ----------

def test_baseline_first_starts():
    base = simulate(BASE)
    assert starts(base, 'J0')[0] == 0 and starts(base, 'J1')[0] == 6


@pytest.mark.parametrize('job,at', [('J1', 3), ('J1', 6), ('J0', 0)])
def test_effective_cancellation_never_starts_the_job(job, at):
    base, result = simulate(BASE), simulate(cancelled((job, at)))
    assert_effective(result, job, at, base)
    if job == 'J1':
        assert makespan(result) < makespan(base)


@pytest.mark.parametrize('pairs', [(('J1', 7),), (('J0', 1),), (('J1', 500),)])
def test_late_or_post_execution_cancellation_leaves_the_trace_identical(pairs):
    base, result = simulate(BASE), simulate(cancelled(*pairs))
    assert result['executable'] is True
    assert events(result) == events(base)


def test_every_job_cancelled_is_an_explicit_unknown_without_job_starts():
    result = simulate(cancelled(('J0', 0), ('J1', 0)))
    assert result['status'] == 'UNKNOWN' and result['executable'] is False
    assert [d['code'] for d in result['diagnostics']] == ['JOB_CANCELLED']
    assert all(e['action'].get('job_id') is None for e in events(result) if e['type'] == 'START')


def test_observation_latency_8_on_a_longer_horizon():
    data = json.loads(INST.read_text())
    data['horizon'] = 300
    instance = type(load_instance(INST)).model_validate(data)
    base = simulate(dict(BASE, observation=const(8)), instance)
    assert base['actual_trace']['status'] == 'COMPLETED' and events(base) != events(simulate(BASE))
    result = simulate(cancelled(('J1', 3), observation=const(8)), instance)
    assert_effective(result, 'J1', 3, base, instance)
    assert makespan(result) < makespan(base)


def test_world_rejects_a_cancelled_start_before_any_adapter_effect():
    instance = load_instance(INST)
    c = Controller(instance, cancelled(('J0', 0)), code_snapshot=SNAPSHOT)
    action = next(e['action'] for e in events(simulate(BASE)) if e['type'] == 'START' and e['action'].get('job_id') == 'J0')
    before = c.engine.state.export()
    with pytest.raises(Violation) as exc:
        c.execute(action, [])
    assert exc.value.diagnostic['code'] == 'JOB_CANCELLED'
    assert c.hardware.commands() == [] and c.engine.state.export() == before and c.engine.trace.events == []


def test_two_runs_are_identical():
    instance, cfg = load_instance(INST), cancelled(('J1', 3))
    a, b = (run(instance, cfg, max_seconds=10, code_snapshot=SNAPSHOT) for _ in range(2))
    for field in ('commands', 'observations', 'actual_trace', 'metrics', 'acknowledgements', 'checkpoints'):
        assert a[field] == b[field], field


# ---------- independent validator enforces declared cancellations ----------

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


def declare(bundle, job, at):
    return dict(bundle['config'], job_cancelled=[{'job_id': job, 'at': const(at)}])


@pytest.mark.parametrize('job,at', [('J1', 3), ('J1', 6), ('J0', 0)])
def test_validator_rejects_a_start_of_an_effectively_cancelled_job(job, at):
    instance, bundle = load_instance(INST), simulate(BASE)['bundle']
    assert bundle.get('checkpoints')
    assert verify_execution(instance, reforge(bundle, bundle['config']))['executable']
    forged = verify_execution(instance, reforge(bundle, declare(bundle, job, at)))
    assert not forged['executable']
    text = json.dumps(forged['diagnostics'])
    assert 'digest differs' not in text and 'JOB_CANCELLED' in text


@pytest.mark.parametrize('job,at', [('J1', 7), ('J0', 1)])
def test_validator_accepts_late_cancellations(job, at):
    instance, bundle = load_instance(INST), simulate(BASE)['bundle']
    assert verify_execution(instance, reforge(bundle, declare(bundle, job, at)))['executable']


def test_validator_requires_the_cancellation_to_be_declared():
    instance, bundle = load_instance(INST), simulate(cancelled(('J1', 3)))['bundle']
    assert verify_execution(instance, bundle)['executable']
    undeclared = {k: v for k, v in bundle['config'].items() if k != 'job_cancelled'}
    assert not verify_execution(instance, reforge(bundle, undeclared))['executable']


# ---------- CLI: unknown job and --plan exit 2 without publishing ----------

def cli(tmp_path, cfg, *extra):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps(cfg))
    out = tmp_path / 'out'
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    p = subprocess.run([sys.executable, '-m', 'fms.cli', 'simulate', '--instance', str(INST),
                        '--perturbations', str(config), *extra, '--out', str(out)],
                       cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=300)
    return p, out


def test_cli_unknown_job_exits_2_without_report(tmp_path):
    p, out = cli(tmp_path, cancelled(('J9', 1)), '--replan')
    assert p.returncode == 2, p.stdout + p.stderr
    assert not (out / 'report.json').exists()


def test_plan_execution_rejects_cancellations(tmp_path):
    plan = simulate(BASE)['bundle']['plan']
    with pytest.raises(ValueError, match='job_cancelled'):
        run_plan(load_instance(INST), plan, cancelled(('J1', 3)))
    (tmp_path / 'plan.json').write_text(json.dumps(plan))
    p, out = cli(tmp_path, cancelled(('J1', 3)), '--plan', str(tmp_path / 'plan.json'))
    assert p.returncode == 2, p.stdout + p.stderr
    assert not (out / 'report.json').exists()
