"""P12-T06 (P-25): CLI budget flags are honoured or rejected with a message, never silently capped."""
import inspect
import json
from pathlib import Path

import pytest

from fms.cli import main as cli
from fms.routing import decomposed, mission_bounds, mission_dock_bounds, parallel, parallel_bounds
from fms.routing import parallel_missions, portfolio, spacetime_model
from fms.scheduling import fleet_model, handling_model, model_builder

ROOT = Path(__file__).resolve().parents[2]
ALVIK = str(ROOT / 'instances/demo/alvik_bottleneck.yaml')   # solver_config.max_time_seconds = 1.0
P1 = str(ROOT / 'instances/tiny/p1_single.yaml')              # default profile: processing
P5 = str(ROOT / 'instances/tiny/p5_spatial.yaml')
ITERATIVE = {'spatial-portfolio': portfolio, 'spatial-missions': parallel_missions,
             'spatial-parallel': parallel, 'spatial-decomposed': decomposed}
BOUNDS = [(parallel_bounds, 'relaxation_bound'), (mission_bounds, 'ordered_mission_bound'),
          (mission_dock_bounds, 'closed_dock_bound')]


@pytest.fixture
def no_solver(monkeypatch):
    """Rejections must happen before any planner or bound is invoked."""
    def forbidden(*args, **kwargs):
        raise AssertionError('solver invoked before argument validation')
    for module in (*ITERATIVE.values(), spacetime_model, fleet_model, handling_model, model_builder):
        monkeypatch.setattr(module, 'solve', forbidden)
    for module, name in BOUNDS:
        monkeypatch.setattr(module, name, forbidden)


def _rejected(argv, flag, capsys, out):
    assert cli(argv) == 2
    detail = json.loads(capsys.readouterr().err)['detail']
    assert flag in detail and not Path(out).exists()
    return detail


@pytest.mark.parametrize('profile', ['spatial-portfolio', 'spatial-missions', 'spatial-parallel'])
def test_bound_seconds_above_instance_cap_is_rejected(profile, tmp_path, capsys, no_solver):
    out = tmp_path / 'out'
    detail = _rejected(['solve', '--profile', profile, '--instance', ALVIK, '--routing-seconds', '1',
                        '--bound-seconds', '1.5', '--out', str(out)], 'bound-seconds', capsys, out)
    assert 'max_time_seconds' in detail and '1.5' in detail and '1.0' in detail


@pytest.mark.parametrize('value', ['nan', '-1'])
def test_bound_seconds_non_finite_or_negative_still_rejected(value, tmp_path, capsys, no_solver):
    out = tmp_path / 'out'
    _rejected(['solve', '--profile', 'spatial-portfolio', '--instance', ALVIK, '--bound-seconds', value,
               '--out', str(out)], 'bound-seconds', capsys, out)


@pytest.mark.parametrize('bound_profile', ['ordered', 'closed-docks'])
def test_solver_seconds_above_instance_cap_is_rejected_before_reading_plan(bound_profile, tmp_path, capsys,
                                                                           no_solver):
    out = tmp_path / 'certificate.json'
    detail = _rejected(['certify-missions', '--instance', ALVIK, '--plan', str(tmp_path / 'missing.json'),
                        '--solver-seconds', '1.5', '--bound-profile', bound_profile, '--out', str(out)],
                       'solver-seconds', capsys, out)
    assert 'max_time_seconds' in detail and '1.5' in detail and '1.0' in detail


@pytest.mark.parametrize('argv', [
    ['solve', '--profile', 'spatial-portfolio', '--routing-seconds', '1', '--bound-seconds', '1'],
    ['certify-missions', '--plan', 'PLAN', '--solver-seconds', '1']])
def test_value_equal_to_cap_reaches_the_bound_unchanged(argv, tmp_path, monkeypatch, capsys):
    seen = []

    def capture(instance, *, root, max_seconds, code_snapshot):
        seen.append(max_seconds)
        raise RuntimeError('BOUND_CAPTURE')
    for module, name in BOUNDS:
        monkeypatch.setattr(module, name, capture)
    (tmp_path / 'plan.json').write_text('{}')
    argv = [str(tmp_path / 'plan.json') if a == 'PLAN' else a for a in argv]
    assert cli([*argv, '--instance', ALVIK, '--out', str(tmp_path / 'out')]) == 2
    assert 'BOUND_CAPTURE' in capsys.readouterr().err and seen == [1.0]


@pytest.mark.parametrize('instance,profile', [(P1, 'processing'), (P1, 'auto'), (P1, 'handling'),
                                              (P1, 'fleet'), (P5, 'spatial-reference')])
def test_max_iterations_rejected_for_non_iterative_profiles(instance, profile, tmp_path, capsys, no_solver):
    out = tmp_path / 'out'
    _rejected(['solve', '--profile', profile, '--instance', instance, '--max-iterations', '5', '--out', str(out)],
              'max-iterations', capsys, out)


def test_max_iterations_zero_still_rejected(tmp_path, capsys, no_solver):
    assert cli(['solve', '--profile', 'spatial-portfolio', '--instance', ALVIK, '--max-iterations', '0',
                '--out', str(tmp_path / 'out')]) == 2
    assert 'max-iterations' in capsys.readouterr().err


@pytest.mark.parametrize('flag', [[], ['--max-iterations', '2']])
@pytest.mark.parametrize('profile', sorted(ITERATIVE))
def test_planner_receives_own_default_or_exact_value(profile, flag, monkeypatch, tmp_path, capsys):
    module, seen = ITERATIVE[profile], {}

    def capture(*args, **kwargs):
        seen.update(kwargs)
        raise RuntimeError('PLANNER_CAPTURE')
    default = inspect.signature(module.solve).parameters['max_iterations'].default
    monkeypatch.setattr(module, 'solve', capture)
    assert cli(['solve', '--profile', profile, '--instance', ALVIK, '--routing-seconds', '1',
                '--out', str(tmp_path / 'out'), *flag]) == 2
    assert 'PLANNER_CAPTURE' in capsys.readouterr().err
    assert seen.get('max_iterations', default) == (2 if flag else default)


@pytest.mark.parametrize('command', ['solve', 'certify-missions'])
def test_help_documents_caps_and_planner_default(command, capsys):
    with pytest.raises(SystemExit):
        cli([command, '--help'])
    text = ' '.join(capsys.readouterr().out.split())
    assert 'max_time_seconds' in text
    assert command != 'solve' or 'planner' in text.split('--max-iterations MAX_ITERATIONS')[-1].split(' --')[0]
