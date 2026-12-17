"""P14-T01a: `fms experiment run` over the frozen p14_battery writes manifest.json, raw_runs.csv,
summary.csv, tables/, figures/ and logs/, keeps failed runs, and rejects configs outside the battery."""
import csv
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from fms.cli import main
from fms.domain.schemas import load_instance

ROOT = Path(__file__).resolve().parents[2]
BATTERY = 'experiments/p14_battery.yaml'
RAW = ['run_id', 'instance_path', 'instance_content_hash', 'variant_path', 'variant_content_hash', 'method_id',
       'profile', 'portfolio_strategy', 'seed', 'solve_exit_code', 'status', 'executable', 'verify_exit_code',
       'objective', 'makespan', 'best_bound', 'bound_method', 'gap', 'loaded_movement', 'empty_movement',
       'wall_seconds', 'plan_sha256']
STATES = ['OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNKNOWN', 'MODEL_INVALID', 'UNSUPPORTED', 'ERROR', 'TIMEOUT']
SUMMARY = (['instance_path', 'method_id', 'runs'] + [f'n_{s}' for s in STATES]
           + ['executable', 'makespan_min', 'makespan_median', 'makespan_max', 'best_bound_max', 'bound_methods',
              'gap_median'])


def _config(tmp_path, name='config.yaml', **overrides):
    data = dict(schema_version='1', experiment_id='t01a_test', battery=BATTERY,
                instances=['instances/tiny/p6_joint_d05.json', 'instances/tiny/p1_single.yaml'],
                methods=[dict(id='decomposed', profile='spatial-decomposed')], seeds=[3], timeout_seconds=300)
    data.update(overrides)
    path = tmp_path / name
    path.write_text(yaml.safe_dump(data))
    return path


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _rows(path):
    with open(path, newline='') as handle:
        reader = csv.DictReader(handle)
        return reader.fieldnames, list(reader)


def test_experiment_run_writes_artifacts_and_keeps_failed_runs(tmp_path):
    config = _config(tmp_path)
    out = tmp_path / 'out'
    assert main(['--root', str(ROOT), 'experiment', 'run', str(config), '--out', str(out)]) == 0
    for name in ('manifest.json', 'raw_runs.csv', 'summary.csv'):
        assert (out / name).is_file()
    for sub in ('tables', 'figures', 'logs'):
        assert any(p.is_file() for p in (out / sub).iterdir())
    assert all(p.read_bytes()[:8] == b'\x89PNG\r\n\x1a\n' for p in (out / 'figures').glob('*.png'))
    header, rows = _rows(out / 'raw_runs.csv')
    assert all(column in header for column in RAW) and len(rows) == 2
    battery = {e['path']: e['content_hash'] for e in yaml.safe_load((ROOT / BATTERY).read_text())['instances']}
    good, bad = rows
    assert good['run_id'] == 'p6_joint_d05__decomposed__s3' and good['status'] == 'FEASIBLE'
    assert good['executable'] == 'true' and good['verify_exit_code'] == '0' and good['solve_exit_code'] == '0'
    assert good['instance_content_hash'] == battery['instances/tiny/p6_joint_d05.json']
    variant = load_instance(out / good['variant_path'])
    assert variant.solver_config.random_seed == 3 and variant.seeds.solver == 3
    assert variant.content_hash() == good['variant_content_hash']
    plan = out / 'runs' / good['run_id'] / 'plan.json'
    assert _sha(plan) == good['plan_sha256'] and float(good['makespan']) == float(good['objective'])
    assert good['bound_method'] and float(good['gap']) == pytest.approx((float(good['objective']) - float(good['best_bound'])) / float(good['objective']))
    # A non-spatial instance under a spatial profile fails in `fms solve`: recorded as ERROR, never dropped.
    assert bad['run_id'] == 'p1_single__decomposed__s3' and bad['status'] == 'ERROR' and bad['executable'] == 'false'
    assert bad['solve_exit_code'] == '2' and bad['plan_sha256'] == '' and bad['makespan'] == ''
    assert (out / 'logs' / 'p1_single__decomposed__s3.solve.log').is_file()
    sheader, summary = _rows(out / 'summary.csv')
    assert sheader == SUMMARY
    assert [(s['instance_path'], s['n_FEASIBLE'], s['n_ERROR'], s['executable']) for s in summary] == [
        ('instances/tiny/p1_single.yaml', '0', '1', '0'), ('instances/tiny/p6_joint_d05.json', '1', '0', '1')]
    assert summary[1]['makespan_median'] != '' and summary[0]['makespan_median'] == ''
    manifest = json.loads((out / 'manifest.json').read_text())
    assert manifest['schema'] == 'p14-experiment-v1' and manifest['battery_id'] == 'p14_battery'
    assert manifest['config_sha256'] == _sha(config) and manifest['battery_sha256'] == _sha(ROOT / BATTERY)
    assert manifest['runs'] == 2 and manifest['status_counts'] == {'FEASIBLE': 1, 'ERROR': 1}
    assert manifest['seeds'] == [3] and [m['id'] for m in manifest['methods']] == ['decomposed']
    assert manifest['instances'][0] == dict(path='instances/tiny/p6_joint_d05.json',
                                            content_hash=battery['instances/tiny/p6_joint_d05.json'])
    for key in ('commit', 'dirty', 'python_version', 'ortools_version', 'requirements_lock_sha256', 'timeout_seconds'):
        assert key in manifest
    assert {'raw_runs.csv', 'summary.csv', 'tables/summary.md', 'figures/makespan_median.png'} <= set(manifest['artifacts'])
    for rel, digest in manifest['artifacts'].items():
        assert _sha(out / rel) == digest


def test_experiment_run_rejects_instance_outside_battery_and_non_empty_out(tmp_path, capsys):
    outside = _config(tmp_path, 'outside.yaml', instances=['instances/demo/cell.yaml'])
    out = tmp_path / 'outside_out'
    assert main(['--root', str(ROOT), 'experiment', 'run', str(outside), '--out', str(out)]) == 2
    assert 'not in the battery' in capsys.readouterr().err and not (out / 'raw_runs.csv').exists()
    busy = tmp_path / 'busy'
    busy.mkdir()
    (busy / 'keep.txt').write_text('x')
    assert main(['--root', str(ROOT), 'experiment', 'run', str(_config(tmp_path)), '--out', str(busy)]) == 2
    assert 'not empty' in capsys.readouterr().err and not (busy / 'raw_runs.csv').exists()


def test_experiment_config_is_strict(tmp_path, capsys):
    cases = [dict(methods=[dict(id='p', profile='spatial-decomposed', portfolio_strategy='portfolio')]),
             dict(seeds=[1, 1]), dict(extra_field=1), dict(instances=['instances/tiny/p6_joint_d05.json'] * 2),
             dict(methods=[dict(id='a', profile='spatial-reference')])]
    for number, case in enumerate(cases):
        out = tmp_path / f'out{number}'
        assert main(['--root', str(ROOT), 'experiment', 'run', str(_config(tmp_path, f'c{number}.yaml', **case)),
                     '--out', str(out)]) == 2
        assert not out.exists()
