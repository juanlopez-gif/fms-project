"""Materialize the precommitted reserve against an immutable qualified candidate."""

import argparse
from fractions import Fraction
from hashlib import blake2b, sha256
import json
from math import ceil
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.domain.units import ticks
from fms.layout.candidates import scenario_identity
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json


PHASE = Path(__file__).resolve().parent
POLICY = PHASE / 'architecture/heldout_policy.json'
POLICY_SHA256 = '41b4f3c809c03a7db46382c6a0e035f8fc33633da223d0a9084fd5253d69967c'


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def order(records, prefix, marker):
    def rank(identifier):
        key = json.dumps([*prefix, marker, identifier], ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        return int.from_bytes(blake2b(key, digest_size=8).digest(), 'big'), identifier
    return sorted(records, key=rank)


def transformed(instance, partition, family, seed, geometry, comparison):
    if instance.time_unit.seconds_per_tick != 1:
        raise ValueError('frozen reserve requires one-second ticks')
    raw = instance.model_dump(mode='json')
    prefix = ['fms-optimization-reserve-v1', partition, family, seed, geometry]
    ordered = order([job['id'] for job in raw['jobs']], prefix, 'release')
    release = {}
    if family == 'release_cohorts':
        release = {ident: (0, 7, 16)[i % 3] for i, ident in enumerate(ordered)}
    elif family == 'combined':
        release = dict.fromkeys(ordered[:ceil(len(ordered)/2)], 11)
    modes = [alt for job in raw['jobs'] for operation in job['operations'] for alt in operation['alternatives']]
    if family != 'release_cohorts':
        focus = order({alt['machine_id'] for alt in modes}, prefix, 'focus')[0]
        multiplier = Fraction(13 if family == 'machine_load_skew' else 11, 8)
        for alt in modes:
            if alt['machine_id'] == focus:
                alt['duration'] = ceil(ticks(alt['duration'], 1) * multiplier)
    for job in raw['jobs']:
        job['release'] = float(Fraction(str(job['release']))+release.get(job['id'], 0))
    raw['instance_id'] += f'-{partition}-{family}-{seed}'
    raw['solver_config'].update(max_time_seconds=comparison['solver_max_seconds_per_call'],
                                workers=comparison['workers'], random_seed=comparison['solver_seed'])
    raw['seeds']['solver'] = comparison['solver_seed']
    return Instance.model_validate(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--partition', default='primary', choices=('primary', 'fallback'))
    args = parser.parse_args()
    seal = json.loads(args.freeze.read_text())
    if (sha(POLICY) != POLICY_SHA256 or snapshot(Path.cwd()) != seal['snapshot']
            or sha(Path(__file__)) != seal['holdout_generator_sha256']
            or not seal.get('operational_design_frozen')):
        raise ValueError('candidate or reserve configuration differs from frozen digests')
    policy = json.loads(POLICY.read_text())
    sibling = PHASE.parent/'mission_certification'/'mission_release_worktree'/'artifacts/missions_b2_holdout/inputs'
    older = PHASE.parent/'parallel_planner_upgrade'/'worktree/artifacts/c8_b2/heldout_inputs'
    prior = [*sorted(sibling.glob('cell_*.json')), *sorted(sibling.glob('expanded_*.json')),
             *sorted(older.glob('cell_*.json')), *sorted(older.glob('expanded_*.json'))]
    if len(prior) < 12:
        raise ValueError('cannot authenticate both previous holdout partitions')
    bases = {Path(relative).stem: load_instance(PHASE/'baseline'/relative) for relative in policy['geometries']}
    seen = {scenario_identity(load_instance(path)) for path in prior} | {scenario_identity(v) for v in bases.values()}
    result = []
    args.out.mkdir(parents=True, exist_ok=False)
    for geometry, base in bases.items():
        for family, seed in policy['per_family_seeds'][args.partition].items():
            case = f'{geometry}_{family}'
            instance = transformed(base, args.partition, family, seed, geometry, policy['comparison'])
            physical = scenario_identity(instance)
            if physical in seen:
                raise ValueError(f'non-unique or previously used holdout {case}')
            seen.add(physical)
            path = (args.out / f'{case}.json').resolve()
            atomic_json(path, instance.model_dump(mode='json'))
            result.append(dict(case=case, geometry=geometry, family=family, partition=args.partition,
                               seed=seed, instance_hash=instance.content_hash(), physical_identity=physical,
                               instance_sha256=sha(path), path=str(path)))
    if len(result) != policy['variants_per_partition']:
        raise ValueError('unexpected holdout count')
    atomic_json(args.out/'manifest.json', dict(source_snapshot=seal['snapshot'], freeze_sha256=sha(args.freeze),
                partition=args.partition, policy_sha256=POLICY_SHA256, prior_inputs={str(p): sha(p) for p in prior},
                cases=result, comparison=policy['comparison']))


if __name__ == '__main__':
    main()
