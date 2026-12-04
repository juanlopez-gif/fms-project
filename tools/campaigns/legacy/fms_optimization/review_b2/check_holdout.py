"""Reconstruct the precommitted inputs without using the reserve generator."""
import copy
from fractions import Fraction
from hashlib import blake2b, sha256
import json
from math import ceil
from pathlib import Path

from fms.domain.schemas import load_instance

PHASE = Path(__file__).resolve().parents[1]
POLICY = PHASE/'architecture/heldout_policy.json'
FREEZE = PHASE/'freeze_v1_instruments.json'
SEALED = PHASE/'holdout_primary'
EXPECTED_SNAPSHOT = '90136edd76fc44a016c427e79cc49f081e0a3de02c51da5b2479be3d0d9f9e22'
POLICY_SHA = '41b4f3c809c03a7db46382c6a0e035f8fc33633da223d0a9084fd5253d69967c'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def normalized(value):
    if isinstance(value, dict):
        return {key: normalized(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalized(item) for item in value]
    return abs(value) if isinstance(value, float) and value == 0.0 else value


def canonical(value):
    return json.dumps(normalized(value), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def physical_signature(raw):
    physical = copy.deepcopy(raw)
    for key in ('instance_id', 'default_solver_profile', 'solver_config', 'seeds'):
        del physical[key]
    for key in ('max_search_seconds', 'max_nodes'):
        del physical['spatial_config'][key]
    for key in ('obstacles', 'machines', 'arms', 'vehicles', 'buffers', 'docks', 'parking_slots', 'jobs'):
        physical[key] = sorted(physical[key], key=lambda row: row['id'])
    for row in physical['machines']:
        intervals = sorted((window['start'], window['end']) for window in row['calendar'])
        merged = []
        for start, end in intervals:
            if merged and start <= merged[-1]['end']:
                merged[-1]['end'] = max(end, merged[-1]['end'])
            else:
                merged.append({'start': start, 'end': end})
        row['calendar'] = merged
    for group, field in (('arms', 'compatible_machines'), ('vehicles', 'compatible_load_classes')):
        for row in physical[group]:
            row[field] = sorted(set(row[field]))
    for row in physical['jobs']:
        for operation in row['operations']:
            operation['alternatives'] = sorted(operation['alternatives'], key=lambda choice: choice['machine_id'])
    return sha256(canonical(physical)).hexdigest()


def independent_changes(source, geometry, family, seed):
    def rank(marker, identifier):
        raw = json.dumps(['fms-optimization-reserve-v1', 'primary', family, seed, geometry, marker, identifier],
                         ensure_ascii=False, separators=(',', ':')).encode()
        return blake2b(raw, digest_size=8).digest(), identifier

    ordered = sorted((job['id'] for job in source['jobs']), key=lambda job_id: rank('release', job_id))
    offsets = dict.fromkeys(ordered, 0)
    if family == 'release_cohorts':
        offsets.update(zip(ordered, ([0, 7, 16] * len(ordered))[:len(ordered)]))
    elif family == 'combined':
        offsets.update(dict.fromkeys(ordered[:(len(ordered)+1)//2], 11))
    target = copy.deepcopy(source)
    for job in target['jobs']:
        job['release'] = float(Fraction(str(job['release'])) + offsets[job['id']])
    changed = []
    focus = None
    if family != 'release_cohorts':
        modes = [(job['id'], operation['id'], option) for job in target['jobs']
                 for operation in job['operations'] for option in operation['alternatives']]
        focus = min({option['machine_id'] for _, _, option in modes}, key=lambda ident: rank('focus', ident))
        multiplier = Fraction(13 if family == 'machine_load_skew' else 11, 8)
        for job_id, operation_id, option in modes:
            if option['machine_id'] == focus:
                old = option['duration']
                option['duration'] = float(ceil(ceil(Fraction(str(old))) * multiplier))
                changed.append([job_id, operation_id, old, option['duration']])
    target['instance_id'] = f"{source['instance_id']}-primary-{family}-{seed}"
    target['solver_config'].update(max_time_seconds=30.0, workers=1, random_seed=0)
    target['seeds']['solver'] = 0
    return target, offsets, focus, changed


def main():
    protocol, manifest = read(POLICY), read(SEALED/'manifest.json')
    assert sha(POLICY) == manifest['policy_sha256'] == POLICY_SHA
    assert manifest['partition'] == 'primary' and manifest['comparison'] == protocol['comparison']
    freeze = read(FREEZE)
    before = read(PHASE/'checkpoint.json')
    assert before['previous_artifact_files']['artifacts/fms_optimization/architecture/heldout_policy.json'] == POLICY_SHA
    assert manifest['source_snapshot'] == freeze['snapshot'] == EXPECTED_SNAPSHOT
    assert manifest['freeze_sha256'] == sha(FREEZE)
    assert sha(PHASE/'freeze_v1.json') == freeze['prior_freeze_sha256']
    for name, expected_sha in freeze['qualification_files'].items():
        assert sha(PHASE/name) == expected_sha, name
    roots = (PHASE.parent/'mission_certification/mission_release_worktree/artifacts/missions_b2_holdout/inputs',
             PHASE.parent/'parallel_planner_upgrade/worktree/artifacts/c8_b2/heldout_inputs')
    prior_paths = {path for root in roots for path in root.glob('*.json')
                   if path.name.startswith(('cell_', 'expanded_'))}
    assert prior_paths == {Path(path) for path in manifest['prior_inputs']} and len(prior_paths) >= 12
    for path in prior_paths:
        assert sha(path) == manifest['prior_inputs'][str(path)], path
    source_paths = {Path(relative).stem: PHASE/'baseline'/relative for relative in protocol['geometries']}
    sources = {key: load_instance(path).model_dump(mode='json') for key, path in source_paths.items()}
    seen = {physical_signature(load_instance(path).model_dump(mode='json')) for path in prior_paths}
    seen.update(physical_signature(raw) for raw in sources.values())
    expected_keys = {(geometry, family) for geometry in sources for family in protocol['per_family_seeds']['primary']}
    assert len(manifest['cases']) == len(expected_keys) == protocol['variants_per_partition']
    records = []
    for row in manifest['cases']:
        geometry, family, seed = row['geometry'], row['family'], row['seed']
        expected_keys.remove((geometry, family))
        assert seed == protocol['per_family_seeds']['primary'][family]
        assert row['partition'] == 'primary' and row['case'] == f'{geometry}_{family}'
        path = SEALED/(row['case'] + '.json')
        assert Path(row['path']) == path and sha(path) == row['instance_sha256']
        actual = load_instance(path)
        raw = actual.model_dump(mode='json')
        assert actual.content_hash() == row['instance_hash']
        source = sources[geometry]
        assert source['time_unit']['seconds_per_tick'] == 1
        expected, offsets, focus, changes = independent_changes(source, geometry, family, seed)
        assert raw == expected, (geometry, family)
        identity = physical_signature(raw)
        assert identity == row['physical_identity'] and identity not in seen, (geometry, family)
        assert any(offsets.values()) or changes
        seen.add(identity)
        records.append(dict(case=row['case'], instance_sha256=sha(path), physical_identity=identity,
                            release_offsets=offsets, focus_machine=focus, duration_changes=changes))
    assert not expected_keys
    assert {path.name for path in SEALED.iterdir()} == {'manifest.json'} | {row['case']+'.json' for row in records}
    properties = dict(policy_sha256=POLICY_SHA, freeze_sha256=sha(FREEZE), manifest_sha256=sha(SEALED/'manifest.json'),
                      source_snapshot=EXPECTED_SNAPSHOT, prior_files=len(prior_paths),
                      baseline_sha256={key: sha(path) for key, path in source_paths.items()}, cases=records)
    (PHASE/'review_b2/holdout_integrity.json').write_text(json.dumps(properties, indent=2) + '\n')
    print(json.dumps({key: value for key, value in properties.items() if key != 'cases'}))


if __name__ == '__main__':
    main()
