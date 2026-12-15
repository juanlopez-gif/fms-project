"""P13-T04c3: seeded NEW_JOB perturbation (copy of a template job of the instance).

A realized order ``{job_id, template_job_id, at}`` adds, from tick ``at``, a copy of the template
(operations ``<job_id>_O<k>``, same alternatives and load class, release = at, piece at the source).
The world refuses any of its starts before ``at`` and keeps the execution open until it finishes;
the dispatcher does not know it before ``at``. ``verify_execution`` rebuilds the extended instance
from ``bundle["config"]`` and enforces the declaration.

Runs use a temporary copy of mission_interleaving with horizon 300 (seed 3, process 1: the base ends
at 81, last event 89; first START of J0 at 0 and of J1 at 6).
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
from fms.simulation.perturbations import PerturbationConfig, draw, extended_instance, realize_new_jobs
from fms.simulation.plan_execution import run_plan
from fms.validation.perturbations import verify_execution
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'instances/tiny/mission_interleaving_d05.json'
SNAPSHOT = '0' * 64
MACHINE = {'J0': 'M0', 'J1': 'M1'}


def const(v):
    return {'distribution': 'constant', 'minimum': v, 'maximum': v}


BASE = {'seed': 3, 'process': const(1)}


def new(*rows, **extra):
    return dict(BASE, new_job=[{'job_id': j, 'template_job_id': t, 'at': const(a)} for j, t, a in rows], **extra)


@pytest.fixture(scope='module')
def inst_path(tmp_path_factory):
    data = json.loads(SOURCE.read_text())
    data['horizon'] = 300
    path = tmp_path_factory.mktemp('new_job') / 'mission_interleaving_h300.json'
    path.write_text(json.dumps(data))
    return path


@pytest.fixture(scope='module')
def instance(inst_path):
    return load_instance(inst_path)


_CACHE = {}


def simulate(instance, cfg):
    key = json.dumps([cfg, instance.horizon], sort_keys=True)
    if key not in _CACHE:
        _CACHE[key] = run(instance, cfg, max_seconds=10, code_snapshot=SNAPSHOT)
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


def assert_arrivals(instance, result, rows, base):
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert result['executable'] is True and result['actual_trace']['status'] == 'COMPLETED'
    assert verify_execution(instance, result['bundle'])['executable']
    for job in ('J0', 'J1'):
        assert finished(result, job)
    for job, template, at in rows:
        assert starts(result, job) and starts(result, job)[0] >= at and finished(result, job)
        procs = [(e['action']['operation_id'], e['action']['machine_id']) for e in events(result)
                 if e['type'] == 'START' and e['action'].get('job_id') == job and e['action']['type'] == 'PROCESS']
        assert procs == [(f'{job}_O0', MACHINE[template])]
    first = min(at for _, _, at in rows)
    assert prefix(result, first) == prefix(base, first)


# ---------- schema, realization and extended instance ----------

def test_realization_is_exact_seeded_and_in_configuration_order():
    assert realize_new_jobs(new(('N0', 'J1', 4), ('N1', 'J0', 20))) == [
        {'kind': 'NEW_JOB', 'index': 0, 'job_id': 'N0', 'template_job_id': 'J1', 'at': 4},
        {'kind': 'NEW_JOB', 'index': 1, 'job_id': 'N1', 'template_job_id': 'J0', 'at': 20}]
    uniform = lambda s: {'seed': s, 'new_job': [{'job_id': 'N0', 'template_job_id': 'J1',
                                                 'at': {'distribution': 'uniform', 'minimum': 0, 'maximum': 50}}]}
    first = [realize_new_jobs(uniform(s))[0]['at'] for s in range(1, 21)]
    assert first == [realize_new_jobs(uniform(s))[0]['at'] for s in range(1, 21)]
    assert all(0 <= a <= 50 for a in first) and len(set(first)) >= 5


def test_no_new_jobs_keep_the_historical_dump_and_draws(instance):
    plain = PerturbationConfig.model_validate(dict(BASE, process={'distribution': 'uniform', 'minimum': 0, 'maximum': 9}))
    assert realize_new_jobs(plain) == [] and extended_instance(instance, plain) is instance
    assert 'new_job' not in plain.model_dump(mode='json')
    assert PerturbationConfig.model_validate(dict(plain.model_dump(mode='json'), new_job=[])).model_dump(mode='json') \
        == plain.model_dump(mode='json')
    with_n = PerturbationConfig.model_validate(dict(plain.model_dump(mode='json'),
                                                    new_job=[{'job_id': 'N0', 'template_job_id': 'J0', 'at': const(3)}]))
    for i in range(30):
        assert draw(plain, 'process', f'a{i}') == draw(with_n, 'process', f'a{i}')


@pytest.mark.parametrize('bad', [
    [{'job_id': 'N0', 'template_job_id': 'J1', 'at': const(1), 'extra': 1}],
    [{'template_job_id': 'J1', 'at': const(1)}],
    [{'job_id': 'N0', 'at': const(1)}],
    [{'job_id': 'N0', 'template_job_id': 'J1'}],
    [{'job_id': 1, 'template_job_id': 'J1', 'at': const(1)}],
    [{'job_id': 'N0', 'template_job_id': 'J1', 'at': const(1)}, {'job_id': 'N0', 'template_job_id': 'J0', 'at': const(5)}],
])
def test_invalid_new_jobs_are_rejected(bad):
    with pytest.raises(ValidationError):
        PerturbationConfig.model_validate(dict(BASE, new_job=bad))


def test_extended_instance_copies_the_template(instance):
    world = extended_instance(instance, new(('N0', 'J1', 5)))
    assert [j.id for j in world.jobs] == [j.id for j in instance.jobs] + ['N0']
    copy_, template = world.jobs[-1], next(j for j in instance.jobs if j.id == 'J1')
    assert copy_.release == 5 and copy_.load_class == template.load_class
    assert [o.id for o in copy_.operations] == [f'N0_O{k}' for k in range(len(template.operations))]
    assert [o.alternatives for o in copy_.operations] == [o.alternatives for o in template.operations]
    assert extended_instance(instance, new(('N0', 'J1', 5))) == world


@pytest.mark.parametrize('rows,match', [((('J0', 'J1', 5),), 'already exists'), ((('N0', 'J9', 5),), 'unknown template')])
def test_controller_rejects_existing_job_or_unknown_template(instance, rows, match):
    with pytest.raises(ValueError, match=match):
        Controller(instance, new(*rows), code_snapshot=SNAPSHOT)


# ---------- world and dispatcher ----------

def test_baseline_ends_before_150(instance):
    base = simulate(instance, BASE)
    assert starts(base, 'J0')[0] == 0 and starts(base, 'J1')[0] == 6
    assert max(e['timestamp'] for e in events(base)) < 150


@pytest.mark.parametrize('rows', [
    (('N0', 'J1', 5),),           # mid-execution, M1 busy with J1 later
    (('N0', 'J0', 0),),           # arrival at t=0
    (('N0', 'J0', 150),),         # after the base finished: the execution waits
    (('N0', 'J0', 10), ('N1', 'J1', 20)),
])
def test_new_jobs_arrive_and_finish(instance, rows):
    base, result = simulate(instance, BASE), simulate(instance, new(*rows))
    assert_arrivals(instance, result, rows, base)
    assert result['metrics']['makespan'] > base['metrics']['makespan']
    if rows[0][2] == 150:
        assert result['metrics']['makespan'] > 150


def test_dispatcher_does_not_know_the_job_before_its_arrival(instance):
    c = Controller(instance, new(('N0', 'J1', 5)), code_snapshot=SNAPSHOT)
    assert 'N0' in c.engine.state.pieces and 'N0' not in c.belief().pieces
    assert c.arrived() == {} and c.awaiting()
    c.engine.advance(5, [])
    assert 'N0' in c.belief().pieces and c.arrived() == {'N0': 5} and not c.awaiting()


def test_world_rejects_a_start_before_the_arrival_before_any_adapter_effect(instance):
    c = Controller(instance, new(('N0', 'J0', 50)), code_snapshot=SNAPSHOT)
    action = dict(next(e['action'] for e in events(simulate(instance, BASE))
                       if e['type'] == 'START' and e['action'].get('job_id') == 'J0'), job_id='N0', mission_id='N0/mission/0')
    before = c.engine.state.export()
    with pytest.raises(Violation) as exc:
        c.execute(action, [])
    assert exc.value.diagnostic['code'] == 'NEW_JOB'
    assert c.hardware.commands() == [] and c.engine.state.export() == before and c.engine.trace.events == []


def test_observation_latency_8(instance):
    """The serial dispatcher needs sum(durations) + 8 per decision: 392 ticks here, so this case runs
    on a horizon-600 copy (with horizon 300 it cannot complete; see the task report)."""
    data = instance.model_dump(mode='json')
    data['horizon'] = 600
    longer = type(instance).model_validate(data)
    base = simulate(longer, dict(BASE, observation=const(8)))
    assert base['actual_trace']['status'] == 'COMPLETED' and events(base) != events(simulate(longer, BASE))
    result = simulate(longer, new(('N0', 'J1', 5), observation=const(8)))
    assert_arrivals(longer, result, [('N0', 'J1', 5)], base)


def test_two_runs_are_identical(instance):
    cfg = new(('N0', 'J1', 5))
    a, b = (run(instance, cfg, max_seconds=10, code_snapshot=SNAPSHOT) for _ in range(2))
    for field in ('commands', 'observations', 'actual_trace', 'metrics', 'acknowledgements', 'checkpoints'):
        assert a[field] == b[field], field


# ---------- independent validator enforces declared new jobs ----------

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


def rejected(instance, bundle):
    report = verify_execution(instance, bundle)
    text = json.dumps(report['diagnostics'])
    assert not report['executable'] and 'digest differs' not in text
    return text


def test_validator_accepts_the_control_and_its_identity(instance):
    for cfg in (BASE, new(('N0', 'J1', 5))):
        bundle = simulate(instance, cfg)['bundle']
        assert bundle.get('checkpoints')
        assert verify_execution(instance, bundle)['executable']
        assert verify_execution(instance, reforge(bundle, bundle['config']))['executable']


def test_validator_rejects_a_declared_new_job_that_never_runs(instance):
    bundle = simulate(instance, BASE)['bundle']
    assert 'NEW_JOB' in rejected(instance, reforge(bundle, new(('N0', 'J1', 5))))


def test_validator_rejects_an_undeclared_job(instance):
    bundle = simulate(instance, new(('N0', 'J1', 5)))['bundle']
    assert 'undeclared job N0' in rejected(instance, reforge(bundle, BASE))


def test_validator_rejects_a_start_before_the_declared_arrival(instance):
    result = simulate(instance, new(('N0', 'J1', 5)))
    first = starts(result, 'N0')[0]
    assert 'before its arrival' in rejected(instance, reforge(result['bundle'], new(('N0', 'J1', first + 1))))


# ---------- CLI: configuration errors and --plan exit 2 without publishing ----------

def cli(tmp_path, inst_path, cfg, *extra):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps(cfg))
    out = tmp_path / 'out'
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    p = subprocess.run([sys.executable, '-m', 'fms.cli', 'simulate', '--instance', str(inst_path),
                        '--perturbations', str(config), *extra, '--out', str(out)],
                       cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=300)
    return p, out


@pytest.mark.parametrize('rows', [(('J0', 'J1', 5),), (('N0', 'J9', 5),)])
def test_cli_existing_job_or_unknown_template_exits_2_without_report(tmp_path, inst_path, rows):
    p, out = cli(tmp_path, inst_path, new(*rows), '--replan')
    assert p.returncode == 2, p.stdout + p.stderr
    assert not (out / 'report.json').exists()


def test_plan_execution_rejects_new_jobs(tmp_path, inst_path, instance):
    plan = simulate(instance, BASE)['bundle']['plan']
    with pytest.raises(ValueError, match='new_job'):
        run_plan(instance, plan, new(('N0', 'J1', 5)))
    (tmp_path / 'plan.json').write_text(json.dumps(plan))
    p, out = cli(tmp_path, inst_path, new(('N0', 'J1', 5)), '--plan', str(tmp_path / 'plan.json'))
    assert p.returncode == 2, p.stdout + p.stderr
    assert not (out / 'report.json').exists()


# ---------- semantics (8): honesty when the new job cannot finish within the horizon ----------

def test_new_job_unfinished_at_horizon_is_not_completed(tmp_path, inst_path):
    """With observation latency 8 the serial dispatcher needs 392 ticks for N0 (base: 257), so on the
    horizon-300 copy the new job cannot finish: never COMPLETED, never an executable report, exit != 0.
    Control: the same configuration on a horizon-600 copy completes and is executable."""
    cfg = new(('N0', 'J1', 5), observation=const(8))
    short = tmp_path / 'h300'
    short.mkdir()
    p, out = cli(short, inst_path, cfg, '--replan')
    assert p.returncode != 0, p.stdout + p.stderr
    trace_path = out / 'actual_trace.json'
    if trace_path.exists():
        trace = json.loads(trace_path.read_text())
        assert trace['status'] != 'COMPLETED'
        assert not any(e['type'] == 'END' and e['action'].get('job_id') == 'N0'
                       and e['action']['type'] == 'D_sink' for e in trace['events'])
    report = out / 'report.json'
    assert not report.exists() or json.loads(report.read_text()).get('executable') is not True

    data = json.loads(inst_path.read_text())
    data['horizon'] = 600
    longer_path = tmp_path / 'mission_interleaving_h600.json'
    longer_path.write_text(json.dumps(data))
    long_dir = tmp_path / 'h600'
    long_dir.mkdir()
    p, out = cli(long_dir, longer_path, cfg, '--replan')
    assert p.returncode == 0, p.stdout + p.stderr
    trace = json.loads((out / 'actual_trace.json').read_text())
    assert trace['status'] == 'COMPLETED'
    assert any(e['type'] == 'END' and e['action'].get('job_id') == 'N0'
               and e['action']['type'] == 'D_sink' for e in trace['events'])
    assert json.loads((out / 'report.json').read_text())['executable'] is True
