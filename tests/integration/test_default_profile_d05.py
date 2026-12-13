"""Guardrail de las demos d05 (D-05) en el camino por defecto: lee results/p14_d05_baseline/manifest.json."""
import json
from pathlib import Path
import pytest
from fms.cli import main as cli

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / 'results/p14_d05_baseline/manifest.json'


@pytest.mark.parametrize('name', ['cell_d05', 'expanded_d05'])
def test_default_profile_d05_guardrail(name, tmp_path):
    makespan_max = json.loads(MANIFEST.read_text())['guardrails'][name]['makespan_max']
    instance_path = str(ROOT / f'instances/demo/{name}.yaml')
    out = tmp_path / 'out'
    assert cli(['solve', '--instance', instance_path, '--out', str(out)]) == 0
    plan = json.loads((out / 'plan.json').read_text())
    report = json.loads((out / 'spatial_report.json').read_text())
    metrics = json.loads((out / 'metrics.json').read_text())
    certificate = json.loads((out / 'makespan_certificate.json').read_text())
    assert plan['method'] == 'operational_portfolio_search'
    assert report['executable'] is True and report['trace_status'] == 'COMPLETED'
    assert metrics['makespan'] <= makespan_max, (metrics['makespan'], makespan_max)
    assert certificate['lower_bound']['lower_bound_ticks'] > 0
    assert certificate['gap']['makespan_ticks'] == metrics['makespan']
    assert cli(['verify', '--instance', instance_path, '--plan', str(out / 'plan.json')]) == 0
