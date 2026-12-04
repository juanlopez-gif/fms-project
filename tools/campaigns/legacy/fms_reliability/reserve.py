"""Generate two reserved, distinct operational scenarios for frozen-code comparisons."""

import argparse
from hashlib import blake2b, sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.layout.candidates import scenario_identity
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json


BASE = Path(__file__).resolve().parent
ARTIFACTS = BASE.parent
OLD = ARTIFACTS/'fms_optimization'
CASES = {'cell': 571337, 'expanded': 839147}
PROFILES = {'base_portfolio': ('parallel_expected_base', 'portfolio', 'portfolio'),
            'base_missions': ('parallel_expected_base', 'missions', 'portfolio'),
            'new_missions_first': ('frozen_candidate', 'portfolio', 'missions_first')}
BUDGET = 90


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def rank(seed, marker, identifier):
    raw = json.dumps(['fms-reliability-v1', seed, marker, identifier], separators=(',', ':'))
    return blake2b(raw.encode(), digest_size=8).digest(), identifier


def generate(geometry, seed):
    base = load_instance(OLD/f'baseline/instances/demo/{geometry}.yaml')
    assert base.time_unit.seconds_per_tick == 1
    raw = base.model_dump(mode='json')
    jobs = sorted(raw['jobs'], key=lambda job: rank(seed, 'release', job['id']))
    for index, job in enumerate(jobs):
        job['release'] += (0, 4, 9, 17)[index % 4]
    alternatives = [alt for job in jobs for operation in job['operations'] for alt in operation['alternatives']]
    focus = min({alt['machine_id'] for alt in alternatives}, key=lambda mid: rank(seed, 'service', mid))
    for alt in alternatives:
        if alt['machine_id'] == focus:
            alt['duration'] += 3
    raw['instance_id'] += f'-reliability-v1-{seed}'
    raw['solver_config'].update(max_time_seconds=30, workers=1, random_seed=0)
    raw['seeds']['solver'] = 0
    return Instance.model_validate(raw), focus


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('expected_candidate_snapshot')
    args = parser.parse_args()
    candidate = snapshot(Path.cwd())
    assert candidate == args.expected_candidate_snapshot
    base = snapshot(OLD/'final_candidate')
    archives = [OLD/'holdout_primary',
                ARTIFACTS/'mission_certification/mission_release_worktree/artifacts/missions_b2_holdout/inputs',
                ARTIFACTS/'parallel_planner_upgrade/worktree/artifacts/c8_b2/heldout_inputs']
    previous = [path for folder in archives for geometry in CASES for path in folder.glob(f'{geometry}_*.json')]
    previous.extend(OLD/f'baseline/instances/demo/{geometry}.yaml' for geometry in CASES)
    assert len(previous) >= 20
    identities = {scenario_identity(load_instance(path)) for path in previous}
    args.out.mkdir(parents=True, exist_ok=False)
    rows = {}
    for geometry, seed in CASES.items():
        instance, focus = generate(geometry, seed)
        identity = scenario_identity(instance)
        assert identity not in identities
        identities.add(identity)
        path = args.out/f'{geometry}.json'
        atomic_json(path, instance.model_dump(mode='json'))
        rows[geometry] = dict(path=str(path), file_hash=sha(path), instance_hash=instance.content_hash(),
                              seed=seed, focus_machine=focus, scenario_identity=identity)
    atomic_json(args.out/'manifest.json', dict(code=sha(Path(__file__)), candidate_snapshot=candidate,
                base_snapshot=base, planning_seconds=BUDGET, iterations=12, workers=1,
                profiles=PROFILES, cases=rows, prior={str(path): sha(path) for path in previous}))


if __name__ == '__main__':
    main()
