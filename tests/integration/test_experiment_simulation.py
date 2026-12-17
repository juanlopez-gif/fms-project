"""P14-T01b: `fms experiment run` with a `simulation` section runs D-04 strategies under seeded perturbations over
the nominal plan, re-checks each run with `fms verify-perturbation`, writes sim_runs.csv / sim_summary.csv /
tables/simulation.md, and `fms experiment reproduce` regenerates the derived files."""
import csv
import hashlib
import json
from pathlib import Path

import yaml

from fms.cli import main
from fms.experiments.battery_runner import SIM_COLUMNS, SIM_SUMMARY_COLUMNS

ROOT = Path(__file__).resolve().parents[2]
SMOKE = ROOT / 'experiments' / 'p14_simulation_smoke.yaml'


def _config(tmp_path, name='config.yaml', top=None, **simulation):
    data = yaml.safe_load(SMOKE.read_text())
    data['instances'] = ['instances/perturbations/portable_cell_d05.json']
    data['simulation']['strategies'] = ['S0', 'S2']
    data['simulation']['realization_seeds'] = [1]
    data.update(top or {})
    data['simulation'].update(simulation)
    path = tmp_path / name
    path.write_text(yaml.safe_dump(data))
    return path, data


def _csv(path):
    with open(path, newline='') as handle:
        reader = csv.DictReader(handle)
        return reader.fieldnames, list(reader)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_simulation_rows_summary_manifest_and_reproduce(tmp_path):
    config, data = _config(tmp_path)
    run = tmp_path / 'run'
    assert main(['--root', str(ROOT), 'experiment', 'run', str(config), '--out', str(run)]) == 0
    cols, rows = _csv(run / 'sim_runs.csv')
    assert tuple(cols) == SIM_COLUMNS
    assert [r['sim_run_id'] for r in rows] == ['portable_cell_d05__decomposed__s0__S0__delay_low__r1',
                                               'portable_cell_d05__decomposed__s0__S2__delay_low__r1']
    _, raw = _csv(run / 'raw_runs.csv')
    pert = run / 'perturbations' / 'delay_low__r1.json'
    assert json.loads(pert.read_text()) == dict(data['simulation']['perturbations'][0]['config'], seed=1)
    for row in rows:
        assert row['plan_run_id'] == raw[0]['run_id'] and row['plan_sha256'] == raw[0]['plan_sha256']
        assert row['variant_content_hash'] == raw[0]['variant_content_hash']
        assert row['perturbation_sha256'] == _sha(pert)
        log = (run / 'logs' / f"{row['sim_run_id']}.simulate.log").read_text()
        printed = json.JSONDecoder().raw_decode(log)[0]
        assert row['status'] == printed['status']
        assert row['executable'] == ('true' if row['simulate_exit_code'] == '0' and printed['executable']
                                     and row['verify_exit_code'] == '0' else 'false')
        if row['executable'] == 'true':
            assert row['makespan'] != '' and (run / 'sim_runs' / row['sim_run_id'] / 'receipt.json').is_file()
    scols, summary = _csv(run / 'sim_summary.csv')
    assert tuple(scols) == SIM_SUMMARY_COLUMNS
    assert [(s['strategy'], s['runs']) for s in summary] == [('S0', '1'), ('S2', '1')]
    table = (run / 'tables' / 'simulation.md').read_text()
    assert all(token in table for token in ('S0', 'S2', 'delay_low'))
    manifest = json.loads((run / 'manifest.json').read_text())
    assert manifest['sim_runs'] == 2 and manifest['simulation']['strategies'] == ['S0', 'S2']
    for rel in ('sim_runs.csv', 'sim_summary.csv', 'tables/simulation.md', 'perturbations/delay_low__r1.json'):
        assert manifest['artifacts'][rel] == _sha(run / rel)
    # reproduce regenerates sim_summary.csv and tables/simulation.md byte for byte, without re-simulating
    out = tmp_path / 'repro'
    assert main(['--root', str(ROOT), 'experiment', 'reproduce', str(run), '--out', str(out)]) == 0
    report = json.loads((out / 'reproduce.json').read_text())
    assert report['all_match'] is True
    for rel in ('sim_summary.csv', 'tables/simulation.md'):
        assert report['artifacts'][rel]['match'] is True
        assert (out / rel).read_bytes() == (run / rel).read_bytes()
    assert not any((out / sub).exists() for sub in ('sim_runs', 'perturbations', 'runs', 'instances', 'logs'))
    # tampered sim_runs.csv -> exit 2, nothing written
    (run / 'sim_runs.csv').write_text((run / 'sim_runs.csv').read_text() + 'x\n')
    bad = tmp_path / 'bad'
    assert main(['--root', str(ROOT), 'experiment', 'reproduce', str(run), '--out', str(bad)]) == 2
    assert not bad.exists()


def test_no_nominal_plan_when_the_plan_run_is_not_executable(tmp_path):
    # solve timeout far below any solve time: every plan run is TIMEOUT, so no simulation is launched
    config, _ = _config(tmp_path, top=dict(timeout_seconds=0.001))
    run = tmp_path / 'run'
    assert main(['--root', str(ROOT), 'experiment', 'run', str(config), '--out', str(run)]) == 0
    _, rows = _csv(run / 'sim_runs.csv')
    assert len(rows) == 2
    for row in rows:
        assert row['status'] == 'NO_NOMINAL_PLAN' and row['executable'] == 'false'
        assert all(row[k] == '' for k in ('simulate_exit_code', 'verify_exit_code', 'makespan',
                                          'completion_delay_sum', 'completion_delay_max', 'reconciliations',
                                          'replanifications'))
    assert not (run / 'sim_runs').exists() or not any((run / 'sim_runs').iterdir())
    _, summary = _csv(run / 'sim_summary.csv')
    assert all(s['status_counts'] == 'NO_NOMINAL_PLAN=1' and s['makespan_median'] == '' for s in summary)


def test_invalid_simulation_sections_exit_2_without_raw_runs(tmp_path):
    base = yaml.safe_load(SMOKE.read_text())['simulation']
    cases = dict(
        plan_method=dict(plan_method='missing'), strategy=dict(strategies=['S0', 'S4']),
        dup_strategy=dict(strategies=['S0', 'S0']), empty_seeds=dict(realization_seeds=[]),
        seed_key=dict(perturbations=[dict(id='p', config=dict(base['perturbations'][0]['config'], seed=3))]),
        bad_timeout=dict(timeout_seconds=0))
    for name, change in cases.items():
        config, _ = _config(tmp_path, f'{name}.yaml', **change)
        out = tmp_path / name
        assert main(['--root', str(ROOT), 'experiment', 'run', str(config), '--out', str(out)]) == 2, name
        assert not (out / 'raw_runs.csv').exists(), name


def test_without_simulation_nothing_new_is_written(tmp_path):
    data = yaml.safe_load(SMOKE.read_text())
    del data['simulation']
    data['instances'] = ['instances/tiny/parallel_two_jobs_d05.json']
    config = tmp_path / 'plain.yaml'
    config.write_text(yaml.safe_dump(data))
    run = tmp_path / 'run'
    assert main(['--root', str(ROOT), 'experiment', 'run', str(config), '--out', str(run)]) == 0
    manifest = json.loads((run / 'manifest.json').read_text())
    assert 'simulation' not in manifest and 'sim_runs' not in manifest
    assert not any(k.startswith(('sim_', 'perturbations/')) or k == 'tables/simulation.md' for k in manifest['artifacts'])
    assert not any((run / name).exists() for name in ('sim_runs.csv', 'sim_summary.csv', 'sim_runs', 'perturbations'))
