"""Adversaries for immutable resources, experiment splits and cache evidence."""
from copy import deepcopy
from decimal import localcontext
from pathlib import Path
import json
import shutil
import hashlib

import pytest
import yaml
from pydantic import ValidationError

from fms.domain.schemas import Instance, load_instance
from fms.layout import cache
from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.config import EvaluatorConfig, LayoutConfig
from fms.layout.evaluator import configured_instance, evaluate
from fms.orchestration.snapshot import snapshot

ROOT = Path(__file__).parents[2]


def tiny():
    return load_instance(ROOT / 'instances/tiny/layout_design_center_d05.json')


def test_attached_offsets_do_not_depend_on_ambient_decimal_precision():
    base = tiny()
    candidate = LayoutCandidate(id='fractional', machine_positions={'M0': [3.123, 3.]})
    with localcontext() as context:
        context.prec = 2
        changed = apply_candidate(base, candidate)
    buffers = {b.id: b for b in changed.buffers}
    docks = {d.id: d for d in changed.docks}
    assert buffers['IN_M0'].position == pytest.approx([2.623, 2.8], abs=1e-12)
    assert buffers['OUT_M0'].position == pytest.approx([3.623, 2.8], abs=1e-12)
    assert docks['dock_M0'].position == pytest.approx([3.123, 1.], abs=1e-12)


@pytest.mark.parametrize('field', ['machine_positions', 'arm_positions', 'parking_positions'])
def test_unknown_resource_cannot_be_added_by_layout(field):
    base = tiny()
    before = base.model_dump()
    candidate = LayoutCandidate.model_validate({'id': 'unknown', field: {'absent': [1., 1.]}})
    with pytest.raises(ValueError, match='unknown'):
        apply_candidate(base, candidate)
    assert base.model_dump() == before


@pytest.mark.parametrize('field,value', [
    ('buffer_capacities', {'IN_M0': 10}),
    ('vehicle_profiles', {'AMR0': {'speed': 100.}}),
    ('source', [2., 1.]),
    ('sink', [4., 1.]),
])
def test_layout_cannot_smuggle_resource_or_fixed_endpoint_changes(field, value):
    with pytest.raises(ValidationError):
        LayoutCandidate.model_validate({'id': 'smuggled', field: value})


@pytest.mark.parametrize('case', ['overlap', 'unknown', 'duplicate', 'uncovered', 'duplicate_candidate'])
def test_design_and_heldout_partition_is_explicit_and_unambiguous(case):
    data = yaml.safe_load((ROOT / 'experiments/layout_d05.yaml').read_text())
    if case == 'overlap':
        data['evaluation_scenario_ids'].append(data['design_scenario_ids'][0])
    elif case == 'unknown':
        data['design_scenario_ids'][0] = 'missing-scenario'
    elif case == 'duplicate':
        data['scenarios'].append(deepcopy(data['scenarios'][0]))
    elif case == 'uncovered':
        data['evaluation_scenario_ids'].pop()
    else:
        data['candidates'].append(deepcopy(data['candidates'][0]))
    with pytest.raises(ValidationError):
        LayoutConfig.model_validate(data)


@pytest.mark.parametrize('case', [
    'release', 'processing', 'buffer', 'speed', 'reach', 'calendar',
    'resolution', 'time_unit', 'scenario_seed', 'geometry', 'horizon',
])
def test_operational_cache_binds_complete_instance_not_only_positions(case):
    original = tiny()
    raw = original.model_dump()
    if case == 'release':
        raw['jobs'][0]['release'] += .25
    elif case == 'processing':
        raw['jobs'][0]['operations'][0]['alternatives'][0]['duration'] += 1.
    elif case == 'buffer':
        raw['buffers'][0]['capacity'] += 1
    elif case == 'speed':
        raw['vehicles'][0]['profile']['speed'] *= .9
    elif case == 'reach':
        raw['arms'][0]['reach'] += .1
    elif case == 'calendar':
        raw['machines'][0]['calendar'] = [{'start': 3, 'end': 4}]
    elif case == 'resolution':
        raw['spatial_config']['resolution'] /= 2
    elif case == 'time_unit':
        raw['time_unit']['seconds_per_tick'] /= 2
    elif case == 'scenario_seed':
        raw['seeds']['scenario'] += 1
    elif case == 'geometry':
        raw['machines'][0]['position'][0] += .1
    else:
        raw['horizon'] += 1
    changed = Instance.model_validate(raw)
    config = EvaluatorConfig()
    assert cache.cache_key(original, config, 'a' * 64) != cache.cache_key(changed, config, 'a' * 64)


@pytest.mark.parametrize('field,value', [
    ('profile', 'spatial-decomposed'), ('solver_seconds', 3.),
    ('routing_seconds', 3.), ('max_iterations', 4), ('workers', 2), ('seed', 1),
])
def test_cache_binds_solver_and_router_preset(field, value):
    config = EvaluatorConfig()
    changed = EvaluatorConfig.model_validate({**config.model_dump(), field: value})
    base = tiny()
    assert cache.cache_key(base, config, 'a' * 64) != cache.cache_key(base, changed, 'a' * 64)
    assert cache.cache_key(base, config, 'a' * 64) != cache.cache_key(base, config, 'b' * 64)


@pytest.fixture(scope='module')
def positive_cache(tmp_path_factory):
    directory = tmp_path_factory.mktemp('layout-cache-authoritative')
    config = EvaluatorConfig()
    base = tiny()
    code = snapshot(ROOT)
    result = evaluate(base, config, ROOT, directory, code_snapshot=code)
    assert result['status'] == 'FEASIBLE' and result['objective'] == 12
    key = result['cache_key']
    envelope = json.loads((directory / (key + '.json')).read_text())
    return configured_instance(base, config), code, key, envelope


def write_envelope(directory, key, envelope, *, synchronize_bundle=False):
    # Relocate the complete positive cache, including its authenticated files.
    # A deliberately bad payload hash must remain bad after this setup step.
    valid_hash = envelope['payload_hash'] == cache.digest(envelope['payload'])
    envelope = deepcopy(envelope)
    for name, record in envelope['payload']['receipt']['evidence'].items():
        artifact = directory / 'evidence' / key / (name + '.json')
        artifact.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(record['path'], artifact)
        record['path'] = str(artifact.resolve())
        if synchronize_bundle and name in {'bundle', 'plan'}:
            bundle = envelope['payload']['bundle']
            artifact.write_text(json.dumps(bundle if name == 'bundle' else bundle['plan']))
            record['sha256'] = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if valid_hash:
        envelope['payload_hash'] = cache.digest(envelope['payload'])
    (directory / (key + '.json')).write_text(json.dumps(envelope))


def test_valid_cached_evidence_is_replayed_and_physical_metrics_recomputed(
        positive_cache, tmp_path, monkeypatch):
    from fms.simulation import spacetime_replay

    instance, code, key, envelope = positive_cache
    envelope = deepcopy(envelope)
    envelope['payload']['receipt']['objective'] = -100
    envelope['payload']['receipt']['movement'] = -100
    envelope['payload_hash'] = cache.digest(envelope['payload'])
    write_envelope(tmp_path, key, envelope)
    replays = []
    original = spacetime_replay.replay

    def track_replay(*args, **kwargs):
        replays.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(spacetime_replay, 'replay', track_replay)
    loaded = cache.load(tmp_path, key, instance, code)
    assert loaded is not None
    assert len(replays) == 1
    assert loaded['bundle']['trace'] == envelope['payload']['bundle']['trace']
    assert loaded['metrics']['makespan'] == 12
    assert loaded['metrics']['loaded_movement'] + loaded['metrics']['empty_movement'] == 4


@pytest.mark.parametrize('claimed_executable', [True, False])
def test_rehashed_but_different_trace_misses_cache(positive_cache, tmp_path, claimed_executable):
    instance, code, key, original = positive_cache
    envelope = deepcopy(original)
    bundle = envelope['payload']['bundle']
    bundle['trace']['events'][0]['action_id'] = 'forged'
    trace_hash = cache.digest(bundle['trace'])
    bundle['trajectories']['trace_hash'] = trace_hash
    bundle['report'].update(trace_hash=trace_hash, executable=claimed_executable)
    if not claimed_executable:
        bundle['report'].update(status='SPATIAL_INVALID', geometry_validated=False,
                                execution_profile='TEMPORAL_RELAXATION')
    envelope['payload_hash'] = cache.digest(envelope['payload'])
    write_envelope(tmp_path, key, envelope, synchronize_bundle=True)
    assert cache.load(tmp_path, key, instance, code) is None


@pytest.mark.parametrize('rehash', [False, True])
def test_corrupt_physical_cache_cannot_hide_behind_false_saved_flags(positive_cache, tmp_path, rehash):
    instance, code, key, original = positive_cache
    envelope = deepcopy(original)
    bundle = envelope['payload']['bundle']
    move = next(s for s in bundle['trajectories']['segments'] if s['type'] == 'MOVE')
    move['end_position'] = [100., 100.]
    bundle['report']['executable'] = False
    bundle['report']['geometry_validated'] = False
    if rehash:
        envelope['payload_hash'] = cache.digest(envelope['payload'])
    write_envelope(tmp_path, key, envelope, synchronize_bundle=rehash)
    assert cache.load(tmp_path, key, instance, code) is None


def test_cache_cannot_cross_code_or_instance_identity_even_with_same_lookup_key(positive_cache, tmp_path):
    instance, code, key, envelope = positive_cache
    write_envelope(tmp_path, key, envelope)
    assert cache.load(tmp_path, key, instance, '0' * 64) is None
    raw = instance.model_dump()
    raw['jobs'][0]['release'] += 1.
    assert cache.load(tmp_path, key, Instance.model_validate(raw), code) is None


def test_truncated_cache_is_a_miss_not_a_zero_cost_solution(positive_cache, tmp_path):
    instance, code, key, _ = positive_cache
    (tmp_path / (key + '.json')).write_text('{"payload":')
    assert cache.load(tmp_path, key, instance, code) is None


@pytest.mark.parametrize('damage', ['missing', 'modified'])
def test_cache_requires_original_evidence_bytes(positive_cache, tmp_path, damage):
    instance, code, key, envelope = positive_cache
    write_envelope(tmp_path, key, envelope)
    artifact = tmp_path / 'evidence' / key / 'plan.json'
    if damage == 'missing':
        artifact.unlink()
    else:
        artifact.write_text('{}')
    assert cache.load(tmp_path, key, instance, code) is None


@pytest.mark.parametrize('missing', ['plan', 'bundle', 'metrics', 'all'])
def test_cache_cannot_erase_the_evidence_manifest(positive_cache, tmp_path, missing):
    instance, code, key, original = positive_cache
    envelope = deepcopy(original)
    if missing == 'all':
        envelope['payload']['receipt']['evidence'] = {}
    else:
        envelope['payload']['receipt']['evidence'].pop(missing)
    envelope['payload_hash'] = cache.digest(envelope['payload'])
    write_envelope(tmp_path, key, envelope)
    assert cache.load(tmp_path, key, instance, code) is None


def test_cache_evidence_requires_a_mapping_and_recovers_by_reevaluation(positive_cache, tmp_path):
    instance, code, key, envelope = positive_cache
    write_envelope(tmp_path, key, envelope)
    path = tmp_path / (key + '.json')
    malformed = json.loads(path.read_text())
    malformed['payload']['receipt']['evidence'] = ['plan', 'bundle', 'metrics']
    malformed['payload_hash'] = cache.digest(malformed['payload'])
    path.write_text(json.dumps(malformed))
    assert cache.load(tmp_path, key, instance, code) is None
    result = evaluate(tiny(), EvaluatorConfig(), ROOT, tmp_path, code_snapshot=code)
    assert result['status'] == 'FEASIBLE' and not result['cache_hit']
    assert result['objective'] == 12
    assert cache.load(tmp_path, key, instance, code) is not None


def test_extreme_finite_candidate_is_reported_invalid(tmp_path):
    from fms.layout.search import optimize
    raw = yaml.safe_load((ROOT / 'experiments/layout_d05.yaml').read_text())
    center = next(c for c in raw['candidates'] if c['id'] == 'center')
    raw['candidates'] = [center, {'id': 'outside', 'machine_positions': {'M0': [1e200, 3.]}}]
    raw['search'].update(method='local', max_evaluations=2,
                         start_candidate_id='center', neighbor_count=1)
    result = optimize(LayoutConfig.model_validate(raw), tmp_path / 'large', ROOT)
    assert result['selected_candidate_id'] == 'center'
    invalid = next(r for r in result['design_results'] if r['candidate_id'] == 'outside')
    assert invalid['status'] == 'INVALID' and invalid['reasons']
    assert invalid['objective'] is None and invalid['movement'] is None
    assert result['certificate']['kind'] == 'LOCAL_HEURISTIC'


@pytest.mark.parametrize('field', ['instance', 'plan', 'trace', 'trajectories', 'report'])
@pytest.mark.parametrize('replacement', [None, [], 'malformed', False, 3])
def test_cache_rejects_malformed_bundle_objects_with_coherent_evidence(
        positive_cache, tmp_path, field, replacement):
    instance, code, key, original = positive_cache
    envelope = deepcopy(original)
    envelope['payload']['bundle'][field] = replacement
    envelope['payload_hash'] = cache.digest(envelope['payload'])
    write_envelope(tmp_path, key, envelope, synchronize_bundle=True)
    assert cache.load(tmp_path, key, instance, code) is None


@pytest.mark.parametrize('path', [(), ('payload',), ('payload', 'receipt'),
    ('payload', 'receipt', 'evidence'), ('payload', 'receipt', 'evidence', 'plan'),
    ('payload', 'bundle')])
@pytest.mark.parametrize('replacement', [None, [], 'malformed', False, 3])
def test_cache_rejects_malformed_container_shapes(positive_cache, tmp_path, path, replacement):
    instance, code, key, original = positive_cache
    write_envelope(tmp_path, key, original)
    cache_path = tmp_path / (key + '.json')
    envelope = json.loads(cache_path.read_text())
    if path:
        parent = envelope
        for component in path[:-1]:
            parent = parent[component]
        parent[path[-1]] = replacement
        envelope['payload_hash'] = cache.digest(envelope['payload'])
    else:
        envelope = replacement
    cache_path.write_text(json.dumps(envelope))
    assert cache.load(tmp_path, key, instance, code) is None


def test_cache_nested_shape_failure_recovers_with_real_evaluation(positive_cache, tmp_path):
    instance, code, key, original = positive_cache
    envelope = deepcopy(original)
    envelope['payload']['bundle']['trajectories'] = []
    envelope['payload_hash'] = cache.digest(envelope['payload'])
    write_envelope(tmp_path, key, envelope, synchronize_bundle=True)
    result = evaluate(tiny(), EvaluatorConfig(), ROOT, tmp_path, code_snapshot=code)
    assert result['status'] == 'FEASIBLE' and not result['cache_hit']
    assert result['objective'] == 12 and result['movement'] == 4
    assert cache.load(tmp_path, key, instance, code) is not None
