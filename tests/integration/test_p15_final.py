"""P15-T12a: frozen protocol of the final paired evaluation (experiments/p15_final.yaml) and the
method.budget_selection mode of tools/p15_baseline/run.py (`fms solve --budget-seconds W --decision both`).

(a) the protocol loads and copies battery, seeds, wall caps and p4w1 of experiments/p15_baseline.yaml;
(b) the command for budget_selection carries --budget-seconds and --decision and none of --profile,
    --routing-seconds, --max-iterations, --bound-seconds; the baseline command is unchanged;
(c) a row is built from a budget_selection.json (fixture): only the certified winning bound is named and
    enters best_bound; the uncertified analytic relaxation is kept apart; no selection gives null fields;
(d) a short end-to-end run of the runner in budget-seconds mode gives a complete, executable row.
"""
import importlib.util
import json
from pathlib import Path

import pytest
import yaml
from fms.domain.schemas import load_instance

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / 'experiments/p15_final.yaml'
BASELINE = ROOT / 'experiments/p15_baseline.yaml'
TOOL = ROOT / 'tools/p15_baseline/run.py'
_spec = importlib.util.spec_from_file_location('p15_final_run', TOOL)
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)

TINY = 'instances/tiny/p6_joint_d05.json'


def test_final_protocol_pairs_with_baseline_for_budget_seconds():
    final = runner.load_protocol(FINAL)
    base = runner.load_protocol(BASELINE)
    assert final['paired_with'] == 'experiments/p15_baseline.yaml'
    assert final['method']['budget_selection'] == {'decision': 'both'}
    assert final['method'].get('profile', 'auto') == 'auto' and not final['method'].get('portfolio_strategy')
    assert [(e['path'], e['content_hash']) for e in final['instances']] == \
        [(e['path'], e['content_hash']) for e in base['instances']]
    for entry in final['instances']:
        assert load_instance(ROOT / entry['path']).content_hash() == entry['content_hash'], entry['path']
    assert final['seeds'] == base['seeds']
    assert [b['wall_seconds'] for b in final['budgets']] == [30, 300, 1800]
    assert [b['wall_cap_seconds'] for b in final['budgets']] == [b['wall_cap_seconds'] for b in base['budgets']]
    for budget in final['budgets']:
        assert not {'routing_seconds', 'max_iterations', 'bound_seconds_max'} & set(budget)
    assert (final['processes'], final['workers_per_process']) == (base['processes'], base['workers_per_process'])
    assert final.get('solver_workers', 1) == 1
    assert runner.row_fields(final) == runner.ROW_FIELDS + runner.BUDGET_FIELDS
    assert runner.row_fields(base) == runner.ROW_FIELDS
    cost = final['cost']
    assert cost['runs'] == 72
    assert cost['estimated_total_seconds'] <= cost['worst_case_seconds'] <= 86400
    assert final['processes'] * cost['peak_memory_mb_per_process'] <= 10240
    for h in ('H15-1', 'H15-2'):
        assert len(final['analysis']['hypotheses'][h].split()) >= 10


def test_budget_selection_rejects_engine_chosen_limits(tmp_path):
    protocol = yaml.safe_load(FINAL.read_text())
    protocol['budgets'][0]['routing_seconds'] = 21.0  # the budget-seconds engine chooses it
    path = tmp_path / 'bad.yaml'
    path.write_text(yaml.safe_dump(protocol))
    with pytest.raises(ValueError, match='chosen by the budget selection'):
        runner.load_protocol(path)
    protocol = yaml.safe_load(FINAL.read_text())
    protocol['method']['profile'] = 'spatial-portfolio'
    path.write_text(yaml.safe_dump(protocol))
    with pytest.raises(ValueError, match='profile auto'):
        runner.load_protocol(path)


def test_budget_seconds_command_and_unchanged_baseline_command():
    final = runner.load_protocol(FINAL)
    args, max_iterations, bound_seconds = runner.solve_arguments(
        final['method'], final['budgets'][1], 30.0, Path('v.json'), Path('w'))
    assert args == ['solve', '--instance', 'v.json', '--out', 'w', '--budget-seconds', '300.0', '--decision', 'both',
                    '--stage-profile']
    for flag in ('--profile', '--routing-seconds', '--max-iterations', '--bound-seconds', '--portfolio-strategy'):
        assert flag not in args
    assert max_iterations is None and bound_seconds is None
    base = runner.load_protocol(BASELINE)
    args, max_iterations, bound_seconds = runner.solve_arguments(
        base['method'], base['budgets'][0], 30.0, Path('v.json'), Path('w'))
    assert args == ['solve', '--profile', 'spatial-portfolio', '--instance', 'v.json', '--out', 'w',
                    '--routing-seconds', '21.0', '--max-iterations', '30', '--bound-seconds', '3.0',
                    '--portfolio-strategy', 'portfolio', '--stage-profile']
    assert '--budget-seconds' not in args
    assert (max_iterations, bound_seconds) == (30, 3.0)


def _selection(bound_winner='certified_bound', certified=True):
    return {
        'schema_version': '1', 'table_version': 'p15-t10a-v1', 'budget_wall_seconds': 30.0, 'decision': 'both',
        'wall_tolerance_fraction': 0.2,
        'stages': [
            {'name': 'spatial_portfolio', 'kind': 'plan', 'ran': True, 'nominal_seconds': 23.222,
             'budget_limit_units': 127721, 'max_iterations': 30, 'executable': True, 'objective': 152},
            {'name': 'certified_bound', 'kind': 'bound', 'ran': True, 'certified': certified,
             'lower_bound_ticks': 48 if certified else None, 'bound_name': 'machine_window' if certified else None},
            {'name': 'analytic_relaxation', 'kind': 'bound', 'ran': True, 'certified': False,
             'lower_bound_ticks': 60, 'bound_name': 'analytic_route_mode_dp'}],
        'winner': {'plan': 'spatial_portfolio', 'bound': bound_winner},
        'gap': {'value': (152 - 48) / 152, 'bound_name': 'machine_window'} if bound_winner else None}


def test_row_fields_from_budget_selection_fixture():
    fields = runner.selection_fields(_selection(), 30, 'both')
    assert set(runner.BUDGET_FIELDS) <= set(fields)
    assert fields['budget_seconds'] == 30 and fields['decision'] == 'both'
    assert fields['budget_table_version'] == 'p15-t10a-v1'
    assert (fields['winner_plan'], fields['winner_bound']) == ('spatial_portfolio', 'certified_bound')
    assert (fields['certified_lower_bound'], fields['certified_bound_name']) == (48, 'machine_window')
    # the uncertified relaxation (even if larger) is kept apart and never becomes the certified bound
    assert (fields['uncertified_lower_bound'], fields['uncertified_bound_name']) == (60, 'analytic_route_mode_dp')
    assert fields['selected_routing_seconds'] == 23.222 and fields['selected_max_iterations'] == 30
    assert fields['wall_tolerance_seconds'] == pytest.approx(36.0)
    none = runner.selection_fields(_selection(bound_winner=None, certified=False), 30, 'both')
    assert none['winner_bound'] is None and none['certified_lower_bound'] is None
    assert none['certified_bound_name'] is None and none['selection_gap'] is None
    missing = runner.selection_fields(None, 30, 'both')  # fms exit 2: no budget_selection.json
    assert (missing['budget_seconds'], missing['decision']) == (30, 'both')
    assert all(missing[k] is None for k in runner.BUDGET_FIELDS if k not in ('budget_seconds', 'decision'))


def test_runner_budget_seconds_row_end_to_end(tmp_path):
    instance = load_instance(ROOT / TINY)
    protocol = dict(
        schema_version='1', protocol_id='test_final', method=dict(budget_selection=dict(decision='both')),
        instances=[dict(path=TINY, content_hash=instance.content_hash())], seeds=[0],
        budgets=[dict(wall_seconds=3, wall_cap_seconds=120)], processes=1)
    path = tmp_path / 'protocol.yaml'
    path.write_text(yaml.safe_dump(protocol))
    out = tmp_path / 'out'
    assert runner.main(['--protocol', str(path), '--out', str(out), '--root', str(ROOT)]) == 0
    rows = [json.loads(line) for line in (out / 'runs.jsonl').read_text().splitlines()]
    assert len(rows) == 1
    row = rows[0]
    assert set(runner.ROW_FIELDS + runner.BUDGET_FIELDS) <= set(row)
    assert runner.row_complete(out / 'runs' / f'{row["run_id"]}.json', runner.row_fields(protocol))
    assert not runner.row_complete(out / 'runs' / f'{row["run_id"]}.json', runner.ROW_FIELDS + ('absent',))
    assert row['executable'] is True and row['verify_exit_code'] == 0 and type(row['makespan']) is int
    assert row['budget_seconds'] == 3 and row['decision'] == 'both'
    selection = json.loads((out / 'work' / row['run_id'] / 'budget_selection.json').read_text())
    assert row['budget_table_version'] == selection['table_version']
    plan_stage = next(s for s in selection['stages'] if s['name'] == 'spatial_portfolio')
    assert row['budget_limit_units'] == plan_stage['budget_limit_units']
    assert row['routing_seconds'] == plan_stage['nominal_seconds']
    assert row['max_iterations'] == plan_stage['max_iterations'] and row['bound_seconds'] is None
    assert row['best_bound'] == row['certified_lower_bound']
    assert row['bound_method'] == row['certified_bound_name']
    if row['certified_lower_bound'] is not None:
        assert row['certified_bound_name'] and row['certified_lower_bound'] <= row['makespan']
        assert row['gap'] == pytest.approx((row['makespan'] - row['certified_lower_bound']) / row['makespan'])
    else:
        assert row['gap'] is None
    manifest = json.loads((out / 'manifest.json').read_text())
    assert manifest['budget_table_version'] == selection['table_version']
    assert manifest['budget_selection'] == {'decision': 'both'}
