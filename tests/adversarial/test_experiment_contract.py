"""Independent contracts for paired operational experiments and local dispatch."""
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.experiments.local import dispatch
from fms.simulation.spacetime_replay import validate_bundle

ROOT = Path(__file__).parents[2]


def test_fully_local_spatial_dispatch_uses_no_cp_and_is_independently_executable(monkeypatch):
    from ortools.sat.python import cp_model
    def forbidden(*args, **kwargs):
        raise AssertionError('fully local dispatch invoked CP-SAT')
    monkeypatch.setattr(cp_model.CpSolver, 'solve', forbidden)
    monkeypatch.setattr(cp_model.CpSolver, 'Solve', forbidden)
    instance = load_instance(ROOT / 'instances/tiny/p6_joint_d05.json')
    result = dispatch(instance, root=ROOT, code_snapshot='0' * 64, max_seconds=5,
                      admission='local', arms='local')
    assert result['status'] == 'FEASIBLE' and result['executable']
    assert result['objective'] == 12 and result['movement'] == 4
    assert result['plan']['method'] == 'local_dispatch'
    assert not result['plan']['solver_invoked']
    assert not result['plan']['lexicographic_optimal']
    assert result['plan']['best_bound'] == 0
    assert result['plan']['metadata']['bound_kind'] == 'trivial_nonnegative'
    validate_bundle({'instance': instance.model_dump(), **result['bundle']})


def test_zero_local_budget_preserves_failure_as_null_cost():
    instance = load_instance(ROOT / 'instances/tiny/p6_joint_d05.json')
    result = dispatch(instance, root=ROOT, code_snapshot='0' * 64, max_seconds=0)
    assert not result['executable']
    assert result['objective'] is None and result['movement'] is None
    assert result['status'] in {'TIMEOUT', 'UNKNOWN'}


def test_layout_identity_is_distinct_from_resource_and_realization_identity():
    from fms.experiments.scenarios import resource_signature, realization_hash
    from fms.layout.candidates import LayoutCandidate, apply_candidate
    instance = load_instance(ROOT / 'instances/tiny/layout_design_center.json')
    changed = apply_candidate(instance, LayoutCandidate(id='shift', machine_positions={'M0': [3.5, 3.]}))
    assert changed.content_hash() != instance.content_hash()
    assert resource_signature(changed) == resource_signature(instance)
    assert realization_hash(changed) == realization_hash(instance)


def test_resource_identity_detects_capacity_and_mobile_capability_changes():
    from fms.experiments.scenarios import resource_signature
    from fms.domain.schemas import Instance
    instance = load_instance(ROOT / 'instances/tiny/layout_design_center.json')
    raw = instance.model_dump()
    raw['buffers'][0]['capacity'] += 1
    assert resource_signature(Instance.model_validate(raw)) != resource_signature(instance)
    raw = instance.model_dump()
    raw['vehicles'][0]['profile']['speed'] *= .5
    assert resource_signature(Instance.model_validate(raw)) != resource_signature(instance)
    raw = instance.model_dump()
    raw['arms'][0]['service_duration'] *= 2
    assert resource_signature(Instance.model_validate(raw)) != resource_signature(instance)


def test_scenario_realization_is_seeded_and_resource_sensitivity_is_separate():
    from fms.experiments.scenarios import ScenarioSpec, generate, realization_hash, resource_signature
    instance = load_instance(ROOT / 'instances/tiny/layout_design_center.json')
    spec = ScenarioSpec(id='generated', instance='template.json', jobs=3,
                        release_jitter=.5, duration_jitter=.1, scenario_seed=4)
    first = generate(spec, instance)
    second = generate(spec, instance)
    assert realization_hash(first) == realization_hash(second)
    assert len(first.jobs) == 3
    assert resource_signature(first) == resource_signature(instance)
    alternative = generate(spec.model_copy(update={'scenario_seed': 5}), instance)
    assert realization_hash(first) != realization_hash(alternative)
    sensitivity = generate(spec.model_copy(update={'buffer_capacity': 2}), instance)
    assert resource_signature(first) != resource_signature(sensitivity)
    assert realization_hash(first) == realization_hash(sensitivity)


def _benchmark_config():
    from fms.experiments.config import BenchmarkConfig
    return BenchmarkConfig.model_validate(dict(
        scenarios=[dict(id='design', instance='instances/tiny/p6_joint_d05.json'),
                   dict(id='evaluation', instance='instances/tiny/p6_joint_d05.json', process_scale=1.5)],
        design_scenario_ids=['design'], evaluation_scenario_ids=['evaluation'],
        candidates=[dict(id='base')]))


def test_benchmark_rejects_overlap_duplicates_and_boolean_seeds():
    import pytest
    from pydantic import ValidationError
    from fms.experiments.config import BenchmarkConfig
    valid = _benchmark_config().model_dump()
    for update in [dict(evaluation_scenario_ids=['design']), dict(replicate_seeds=[0, 0]),
                   dict(replicate_seeds=[True]), dict(methods=['A','B','C','C']),
                   dict(methods=['A','C'])]:
        with pytest.raises(ValidationError):
            BenchmarkConfig.model_validate(dict(valid, **update))


def test_benchmark_rejects_design_evaluation_aliases():
    import pytest
    from pydantic import ValidationError
    from fms.experiments.config import BenchmarkConfig
    data = _benchmark_config().model_dump()
    data['scenarios'][1]['process_scale'] = 1.
    with pytest.raises(ValidationError, match='alias'):
        BenchmarkConfig.model_validate(data)


def test_benchmark_preserves_existing_attempts_before_execution(tmp_path, monkeypatch):
    import pytest
    import fms.experiments.runner as runner
    output = tmp_path / 'campaign'
    output.mkdir()
    previous = output / 'raw_runs.jsonl'
    previous.write_text('{"prior":true}\n')
    def forbidden(*args, **kwargs):
        raise AssertionError('existing campaign reached operational execution')
    monkeypatch.setattr(runner, 'evaluate', forbidden)
    monkeypatch.setattr(runner, 'dispatch', forbidden)
    with pytest.raises(ValueError, match='preserve history'):
        runner.run(_benchmark_config(), output, ROOT)
    assert previous.read_text() == '{"prior":true}\n'


def test_local_budget_cannot_disable_deadline_with_nonfinite_input():
    import pytest
    instance = load_instance(ROOT / 'instances/tiny/p6_joint_d05.json')
    for value in [float('nan'), float('inf'), -1., True]:
        with pytest.raises(ValueError, match='finite'):
            dispatch(instance, root=ROOT, max_seconds=value)


def test_benchmark_preserves_partial_design_without_any_raw_attempt(tmp_path, monkeypatch):
    import pytest
    import fms.experiments.runner as runner
    output = tmp_path / 'partial'
    output.mkdir()
    prior = output / 'manifest.json'
    prior.write_text('{"status":"DESIGN_RUNNING","historical":true}\n')
    def forbidden(*args, **kwargs):
        raise AssertionError('partial output reached design solve')
    monkeypatch.setattr(runner, 'optimize', forbidden)
    with pytest.raises(ValueError, match='preserve history'):
        runner.run(_benchmark_config(), output, ROOT)
    assert prior.read_text() == '{"status":"DESIGN_RUNNING","historical":true}\n'
    assert not (output / 'raw_runs.jsonl').exists()


def test_bootstrap_boundaries_are_validated_before_campaign_execution(tmp_path, monkeypatch):
    import json
    import pytest
    from pydantic import ValidationError
    from fms.experiments.config import BenchmarkConfig
    import fms.experiments.runner as runner
    from fms.cli import main
    raw = _benchmark_config().model_dump()
    for value in (2, 100000):
        assert BenchmarkConfig.model_validate(dict(raw, bootstrap_samples=value)).bootstrap_samples == value
    def forbidden(*args, **kwargs):
        raise AssertionError('invalid bootstrap configuration reached campaign execution')
    monkeypatch.setattr(runner, 'run', forbidden)
    for value in (1, 100001):
        invalid = dict(raw, bootstrap_samples=value)
        with pytest.raises(ValidationError):
            BenchmarkConfig.model_validate(invalid)
        config_path = tmp_path / f'config_{value}.json'
        config_path.write_text(json.dumps(invalid))
        output = tmp_path / f'campaign_{value}'
        assert main(['--root', str(ROOT), 'benchmark', '--config', str(config_path), '--out', str(output)]) == 2
        assert not output.exists()
