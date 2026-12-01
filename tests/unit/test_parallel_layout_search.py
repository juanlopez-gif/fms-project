"""Distinguish comparable layout bounds from incomplete heuristic observations."""
import json
from pathlib import Path

from fms.layout.config import load_config
from fms.layout.search import _primary_lower_sum, _strictly_dominated, optimize

ROOT = Path(__file__).resolve().parents[2]


def test_bounded_layout_selection_uses_only_proven_strict_domination():
    bound = {'scope': 'validated_spatial_makespan', 'lower_bound_ticks': 10,
             'instance_hash': 'a'}
    row = {'status': 'UNKNOWN', 'instance_hash': 'a', 'makespan_lower_bound': bound}
    assert _primary_lower_sum([row]) == 10
    assert _primary_lower_sum([row, {'status': 'UNKNOWN'}]) is None
    assert _primary_lower_sum([dict(row, instance_hash='b')]) is None
    assert _primary_lower_sum([dict(row, makespan_lower_bound=dict(bound, scope='fixed_routes'))]) is None
    assert _strictly_dominated(11, 10)
    assert not _strictly_dominated(10, 10)
    assert not _strictly_dominated(None, 10)


def test_adaptive_search_retains_incumbent_and_retries_unknown(tmp_path, monkeypatch):
    cfg = load_config(ROOT / 'experiments/layout.yaml')
    raw = cfg.model_dump()
    raw['evaluator'].update(profile='spatial-parallel', routing_seconds=2.0)
    raw['search']['refinement'] = dict(max_finalists=2, routing_seconds=4.0,
                                      solver_seconds=4.0, max_iterations=3)
    calls = []

    def fake_evaluate(instance, config, *args, **kwargs):
        x = instance.machines[0].position[0]
        extended = config.routing_seconds == 4
        calls.append((x, extended))
        if x == 2.5:
            objective, lower = (13 if extended else None), 10
        elif x == 3.0:
            objective, lower = (16 if extended else 14), 12
        else:
            objective, lower = 17, 15
        key = instance.content_hash()
        return dict(status='UNKNOWN' if objective is None else 'FEASIBLE', objective=objective,
                    movement=None if objective is None else 7, operational_optimal=False,
                    instance_hash=key, makespan_lower_bound=dict(scope='validated_spatial_makespan',
                        lower_bound_ticks=lower, instance_hash=key))

    monkeypatch.setattr('fms.layout.search.evaluate', fake_evaluate)
    output = tmp_path / 'layout'
    result = optimize(raw, output, ROOT)
    assert result['selected_candidate_id'] == 'left'
    assert not result['certificate']['finite_primary_proven']
    attempts = json.loads((output / 'design_attempts.json').read_text())
    assert [(r['candidate_id'],r['status']) for r in attempts[:3]] == [
        ('left','UNKNOWN'), ('center','FEASIBLE'), ('right','FEASIBLE')]
    assert [r['candidate_id'] for r in attempts if r['stage']=='refinement'] == ['left','center']
    assert next(r for r in result['design_results'] if r['candidate_id']=='center')['objective'] == 14
    assert [h['candidate_id'] for h in result['search_history']
            if h['reason']=='STRICT_PRIMARY_BOUND'] == ['right']
    assert len(calls) == len(attempts) + 2
    assert not any(extended for _,extended in calls[-2:])
    assert all(r['candidate_id']=='left' and r['selection_hash']==result['selection_hash']
               for r in result['oos_results'])
