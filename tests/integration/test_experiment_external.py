"""P14-T04c: external benchmark (D-06 point 6) in the P14 runner.

`profile: fleet` is accepted (routing_seconds / max_iterations rejected), experiments/p14_external_battery.yaml freezes
the 40 Bilge-Ulusoy instances, a fleet campaign over an instance listed in its directory's MANIFEST.json writes
external_runs.csv, external_summary.csv and tables/external.md, and `fms experiment reproduce` regenerates the
derived files byte for byte and rejects an altered external_runs.csv. Campaigns without external instances write none
of them. The solving campaign runs in a temporary ROOT with a copy of EX11 whose CP-SAT limit is 2 s per pass."""
import csv
import json
import shutil
import statistics
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.experiments.battery_config import ExperimentConfig, load_battery
from fms.experiments.battery_runner import (EXTERNAL_COLUMNS, EXTERNAL_SUMMARY_COLUMNS, _external_row,
                                            effective_budget, external_references)

ROOT = Path(__file__).resolve().parents[2]
EXT = 'instances/external/bilge_ulusoy'


def _rows(path):
    with open(path, newline='') as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames), list(reader)


def _config(tmp_path, name, battery, instances, timeout=300):
    config = tmp_path / name
    config.write_text(yaml.safe_dump(dict(schema_version='1', experiment_id=Path(name).stem, battery=battery,
                                          instances=instances, methods=[dict(id='fleet', profile='fleet')],
                                          seeds=[0], timeout_seconds=timeout)))
    return config


def test_fleet_profile_is_accepted_and_rejects_routing_options():
    base = dict(schema_version='1', experiment_id='x', battery='experiments/p14_external_battery.yaml', seeds=[0],
                timeout_seconds=10)
    ExperimentConfig.model_validate(dict(base, methods=[dict(id='fleet', profile='fleet')]))
    for extra in (dict(routing_seconds=5.0), dict(max_iterations=3)):
        with pytest.raises(ValidationError, match='does not apply to the fleet profile'):
            ExperimentConfig.model_validate(dict(base, methods=[dict(id='fleet', profile='fleet', **extra)]))


def test_external_battery_is_the_frozen_manifest_and_separate():
    battery_id, entries = load_battery(ROOT / 'experiments/p14_external_battery.yaml')
    manifest = json.loads((ROOT / EXT / 'MANIFEST.json').read_text())
    assert battery_id == 'p14_external_bilge_ulusoy'
    assert sorted(entries) == sorted(e['path'] for e in manifest['instances']) and len(entries) == 40
    for path, content_hash in entries.items():
        assert load_instance(ROOT / path).content_hash() == content_hash
    _, own = load_battery(ROOT / 'experiments/p14_battery.yaml')
    assert not set(own) & set(entries)
    assert set(external_references(ROOT, list(entries))) == set(entries)
    assert external_references(ROOT, list(own)) == {}


def test_fleet_budget_is_limit_per_pass_times_passes():
    instance = load_instance(ROOT / EXT / 'EX11.json')
    method = ExperimentConfig.model_validate(dict(
        schema_version='1', experiment_id='x', battery='b.yaml', seeds=[0], timeout_seconds=1,
        methods=[dict(id='fleet', profile='fleet'), dict(id='auto', profile='auto')])).methods
    assert effective_budget(instance, method[0]) == (2 * instance.solver_config.max_time_seconds, '') == (120.0, '')
    assert instance.default_solver_profile == 'fleet' and effective_budget(instance, method[1]) == (120.0, '')


def _external_root(tmp_path):
    """Temporary ROOT: EX11 with a 2 s CP-SAT limit listed in its MANIFEST.json, plus a copy outside any manifest."""
    root = tmp_path / 'root'
    source = load_instance(ROOT / EXT / 'EX11.json')
    fast = source.model_copy(update=dict(solver_config=source.solver_config.model_copy(
        update=dict(max_time_seconds=2.0))))
    battery = []
    for rel in (f'{EXT}/EX11.json', 'instances/own/OWN11.json'):
        file = root / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(fast.model_dump(mode='json'), indent=1, sort_keys=True) + '\n')
        battery.append(dict(path=rel, content_hash=load_instance(file).content_hash()))
    entry = next(e for e in json.loads((ROOT / EXT / 'MANIFEST.json').read_text())['instances']
                 if e['instance_id'] == 'EX11')
    (root / EXT / 'MANIFEST.json').write_text(json.dumps(dict(instances=[entry])))
    (root / 'battery.yaml').write_text(yaml.safe_dump(dict(battery_id='t04c', instances=battery)))
    return root, entry


def test_fleet_campaign_writes_external_artifacts_and_reproduce_regenerates_them(tmp_path):
    root, entry = _external_root(tmp_path)
    out = tmp_path / 'run'
    config = _config(tmp_path, 'ext.yaml', 'battery.yaml', [f'{EXT}/EX11.json'])
    assert main(['--root', str(root), 'experiment', 'run', str(config), '--out', str(out)]) == 0
    _, raw = _rows(out / 'raw_runs.csv')
    assert len(raw) == 1 and raw[0]['profile'] == 'fleet' and raw[0]['status'] in ('OPTIMAL', 'FEASIBLE', 'UNKNOWN')
    plan = json.loads((out / 'runs' / raw[0]['run_id'] / 'plan.json').read_text())
    assert float(raw[0]['budget_seconds']) == sum(p['effective_solver_time_limit'] for p in plan['optimization_passes'])
    assert raw[0]['budget_iterations'] == ''
    columns, ext = _rows(out / 'external_runs.csv')
    assert tuple(columns) == EXTERNAL_COLUMNS and len(ext) == 1
    row, spt = ext[0], plan['time_unit']['seconds_per_tick']
    c_proc = max(a['end'] for a in plan['actions'] if a['type'] == 'PROCESS' and a.get('presence', True) is not False)
    reference = float(entry['reference_makespan'])
    assert (row['instance_id'], row['status'], row['valid']) == ('EX11', raw[0]['status'], 'true')
    assert float(row['c_proc_seconds']) == c_proc * spt and float(row['cmax_seconds']) == plan['objective'] * spt
    assert float(row['best_bound_seconds']) == plan['best_bound'] * spt and float(row['gap']) == plan['gap']
    assert float(row['reference_makespan']) == reference and row['reference_status'] == entry['reference_status']
    assert float(row['diff_vs_published']) == (c_proc * spt - reference) / reference
    assert row['below_published_optimal'] == ('true' if c_proc * spt < reference else 'false')
    columns, summary = _rows(out / 'external_summary.csv')
    assert tuple(columns) == EXTERNAL_SUMMARY_COLUMNS and len(summary) == 1
    s = summary[0]
    assert (s['runs'], s['valid_runs'], s[f"n_{row['status']}"], s['n_other']) == ('1', '1', '1', '0')
    assert float(s['c_proc_median']) == statistics.median([float(row['c_proc_seconds'])])
    text = (out / 'tables' / 'external.md').read_text()
    for word in ('EX11', 'OPTIMAL', 'FEASIBLE', 'UNKNOWN', 'best_bound', 'diferencia con el valor publicado'):
        assert word in text
    manifest = json.loads((out / 'manifest.json').read_text())
    assert manifest['external_runs'] == 1
    assert {'external_runs.csv', 'external_summary.csv', 'tables/external.md'} <= set(manifest['artifacts'])
    # reproduce from manifest + raw_runs.csv + external_runs.csv only: byte-identical derived files
    only = tmp_path / 'only'
    only.mkdir()
    for name in ('manifest.json', 'raw_runs.csv', 'external_runs.csv'):
        shutil.copy(out / name, only / name)
    rep = tmp_path / 'rep'
    assert main(['--root', str(root), 'experiment', 'reproduce', str(only), '--out', str(rep)]) == 0
    report = json.loads((rep / 'reproduce.json').read_text())
    assert report['all_match'] is True
    for name in ('external_summary.csv', 'tables/external.md'):
        assert report['artifacts'][name]['match'] is True
        assert (rep / name).read_bytes() == (out / name).read_bytes()
    # altered or missing external_runs.csv -> exit 2, nothing written
    (only / 'external_runs.csv').write_text((out / 'external_runs.csv').read_text().replace('EX11', 'EX12', 1))
    assert main(['--root', str(root), 'experiment', 'reproduce', str(only), '--out', str(tmp_path / 'bad')]) == 2
    (only / 'external_runs.csv').unlink()
    assert main(['--root', str(root), 'experiment', 'reproduce', str(only), '--out', str(tmp_path / 'gone')]) == 2
    assert not (tmp_path / 'bad').exists() and not (tmp_path / 'gone').exists()


def test_run_without_plan_and_campaign_without_external_instances(tmp_path):
    root, _ = _external_root(tmp_path)
    out = tmp_path / 'timeout'
    config = _config(tmp_path, 'timeout.yaml', 'battery.yaml', [f'{EXT}/EX11.json', 'instances/own/OWN11.json'],
                     timeout=0.01)
    assert main(['--root', str(root), 'experiment', 'run', str(config), '--out', str(out)]) == 0
    _, ext = _rows(out / 'external_runs.csv')
    assert len(ext) == 1 and ext[0]['status'] == 'TIMEOUT' and ext[0]['valid'] == 'false'
    for key in ('cmax_seconds', 'best_bound_seconds', 'gap', 'c_proc_seconds', 'diff_vs_published'):
        assert ext[0][key] == ''
    assert ext[0]['below_published_optimal'] == 'false' and ext[0]['reference_makespan'] != ''
    _, summary = _rows(out / 'external_summary.csv')
    assert (summary[0]['n_other'], summary[0]['valid_runs'], summary[0]['c_proc_median']) == ('1', '0', '')
    # own instance only: no external artefact, no manifest key
    own = tmp_path / 'own'
    config = _config(tmp_path, 'own.yaml', 'battery.yaml', ['instances/own/OWN11.json'], timeout=0.01)
    assert main(['--root', str(root), 'experiment', 'run', str(config), '--out', str(own)]) == 0
    assert not list(own.glob('external_*')) and not (own / 'tables' / 'external.md').exists()
    manifest = json.loads((own / 'manifest.json').read_text())
    assert 'external_runs' not in manifest and not any('external' in name for name in manifest['artifacts'])


def test_below_published_optimal_is_flagged(tmp_path):
    instance = load_instance(ROOT / EXT / 'EX11.json')
    run = dict(run_id='EX11__fleet__s0', instance_path=f'{EXT}/EX11.json', method_id='fleet', seed=0,
               status='FEASIBLE')
    plan = dict(time_unit=dict(seconds_per_tick=0.01), objective=9000, best_bound=8000, gap=1 / 9,
                actions=[dict(type='PROCESS', end=8000), dict(type='PROCESS', end=9500, presence=False),
                         dict(type='MOVE', end=9000)])
    (tmp_path / 'runs' / run['run_id']).mkdir(parents=True)
    (tmp_path / 'runs' / run['run_id'] / 'plan.json').write_text(json.dumps(plan))
    ref = dict(instance_id='EX11', reference_makespan=96, reference_status='OPTIMAL')
    row = _external_row(tmp_path, run, True, instance, ref)
    assert row['c_proc_seconds'] == 80.0 and row['below_published_optimal'] == 'true'
    assert row['diff_vs_published'] == (80.0 - 96.0) / 96.0 and row['cmax_seconds'] == 90.0
    assert _external_row(tmp_path, run, True, instance, dict(ref, reference_status='FEASIBLE'))[
        'below_published_optimal'] == 'false'
