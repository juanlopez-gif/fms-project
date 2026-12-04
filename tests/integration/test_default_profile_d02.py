"""P12-T08 (P-05): las demos declaran como perfil por defecto el método de producción congelado en D-02."""
import json
import re
from pathlib import Path

import pytest

from fms.cli import main as cli
from fms.domain.schemas import load_instance
from fms.routing import decomposed, portfolio

ROOT = Path(__file__).resolve().parents[2]
D02 = json.loads((ROOT / 'docs/decisions/D-02-metodo-produccion.json').read_text())
METHOD = D02['production_research_method']
CELL = str(ROOT / 'instances/demo/cell.yaml')


@pytest.mark.parametrize('name', ['cell', 'expanded'])
def test_demo_default_profile_is_d02_method(name):
    assert D02['frozen'] is True
    assert load_instance(ROOT / f'instances/demo/{name}.yaml').default_solver_profile == METHOD['profile']


def test_d02_strategy_is_cli_default_strategy():
    src = (ROOT / 'src/fms/cli.py').read_text()
    assert re.search(r"policy=args\.portfolio_strategy or '([a-z_]+)'", src).group(1) == METHOD['portfolio_strategy']


def test_instance_without_default_profile_stays_processing():
    assert load_instance(ROOT / 'instances/tiny/p1_single.yaml').default_solver_profile == 'processing'


def test_explicit_profile_overrides_instance_default(monkeypatch, tmp_path):
    calls = []

    def fake(name):
        def stop(*a, **k):
            calls.append(name)
            raise RuntimeError('stop')
        return stop
    monkeypatch.setattr(decomposed, 'solve', fake('decomposed'))
    monkeypatch.setattr(portfolio, 'solve', fake('portfolio'))
    cli(['solve', '--instance', CELL, '--profile', 'spatial-decomposed', '--out', str(tmp_path / 'a')])
    assert calls == ['decomposed']
    cli(['solve', '--instance', CELL, '--out', str(tmp_path / 'b')])
    assert calls == ['decomposed', 'portfolio']


def test_portfolio_strategy_rejected_for_other_profile(capsys, tmp_path):
    rc = cli(['solve', '--instance', CELL, '--profile', 'spatial-decomposed',
              '--portfolio-strategy', 'portfolio', '--out', str(tmp_path / 'c')])
    assert rc != 0
