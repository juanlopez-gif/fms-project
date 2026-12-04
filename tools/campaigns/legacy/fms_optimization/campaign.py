"""Prepare or resume paired comparisons without changing any physical input."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from fms.domain.schemas import Instance, load_instance
from fms.layout.candidates import scenario_identity
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle


PHASE = Path(__file__).resolve().parent
ROOT = PHASE.parent.parent
PHYSICAL_WARM = (PHASE.parent/'mission_certification'/
                 'mission_worktree/artifacts/mission_implementation/warm_demo_inputs')
ARCHIVE = (PHASE.parent/'mission_certification'/
           'mission_release_worktree/artifacts/qualification/release_demos_v1')
PROFILES = ('parallel', 'missions', 'portfolio')


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def public(out):
    rows = []
    for demo in ('cell', 'expanded'):
        for condition in ('cold', 'warm'):
            original = load_instance(ARCHIVE/f'{demo}_{condition}_missions/instance.json')
            old_seed = original.solver_config.random_seed
            for seed in (old_seed, 31 if old_seed == 0 else 0):
                case = f'{demo}_{condition}_{seed}'
                data = original.model_dump(mode='json')
                if seed != old_seed:
                    data['solver_config']['random_seed'] = seed
                    data['seeds']['solver'] = seed
                instance = Instance.model_validate(data)
                if scenario_identity(original) != scenario_identity(instance):
                    raise ValueError(f'{case}: physical data changed')
                target = (out/'inputs'/f'{case}.json').resolve()
                atomic_json(target, instance.model_dump(mode='json'))
                warm_file = None
                if condition == 'warm':
                    warm = json.loads((PHYSICAL_WARM/demo/'plan.json').read_text())
                    if warm['instance_hash'] != original.content_hash():
                        raise ValueError(f'{case}: original warm input is unrelated')
                    warm.update(instance_hash=instance.content_hash(),
                                solver_config=instance.solver_config.model_dump(mode='json'),
                                seeds=instance.seeds.model_dump(mode='json'))
                    report = verify_bundle(instance, warm)['report']
                    if not report['executable']:
                        raise ValueError(f'{case}: warm plan failed replay')
                    warm_file = (out/'inputs'/f'{case}_warm.json').resolve()
                    atomic_json(warm_file, warm)
                rows.append(dict(case=case, demo=demo, condition=condition, seed=seed, path=str(target),
                                 instance_sha256=sha(target), instance_hash=instance.content_hash(),
                                 warm_path=str(warm_file) if warm_file else None,
                                 warm_sha256=sha(warm_file) if warm_file else None, profiles=PROFILES,
                                 seconds=120 if condition == 'warm' else 90,
                                 iterations=20 if condition == 'warm' else 12))
    return rows


def holdout(manifest, code):
    data = json.loads(manifest.read_text())
    if data['source_snapshot'] != code or len(data['cases']) != 6:
        raise ValueError('holdout inputs are not sealed for this candidate')
    policy = data['comparison']
    return [{**row, 'profiles': PROFILES, 'condition': 'cold',
             'seconds': policy['planning_wall_seconds_per_attempt'],
             'iterations': policy['legacy_max_iterations_per_attempt']}
            for row in data['cases']]


def prepare(args):
    args.out.mkdir(parents=True, exist_ok=False)
    code = snapshot(args.tree)
    entries = holdout(args.holdout, code) if args.holdout else public(args.out)
    manifest = dict(snapshot=code, tree=str(args.tree.resolve()), experiment=args.id,
                    runner_sha256=sha(PHASE/'run_case.py'), campaigns=entries,
                    protocol='reserve' if args.holdout else 'public')
    atomic_json(args.out/'campaign.json', manifest)


def launch(args):
    manifest = json.loads(args.manifest.read_text())
    tree = Path(manifest['tree'])
    if manifest['snapshot'] != snapshot(tree) or manifest['runner_sha256'] != sha(PHASE/'run_case.py'):
        raise ValueError('frozen candidate or benchmark harness changed')
    out = args.manifest.resolve().parent
    for index, row in enumerate(manifest['campaigns']):
        if sha(Path(row['path'])) != row['instance_sha256']:
            raise ValueError('input changed after locking the campaign')
        extra = []
        if row.get('warm_path'):
            if sha(Path(row['warm_path'])) != row['warm_sha256']:
                raise ValueError('warm checkpoint changed')
            extra.extend(('--warm-start', row['warm_path']))
        profiles = row['profiles'][index % 3:] + row['profiles'][:index % 3]
        for profile in profiles:
            ident = f"{manifest['experiment']}_{row['case']}_{profile}"
            destination = out / ident
            if (PHASE/'receipts'/f'{ident}.json').is_file():
                continue
            subprocess.run([sys.executable, str(PHASE/'phase.py'), 'run', '--id', ident,
                            '--kind', manifest['protocol'], '--cwd', str(tree), '--owner', args.owner,
                            '--seconds', str(row['seconds']+35), '--', sys.executable, str(PHASE/'run_case.py'),
                            '--instance', row['path'], '--profile', profile, '--seconds', str(row['seconds']),
                            '--iterations', str(row['iterations']), '--out', str(destination), *extra], check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    prep = actions.add_parser('prepare')
    prep.add_argument('--id', required=True)
    prep.add_argument('--tree', type=Path, required=True)
    prep.add_argument('--out', type=Path, required=True)
    prep.add_argument('--holdout', type=Path)
    execute = actions.add_parser('launch')
    execute.add_argument('--manifest', type=Path, required=True)
    execute.add_argument('--owner', default='/root')
    args = parser.parse_args()
    (prepare if args.action == 'prepare' else launch)(args)


if __name__ == '__main__':
    main()
