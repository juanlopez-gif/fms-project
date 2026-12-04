"""P12-T07: search mode of the production seed (first_solution vs to_limit)."""
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.routing import decomposed

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope='module')
def tiny():
    return load_instance(ROOT / 'instances/tiny/p6_joint.json')


def _seed(instance, **kw):
    return decomposed.production_seed(instance, root=None, **kw)


def _assignment(result):
    return sorted((a['operation_id'], a['machine_id']) for a in result['assignments'])


def test_constants():
    assert decomposed.SEED_SEARCH in ('first_solution', 'to_limit')
    assert decomposed.SEED_LIMIT_SECONDS == 5.0


def test_both_arms_feasible_and_to_limit_not_worse(tiny):
    first = _seed(tiny, max_seconds=30.0, search='first_solution')
    limit = _seed(tiny, max_seconds=30.0, search='to_limit')
    for r in (first, limit):
        assert r['metadata']['status'] in ('FEASIBLE', 'OPTIMAL')
        assert r['actions'] and r['assignments']
        assert 'relaxation' in r['metadata']['purpose']
    assert limit['metadata']['objective'] <= first['metadata']['objective']


def test_metadata_records_search_and_effective_limit(tiny):
    first = _seed(tiny, max_seconds=30.0, search='first_solution')['metadata']
    limit = _seed(tiny, max_seconds=30.0, search='to_limit')['metadata']
    assert first['seed_search'] == 'first_solution'
    assert first['seed_limit_seconds'] == min(tiny.solver_config.max_time_seconds, 30.0)
    assert limit['seed_search'] == 'to_limit'
    assert limit['seed_limit_seconds'] == decomposed.SEED_LIMIT_SECONDS


def test_to_limit_with_smaller_max_seconds_uses_max_seconds(tiny):
    meta = _seed(tiny, max_seconds=0.5, search='to_limit')['metadata']
    assert meta['seed_limit_seconds'] == 0.5


def test_first_solution_keeps_main_parameters(tiny, monkeypatch):
    seen = {}
    real = decomposed.budgeted_solve

    def spy(solver, model, root=None):
        seen['stop'] = solver.parameters.stop_after_first_solution
        seen['det'] = solver.parameters.max_deterministic_time
        return real(solver, model, root=root)
    monkeypatch.setattr(decomposed, 'budgeted_solve', spy)
    _seed(tiny, max_seconds=30.0, search='first_solution')
    assert seen == dict(stop=True, det=min(tiny.solver_config.max_time_seconds, 30.0))
    _seed(tiny, max_seconds=30.0, search='to_limit')
    assert seen == dict(stop=False, det=decomposed.SEED_LIMIT_SECONDS)


def test_invalid_search_raises_before_building(tiny, monkeypatch):
    def boom(*a, **k):
        raise AssertionError('model must not be built')
    monkeypatch.setattr(decomposed, 'build_model', boom)
    with pytest.raises(ValueError):
        _seed(tiny, max_seconds=1.0, search='bogus')


@pytest.mark.parametrize('arm', ['first_solution', 'to_limit'])
def test_none_follows_module_default_at_call_time(tiny, monkeypatch, arm):
    monkeypatch.setattr(decomposed, 'SEED_SEARCH', arm)
    assert _seed(tiny, max_seconds=30.0)['metadata']['seed_search'] == arm


@pytest.mark.parametrize('arm', ['first_solution', 'to_limit'])
def test_each_arm_is_deterministic(tiny, arm):
    a = _seed(tiny, max_seconds=30.0, search=arm)
    b = _seed(tiny, max_seconds=30.0, search=arm)
    assert _assignment(a) == _assignment(b)
    assert a['metadata']['objective'] == b['metadata']['objective']
    assert a['actions'] == b['actions']


def test_to_limit_respects_fixed_modes(tiny):
    free = _seed(tiny, max_seconds=30.0, search='to_limit')
    modes = dict(_assignment(free))
    fixed = _seed(tiny, max_seconds=30.0, search='to_limit', fixed_modes=modes)
    assert fixed['metadata']['seed_search'] == 'to_limit'
    assert fixed['metadata']['status'] in ('FEASIBLE', 'OPTIMAL')
    assert dict(_assignment(fixed)) == modes
    op = next(iter(modes))
    with pytest.raises(ValueError):
        _seed(tiny, max_seconds=30.0, search='to_limit', fixed_modes={op: 'no-such-machine'})
