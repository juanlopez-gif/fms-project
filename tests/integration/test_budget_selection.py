"""P15-T10a: budget-driven stage selection in `fms solve --budget-seconds W --decision D`."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.routing import budget_selection
from fms.validation.bound_certificate import gap, verify_certificate
from fms.validation.spacetime import verify as verify_spatial

ROOT = Path(__file__).resolve().parents[2]
PORTABLE = ROOT / 'instances/perturbations/portable_cell_d05.json'
UNSUPPORTED = ROOT / 'instances/tiny/p1_single.yaml'
W = 4.0


def _solve(out, *extra):
    return main(['--root', str(ROOT), 'solve', '--instance', str(PORTABLE), '--out', str(out), *extra])


@pytest.fixture(scope='module')
def both_run(tmp_path_factory):
    out = tmp_path_factory.mktemp('budget') / 'both'
    assert _solve(out, '--budget-seconds', str(W), '--decision', 'both') == 0
    return out, json.loads((out / 'budget_selection.json').read_text())


def test_schema_and_stage_budgets(both_run):
    _, sel = both_run
    assert sel['schema_version'] == '1' and sel['table_version'] == budget_selection.TABLE_VERSION
    assert sel['budget_wall_seconds'] == W and sel['decision'] == 'both'
    assert 0 <= sel['wall_tolerance_fraction'] <= 0.25
    names = [s['name'] for s in sel['stages']]
    assert len(names) == len(set(names))
    assert all(s['kind'] in {'plan', 'bound'} and isinstance(s['ran'], bool) and isinstance(s['status'], str)
               and s['budget_wall_seconds'] >= 0 for s in sel['stages'])
    assert sum(s['budget_wall_seconds'] for s in sel['stages'] if s['ran']) <= W
    plan = budget_selection.stage(sel, sel['winner']['plan'])
    assert plan['kind'] == 'plan' and plan['ran'] and isinstance(plan['budget_limit_units'], int)


def test_published_plan_is_the_verified_winner(both_run):
    out, sel = both_run
    instance = load_instance(PORTABLE)
    plan = json.loads((out / 'plan.json').read_text())
    report = json.loads((out / 'spatial_report.json').read_text())
    winner = budget_selection.stage(sel, sel['winner']['plan'])
    assert winner['plan_hash'] == report['plan_hash'] and winner['objective'] == plan['objective']
    assert verify_spatial(instance, plan)['valid']
    assert plan['metadata']['budget_limit_units'] == winner['budget_limit_units']


def test_only_the_certified_bound_wins_and_names_the_gap(both_run):
    out, sel = both_run
    instance = load_instance(PORTABLE)
    bound = budget_selection.stage(sel, sel['winner']['bound'])
    assert bound['certified'] is True
    cert = json.loads((out / bound['certificate']).read_text())
    assert verify_certificate(instance, cert)['valid'] and cert['lower_bound_ticks'] == bound['lower_bound_ticks']
    analytic = budget_selection.stage(sel, budget_selection.ANALYTIC_STAGE)
    # The uncertified analytic relaxation is listed but never wins: the bound winner is the certified stage.
    assert analytic['certified'] is False and sel['winner']['bound'] == budget_selection.CERTIFIED_STAGE
    plan = budget_selection.stage(sel, sel['winner']['plan'])
    assert sel['gap'] == gap(plan['objective'], bound['lower_bound_ticks'], bound['bound_name'])


def test_bound_decision_needs_no_plan(tmp_path):
    out = tmp_path / 'bound'
    assert _solve(out, '--budget-seconds', str(W), '--decision', 'bound') == 0
    sel = json.loads((out / 'budget_selection.json').read_text())
    assert sel['winner']['plan'] is None and not (out / 'plan.json').exists()
    assert budget_selection.stage(sel, sel['winner']['bound'])['certified'] is True


def test_instance_without_certificate_reports_honestly(tmp_path):
    out = tmp_path / 'none'
    assert main(['--root', str(ROOT), 'solve', '--instance', str(UNSUPPORTED), '--out', str(out),
                 '--budget-seconds', str(W), '--decision', 'bound']) == 3
    sel = json.loads((out / 'budget_selection.json').read_text())
    assert sel['winner']['bound'] is None and sel['gap'] is None
    assert budget_selection.stage(sel, budget_selection.CERTIFIED_STAGE)['status'] == 'UNSUPPORTED'


@pytest.mark.parametrize('decision', ['plan', 'both'])
def test_plan_on_instance_without_spatial_model_is_rejected(tmp_path, capsys, decision):
    out = tmp_path / 'nospatial'
    assert main(['--root', str(ROOT), 'solve', '--instance', str(UNSUPPORTED), '--out', str(out),
                 '--budget-seconds', str(W), '--decision', decision]) == 2
    assert 'needs a spatial instance' in capsys.readouterr().err
    assert not (out / 'budget_selection.json').exists()


@pytest.mark.parametrize('extra', [
    ['--budget-seconds', '30', '--routing-seconds', '5'],
    ['--budget-seconds', '30', '--max-iterations', '3'],
    ['--budget-seconds', '30', '--bound-seconds', '1'],
    ['--budget-seconds', '30', '--portfolio-strategy', 'lns'],
    ['--budget-seconds', '30', '--profile', 'spatial-portfolio'],
    ['--budget-seconds', '30', '--profile', 'spatial-decomposed'],
    ['--budget-seconds', '0'], ['--budget-seconds', '-5'], ['--budget-seconds', 'nan'], ['--budget-seconds', 'inf'],
    ['--decision', 'plan'],
])
def test_rejected_combinations(tmp_path, extra):
    out = tmp_path / 'rejected'
    assert _solve(out, *extra) == 2
    assert not (out / 'budget_selection.json').exists()


def test_unknown_decision_is_rejected(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _solve(tmp_path / 'x', '--budget-seconds', '30', '--decision', 'everything')
    assert exc.value.code == 2


def test_selection_is_a_pure_function_of_budget_decision_and_structure():
    instance = load_instance(PORTABLE)
    first = budget_selection.select(30, 'both', instance)
    assert first == budget_selection.select(30, 'both', instance)
    assert first['rule']['missions'] == budget_selection.missions(instance)
    plan = budget_selection.stage(first, budget_selection.PLAN_STAGE)
    assert plan['nominal_seconds'] == budget_selection.nominal_seconds(plan['budget_wall_seconds'],
                                                                       budget_selection.missions(instance))


def test_same_budget_same_plan_across_hash_seeds(tmp_path):
    hashes, selections = [], []
    for seed in ('0', '1'):
        out = tmp_path / f'seed{seed}'
        env = dict(os.environ, PYTHONHASHSEED=seed)
        proc = subprocess.run([sys.executable, '-m', 'fms.cli', '--root', str(ROOT), 'solve', '--instance',
                               str(PORTABLE), '--out', str(out), '--budget-seconds', str(W), '--decision', 'plan'],
                              env=env, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout)['budget_selection'] == str(out / 'budget_selection.json')
        sel = json.loads((out / 'budget_selection.json').read_text())
        hashes.append(json.loads((out / 'spatial_report.json').read_text())['plan_hash'])
        selections.append((sel['table_version'], sel['winner'],
                           [(s['name'], s['ran'], s.get('budget_limit_units'), s['budget_wall_seconds'])
                            for s in sel['stages']]))
    assert hashes[0] == hashes[1] and selections[0] == selections[1]
