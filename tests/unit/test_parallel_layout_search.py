"""Distinguish comparable layout bounds from incomplete heuristic observations."""
import json
from pathlib import Path

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.layout import cache
from fms.layout.candidates import apply_candidate, scenario_identity
from fms.layout.config import load_config
from fms.layout.evaluator import evaluate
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


@pytest.mark.parametrize('alias', ['copy', 'renamed', 'overwritten_position', 'reordered', 'signed_zero'])
def test_heldout_duplicate_is_rejected_even_under_a_new_path(tmp_path, monkeypatch, alias):
    source = ROOT/'instances/tiny/parallel_two_jobs.json'
    design = tmp_path/'design.json'
    heldout = tmp_path/'heldout.json'
    design.write_bytes(source.read_bytes())
    cfg = load_config(ROOT/'experiments/parallel_layout_uniform.yaml').model_dump()
    if alias == 'copy':
        heldout.write_bytes(source.read_bytes())
    elif alias == 'renamed':
        altered = json.loads(source.read_text())
        altered['instance_id'] += '-renamed'
        altered['solver_config']['random_seed'] += 1
        altered['seeds']['solver'] = altered['solver_config']['random_seed']
        heldout.write_text(json.dumps(altered))
    elif alias == 'overwritten_position':
        moved = apply_candidate(load_instance(source), cfg['candidates'][2])
        heldout.write_text(moved.model_dump_json())
    else:
        altered = json.loads(source.read_text())
        if alias == 'reordered':
            for group in ('arms', 'docks', 'buffers', 'vehicles', 'jobs'):
                altered[group].reverse()
        else:
            assert altered['vehicles'][0]['initial_yaw'] == 0
            altered['vehicles'][0]['initial_yaw'] = -0.0
        heldout.write_text(json.dumps(altered))
    cfg['scenarios'][0]['instance'] = str(design)
    cfg['scenarios'][1]['instance'] = str(heldout)
    cfg['candidates'] = cfg['candidates'][:1]
    calls = []

    def design_only(instance, *args, **kwargs):
        calls.append(instance.instance_id)
        return dict(status='FEASIBLE', objective=38, movement=36, operational_optimal=False)

    monkeypatch.setattr('fms.layout.search.evaluate', design_only)
    with pytest.raises(ValueError, match='byte-identical|duplicates the physical|duplicates an evaluated'):
        optimize(cfg, tmp_path/'layout', ROOT)
    assert len(calls) == (0 if alias=='copy' else 1)


def test_scenario_identity_preserves_the_physical_operation_sequence():
    original = load_instance(ROOT/'instances/demo/cell.yaml')
    revised = original.model_dump()
    job = next(job for job in revised['jobs'] if len(job['operations']) >= 2)
    job['operations'].reverse()
    earlier = scenario_identity(original)
    assert scenario_identity(Instance.model_validate(revised)) != earlier


@pytest.mark.parametrize(('profile', 'method'), [
    ('spatial-parallel', 'parallel_reservation_search'),
    ('spatial-missions', 'mission_reservation_search'),
])
def test_layout_cache_preserves_the_certified_ranking_bound(tmp_path, profile, method):
    instance = load_instance(ROOT/'instances/tiny/parallel_two_jobs.json')
    evaluator = dict(profile=profile, solver_seconds=5.0, routing_seconds=10.0,
                     max_iterations=3, workers=1, seed=0, bound_seconds=2.0)
    cold = evaluate(instance, evaluator, ROOT, tmp_path)
    warm = evaluate(instance, evaluator, ROOT, tmp_path)
    assert cold['status'] == warm['status'] == 'FEASIBLE'
    assert cold['method'] == warm['method'] == method
    assert cold['additional_relaxation']['solver']['invoked']
    assert cold['additional_relaxation']['lower_bound_ticks'] > cold['makespan_lower_bound']['lower_bound_ticks']
    assert cold['cache_key'] == warm['cache_key'] and warm['cache_hit']
    assert warm['makespan_lower_bound']['lower_bound_ticks'] == cold['makespan_lower_bound']['lower_bound_ticks']
    assert warm['makespan_certificate'] == cold['makespan_certificate']
    assert cold['incumbent_history'] and not warm['incumbent_history']
    assert warm['evidence']==cold['evidence']
    assert warm['validated_plan_hash']
    assert 'historical' in warm['original_execution_scope']
    assert warm['solver_runtime'] == warm['bound_solver_seconds'] == 0
    assert warm['planning_wall_seconds'] == 0
    assert cold['solver_runtime'] > 0 and cold['planning_wall_seconds'] > cold['solver_runtime']


def test_disk_cache_cannot_certify_optimality_or_cross_solver_profiles(tmp_path):
    from fms.layout.config import EvaluatorConfig
    from fms.layout.evaluator import configured_instance

    instance = load_instance(ROOT/'instances/tiny/layout_design_center.json')
    evaluator = EvaluatorConfig()
    cold = evaluate(instance, evaluator, ROOT, tmp_path)
    assert cold['operational_optimal']
    assert cache.load(tmp_path, cold['cache_key'], configured_instance(instance, evaluator),
                      cold['code_snapshot'], expected_method='parallel_reservation_search') is None
    warm = evaluate(instance, evaluator, ROOT, tmp_path)
    assert warm['cache_hit'] and warm['objective'] == cold['objective']
    assert not warm['operational_optimal'] and not warm['primary_optimal']
    assert not warm['optimization_passes']
    assert warm['best_bound'] is warm['gap'] is None
    assert warm['solver_status'] == 'CACHED_FEASIBILITY_ONLY'


@pytest.mark.parametrize('kind', ['handling', 'fleet'])
def test_directed_travel_tables_are_keyed_by_endpoints(kind):
    raw = load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump()
    start, middle, end = raw['layout']['source_dock_id'], raw['machines'][0]['dock'], raw['layout']['sink_dock_id']
    if kind == 'handling':
        table = [dict(origin_dock_id=a, destination_dock_id=b, duration=2.) for a,b in [(start,middle),(middle,end)]]
    else:
        table = [dict(vehicle_id=raw['vehicles'][0]['id'], mode='loaded', origin=dict(kind='dock',id=a),
                      destination=dict(kind='dock',id=b), duration=20.) for a,b in [(start,middle),(middle,end)]]
    raw[kind+'_transport'] = dict(travel_times=table)
    physical = scenario_identity(Instance.model_validate(raw))
    table.reverse()
    assert scenario_identity(Instance.model_validate(raw)) == physical
    table[0]['duration'] += 1.
    assert scenario_identity(Instance.model_validate(raw)) != physical


@pytest.mark.parametrize('group', ['docks', 'parking_slots'])
def test_only_constrained_headings_use_their_tolerance(group):
    raw = load_instance(ROOT/'instances/perturbations/portable_cell.json').model_dump()
    site = raw[group][0]
    site.update(yaw=None, yaw_tolerance=0.)
    from fms.experiments.scenarios import resource_signature
    initial = Instance.model_validate(raw)
    free = scenario_identity(initial)
    site['yaw_tolerance'] = 0.3
    changed = Instance.model_validate(raw)
    assert scenario_identity(changed) == free
    assert resource_signature(changed) == resource_signature(initial)
    site['yaw'] = 0.
    constrained = scenario_identity(Instance.model_validate(raw))
    site['yaw_tolerance'] = 0.
    assert scenario_identity(Instance.model_validate(raw)) not in (free, constrained)
