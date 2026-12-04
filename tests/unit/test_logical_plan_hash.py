"""P12-T04: plan_hash identifies the logical plan, never wall/CPU/memory telemetry."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.simulation.spatial_replay import spatial_replay
from fms.simulation.spacetime_replay import validate_bundle, verify_bundle
from fms.validation.spacetime import PLAN_TELEMETRY_KEYS, digest, logical_plan, plan_digest
from fms.validation.spatial import verify as verify_geometry

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def feasible():
    instance = load_instance(ROOT/'instances/tiny/p5_spatial.yaml')
    old = json.loads((ROOT/'instances/regression/p5_spatial_plan.json').read_text())
    physical = spatial_replay(instance, old)
    assert physical['report']['executable']
    p = deepcopy(old)
    p.update(status='FEASIBLE', model_profile='FLEET_SPATIAL',
             approximation='circular_arm_reach; mobile_disk; finite_graph_time_orientation',
             method='reservation_decomposition',
             metadata={'bound_kind': 'trivial_nonnegative', 'stop_reason': 'work_budget', 'budget_type': 'work_units',
                       'budget_limit_units': 10, 'wall_safety_cap_hit': False, 'cp_seconds': 0.25,
                       'cpu_seconds': 1.5, 'process_peak_rss_kib': 1024,
                       'incumbent_history': [{'objective': 3, 'elapsed_seconds': 0.5}],
                       'search_attempts': [{'stage': 's', 'wall_seconds': 0.1, 'budget_seconds': 4.0,
                                            'candidate': {'runtime': 0.2, 'build_runtime': 0.1, 'objective': 3}}]},
             omitted_constraints=['full_arm_kinematics'], solver_version='synthetic-validation-fixture',
             solver_invoked=False, best_bound=0., gap=1., runtime=0., build_runtime=0.,
             effective_solver_time_limit=None, optimization_passes=[], lexicographic_optimal=False,
             trajectories=physical['trajectories']['segments'],
             validation_report={'valid': None, 'executable': False, 'scope': 'FLEET_SPATIAL', 'violations': []})
    p['converted_data'] = [row for row in p['converted_data'] if row['kind'] != 'fleet_travel']
    p['movement_objective'] = int(sum(s['end']-s['start'] for s in p['trajectories']
                                      if s['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'}))
    return instance, SpatialSolution.model_validate(p).model_dump()


def _bundle(instance, plan):
    bundle = verify_bundle(instance, plan)
    assert bundle['report']['executable'], bundle['report']
    bundle['instance'] = instance.model_dump()
    return bundle


def test_telemetry_keys_are_wall_cpu_memory_only():
    assert PLAN_TELEMETRY_KEYS
    for key in PLAN_TELEMETRY_KEYS:
        assert key.endswith(('_seconds', 'runtime', '_kib')), key
    for key in ('stop_reason', 'budget_type', 'budget_unit', 'budget_limit_units', 'budget_used_units',
                'wall_safety_cap_hit', 'bound_kind', 'plan_hash', 'source_plan_hash', 'seed_plan_hash',
                'budget_seconds', 'allowance_seconds', 'max_time_seconds', 'seconds_per_tick'):
        assert key not in PLAN_TELEMETRY_KEYS, key


def test_digest_unchanged_and_plan_digest_is_digest_of_logical_view(feasible):
    _, plan = feasible
    assert digest({'a': 1, 'b': [1, 2]}) == hashlib.sha256(b'{"a":1,"b":[1,2]}').hexdigest()
    assert plan_digest(plan) == digest(logical_plan(plan))
    assert plan_digest(plan) != digest(plan)
    assert plan_digest(SpatialSolution.model_validate(plan)) == plan_digest(plan)


@pytest.mark.parametrize('path', [
    ('runtime',), ('build_runtime',), ('metadata', 'cp_seconds'), ('metadata', 'cpu_seconds'),
    ('metadata', 'process_peak_rss_kib'), ('metadata', 'incumbent_history', 0, 'elapsed_seconds'),
    ('metadata', 'search_attempts', 0, 'wall_seconds'), ('metadata', 'search_attempts', 0, 'candidate', 'runtime'),
    ('metadata', 'search_attempts', 0, 'candidate', 'build_runtime')])
def test_telemetry_change_keeps_plan_digest(feasible, path):
    _, plan = feasible
    base = plan_digest(plan)
    mutated = deepcopy(plan)
    target = mutated
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] += 7.25
    assert digest(mutated) != digest(plan)
    assert plan_digest(mutated) == base


def test_optimization_pass_runtime_is_telemetry():
    plan = {'objective': 3, 'runtime': 1.0, 'optimization_passes': [{'status': 'OPTIMAL', 'runtime': 1.0, 'objective': 3}]}
    other = deepcopy(plan)
    other['runtime'] = other['optimization_passes'][0]['runtime'] = 9.0
    assert plan_digest(other) == plan_digest(plan)
    other['optimization_passes'][0]['objective'] = 4
    assert plan_digest(other) != plan_digest(plan)


LOGICAL = {
    'action': lambda m: m['actions'][0].update(end=m['actions'][0]['end'] + 1),
    'trajectory': lambda m: m['trajectories'][0].update(end=m['trajectories'][0]['end'] + 1),
    'objective': lambda m: m.update(objective=m['objective'] + 1),
    'status': lambda m: m.update(status='UNKNOWN'),
    'stop_reason': lambda m: m['metadata'].update(stop_reason='wall_safety_cap'),
    'budget_type': lambda m: m['metadata'].update(budget_type='wall'),
    'budget_limit': lambda m: m['metadata'].update(budget_limit_units=11),
    'nested_candidate_objective': lambda m: m['metadata']['search_attempts'][0]['candidate'].update(objective=4),
    'budget_seconds': lambda m: m['metadata']['search_attempts'][0].update(budget_seconds=5.0),
}


@pytest.mark.parametrize('case', sorted(LOGICAL))
def test_logical_change_changes_plan_digest(feasible, case):
    _, plan = feasible
    m = deepcopy(plan)
    LOGICAL[case](m)
    assert plan_digest(m) != plan_digest(plan)


def test_logical_plan_is_pure_projection(feasible):
    _, plan = feasible
    before = deepcopy(plan)
    view = logical_plan(plan)
    assert plan == before
    assert 'runtime' not in view and 'build_runtime' not in view
    # P12-T05: the validator attestation is not plan identity either.
    assert set(view) == set(plan) - {'runtime', 'build_runtime', 'execution_profile', 'validation_report'}
    for key in view:
        if key != 'metadata':
            assert view[key] == plan[key]
    meta = view['metadata']
    assert set(meta) == set(plan['metadata']) - {'cp_seconds', 'cpu_seconds', 'process_peak_rss_kib'}
    assert meta['stop_reason'] == 'work_budget' and meta['budget_type'] == 'work_units'
    assert meta['budget_limit_units'] == 10 and meta['wall_safety_cap_hit'] is False
    assert meta['incumbent_history'] == [{'objective': 3}]
    assert meta['search_attempts'] == [{'stage': 's', 'budget_seconds': 4.0, 'candidate': {'objective': 3}}]
    # A telemetry name never hides structured content.
    odd = {'metadata': {'runtime': {'objective': 3}}}
    assert logical_plan(odd) == odd


def test_bundle_stays_executable_after_runtime_only_change(feasible):
    instance, plan = feasible
    bundle = _bundle(instance, plan)
    assert bundle['report']['plan_hash'] == plan_digest(plan) == bundle['trace']['plan_hash']
    assert bundle['report']['trace_hash'] == digest(bundle['trace'])
    retimed = deepcopy(bundle)
    retimed['plan']['runtime'] = 123.0
    retimed['plan']['metadata']['cpu_seconds'] = 99.0
    assert validate_bundle(retimed).content_hash() == instance.content_hash()
    again = verify_bundle(instance, retimed['plan'])
    assert again['report']['executable']
    assert again['report']['plan_hash'] == bundle['report']['plan_hash']
    assert again['report']['trace_hash'] == bundle['report']['trace_hash']


@pytest.mark.parametrize('case', ['action', 'objective', 'stop_reason', 'budget_type'])
def test_bundle_with_altered_logical_field_is_rejected(feasible, case):
    instance, plan = feasible
    bundle = _bundle(instance, plan)
    LOGICAL[case](bundle['plan'])
    with pytest.raises(ValueError, match='evidence differs: plan_hash'):
        validate_bundle(bundle)
    geometry = verify_geometry(instance, bundle['trajectories'], plan=bundle['plan'], trace=bundle['trace'])
    assert not geometry['valid']
    assert any(v['code'] == 'PLAN_HASH' for v in geometry['violations'])


def test_bundle_hashed_with_old_full_digest_is_rejected(feasible):
    instance, plan = feasible
    bundle = _bundle(instance, plan)
    old = digest(bundle['plan'])
    assert old != bundle['report']['plan_hash']
    for part in ('report', 'trajectories', 'trace'):
        bundle[part]['plan_hash'] = old
    bundle['report']['trace_hash'] = bundle['trajectories']['trace_hash'] = digest(bundle['trace'])
    with pytest.raises(ValueError, match='evidence differs: plan_hash'):
        validate_bundle(bundle)
    geometry = verify_geometry(instance, bundle['trajectories'], plan=bundle['plan'], trace=bundle['trace'])
    assert any(v['code'] == 'PLAN_HASH' for v in geometry['violations'])
