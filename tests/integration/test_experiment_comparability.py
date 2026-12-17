"""P14-T03: `fms experiment run` records the effective budget of every run (budget_seconds, budget_iterations) and
writes comparability.csv + tables/comparability.md with a per-instance verdict; `fms experiment reproduce`
regenerates them from raw_runs.csv alone."""
import csv
import json
import shutil
from pathlib import Path

import yaml

from fms.cli import main

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = 'instances/tiny/p6_joint_d05.json'


def _run(tmp_path, name, methods):
    config = tmp_path / f'{name}.yaml'
    config.write_text(yaml.safe_dump(dict(
        schema_version='1', experiment_id=f't03_{name}', battery='experiments/p14_battery.yaml', instances=[INSTANCE],
        methods=methods, seeds=[0], timeout_seconds=300)))
    out = tmp_path / name
    assert main(['--root', str(ROOT), 'experiment', 'run', str(config), '--out', str(out)]) == 0
    with open(out / 'comparability.csv', newline='') as handle:
        rows = list(csv.DictReader(handle))
    with open(out / 'raw_runs.csv', newline='') as handle:
        raw = list(csv.DictReader(handle))
    return out, rows, raw


def test_equal_budgets_are_comparable_and_reproduced(tmp_path):
    out, rows, raw = _run(tmp_path, 'equal', [
        dict(id='decomposed', profile='spatial-decomposed', routing_seconds=20, max_iterations=3),
        dict(id='portfolio', profile='spatial-portfolio', portfolio_strategy='portfolio', routing_seconds=20,
             max_iterations=3)])
    assert [(r['budget_seconds'], r['budget_iterations']) for r in raw] == [('20.0', '3'), ('20.0', '3')]
    assert [(r['method_id'], r['verdict'], r['reasons']) for r in rows] == [
        ('decomposed', 'COMPARABLE', ''), ('portfolio', 'COMPARABLE', '')]
    assert all(r['runs'] == '1' and r['wall_seconds_max'] != '' for r in rows)
    text = (out / 'tables' / 'comparability.md').read_text()
    assert 'Semillas: 0' in text and INSTANCE in text and 'COMPARABLE' in text
    manifest = json.loads((out / 'manifest.json').read_text())
    assert {'comparability.csv', 'tables/comparability.md'} <= set(manifest['artifacts'])
    only = tmp_path / 'only'
    only.mkdir()
    for name in ('manifest.json', 'raw_runs.csv'):
        shutil.copy(out / name, only / name)
    again = tmp_path / 'again'
    assert main(['--root', str(ROOT), 'experiment', 'reproduce', str(only), '--out', str(again)]) == 0
    report = json.loads((again / 'reproduce.json').read_text())
    assert report['all_match'] is True and report['artifacts']['comparability.csv']['match'] is True
    assert report['artifacts']['tables/comparability.md']['match'] is True
    assert (again / 'comparability.csv').read_bytes() == (out / 'comparability.csv').read_bytes()


def test_default_budgets_are_not_comparable(tmp_path):
    _, rows, raw = _run(tmp_path, 'default', [
        dict(id='decomposed', profile='spatial-decomposed'),
        dict(id='portfolio', profile='spatial-portfolio', portfolio_strategy='portfolio')])
    budgets = {r['method_id']: (float(r['budget_seconds']), r['budget_iterations']) for r in raw}
    assert budgets['decomposed'][1] == '3' and budgets['portfolio'][1] == '8'
    assert budgets['decomposed'][0] == budgets['portfolio'][0] > 0
    assert {(r['verdict'], r['reasons']) for r in rows} == {('NOT_COMPARABLE', 'UNEQUAL_ITERATION_BUDGET')}
