"""CLI `fms simulate --strategy S0|S1|S2|S3` (D-04, P13-T07i) frente a run_strategy en proceso."""
import json
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.simulation.strategies import run_strategy

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances/tiny/parallel_two_jobs_d05.json'


def delays(seed, **kw):
    return dict(seed=seed, realization_key='job_sequence',
                **{k: dict(distribution='uniform', minimum=0, maximum=v) for k, v in kw.items()})


@pytest.fixture(scope='module')
def plan_path(tmp_path_factory):
    out = tmp_path_factory.mktemp('solve')
    code = main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(INSTANCE), '--out', str(out / 'o')])
    assert code == 0
    return out / 'o' / 'plan.json'


def run_cli(tmp_path, plan_path, extra, cfg=None, plan=True):
    argv = ['simulate', '--instance', str(INSTANCE)]
    if plan:
        argv += ['--plan', str(plan_path)]
    if cfg is not None:
        cfg_path = tmp_path / 'cfg.json'
        cfg_path.write_text(json.dumps(cfg))
        argv += ['--perturbations', str(cfg_path)]
    return main(argv + extra + ['--out', str(tmp_path / 'out')])


@pytest.mark.parametrize('strategy', ['S0', 'S2', 'S3'])
def test_strategy_matches_run_strategy(tmp_path, plan_path, strategy):
    cfg = delays(1, process=3)
    code = run_cli(tmp_path, plan_path, ['--strategy', strategy], cfg)
    ref = run_strategy(load_instance(INSTANCE), json.loads(plan_path.read_text()), cfg, strategy)
    assert code == 0 and ref['executable']
    receipt = json.loads((tmp_path / 'out/receipt.json').read_text())
    assert receipt['strategy'] == strategy
    assert receipt['strategy_metrics'] == ref['strategy_metrics']
    assert receipt['status'] == ref['status']
    assert (tmp_path / 'out/perturbation_bundle.json').exists()


def test_stdout_reports_strategy(tmp_path, plan_path, capsys):
    capsys.readouterr()
    code = run_cli(tmp_path, plan_path, ['--strategy', 'S2'], delays(1, process=3))
    printed = json.loads(capsys.readouterr().out)
    assert code == 0 and printed['strategy'] == 'S2' and printed['executable'] is True


def test_s1_publishes_strategy(tmp_path, plan_path):
    code = run_cli(tmp_path, plan_path, ['--strategy', 'S1'], delays(1, process=3))
    receipt = json.loads((tmp_path / 'out/receipt.json').read_text())
    assert code in (0, 4) and receipt['strategy'] == 'S1' and 'strategy_metrics' in receipt


def test_not_executable_exits_4(tmp_path, plan_path):
    cfg = delays(3, process=60)
    code = run_cli(tmp_path, plan_path, ['--strategy', 'S3'], cfg)
    ref = run_strategy(load_instance(INSTANCE), json.loads(plan_path.read_text()), cfg, 'S3')
    assert not ref['executable'] and code == 4
    assert json.loads((tmp_path / 'out/receipt.json').read_text())['status'] == ref['status']


@pytest.mark.parametrize('extra', [['--strategy', 'S0', '--replan'], ['--strategy', 'S0', '--repair'],
                                   ['--strategy', 'S0', '--checkpoint', 'x.json'],
                                   ['--strategy', 'S0', '--mode', 'policy'],
                                   ['--strategy', 's3'], ['--strategy', 'S4']])
def test_unsupported_combinations_rejected(tmp_path, plan_path, extra):
    with pytest.raises(SystemExit) as exc:
        code = run_cli(tmp_path, plan_path, extra, {})
        raise SystemExit(code)
    assert exc.value.code == 2
    assert not (tmp_path / 'out').exists() or not any((tmp_path / 'out').iterdir())


def test_strategy_without_plan_rejected(tmp_path, plan_path):
    assert run_cli(tmp_path, plan_path, ['--strategy', 'S0'], {}, plan=False) == 2
    assert not (tmp_path / 'out').exists()


def test_without_strategy_receipt_has_no_strategy_key(tmp_path, plan_path):
    run_cli(tmp_path, plan_path, [], delays(1, process=3))
    assert 'strategy' not in json.loads((tmp_path / 'out/receipt.json').read_text())
