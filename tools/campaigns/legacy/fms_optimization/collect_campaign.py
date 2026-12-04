"""Publish paired comparisons, verify durable cutoffs and draw search curves."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest


PHASE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def one(out, ident, profile, case, manifest):
    path = out/ident
    receipt_file = PHASE/'receipts'/f'{ident}.json'
    if not receipt_file.is_file():
        return dict(profile=profile, status='PENDING', final=None, at_cutoff=None)
    receipt = read(receipt_file)
    if not (path/'result.json').is_file():
        return dict(profile=profile, status=receipt['status'], final=None, at_cutoff=None,
                    exit_code=receipt['exit_code'])
    data = read(path/'result.json')
    if (receipt['source_snapshot'] != receipt['snapshot_after'] or data['source_snapshot'] != manifest['snapshot']
            or manifest['snapshot'] != receipt['source_snapshot'] or data['instance_sha256'] != case['instance_sha256']
            or data['seed_file_sha256'] != case.get('warm_sha256')):
        raise ValueError(f'{ident}: source or input drift')
    progress = read(path/'progress.json') if (path/'progress.json').is_file() else []
    indexes = [i for i, item in enumerate(progress) if item['elapsed_seconds'] <= case['seconds']]
    value_at_cutoff = None
    cutoff_bundle = None
    if indexes:
        index = indexes[-1]
        incumbent = read(path/'incumbents'/f'{index+1:03d}.json')
        row = progress[index]
        value_at_cutoff = [incumbent['objective'], incumbent['movement_objective']]
        if value_at_cutoff != [row['objective'], row['movement']] or digest({
            'actions': incumbent['actions'], 'trajectory': incumbent['trajectories'],
        }) != row['action_trajectory_hash']:
            raise ValueError(f'{ident}: incumbent evidence differs from progress')
        instance = load_instance(Path(case['path']))
        replay = verify_bundle(instance, incumbent)
        if not replay['report']['executable']:
            raise ValueError(f'{ident}: saved cutoff incumbent failed replay')
        cutoff_bundle = str(path/'incumbents'/f'{index+1:03d}.json')
    delta = (receipt['solver_after']['measured_seconds'] - receipt['solver_before']['measured_seconds'])
    return dict(profile=profile, status=data['status'], final=[data['objective'], data['movement']]
                if data['executable'] else None, at_cutoff=value_at_cutoff, cutoff_plan=cutoff_bundle, progress=progress,
                wall=data['planning_wall_seconds'], cpu=data['planning_cpu_seconds'], solver_wall=delta,
                workers=data['solver_config']['workers'], solver_seed=data['solver_config']['random_seed'],
                first_solution=data['first_solution_seconds'], improvements=data['improvements'],
                loaded=data.get('loaded_movement'), empty=data.get('empty_movement'),
                rss=receipt['child_max_rss_kib'], full_wall=receipt['wall_seconds'],
                evidence=str(path), result_sha256=sha256((path/'result.json').read_bytes()).hexdigest())


def compare(candidate, baseline):
    if candidate is None or baseline is None:
        if candidate is baseline:
            return 'both_unresolved'
        return 'candidate_no_plan' if candidate is None else 'baseline_no_plan'
    return 'gain' if candidate < baseline else 'loss' if candidate > baseline else 'tie'


def plot(out, table):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    colors = {'parallel': '#26627c', 'missions': '#9a5d26', 'portfolio': '#24724c'}
    for case, row in table.items():
        if not any(entry.get('progress') for entry in row['profiles']):
            continue
        fig, axes = plt.subplots(2, 1, sharex=True, figsize=(8.0, 5.7))
        for entry in row['profiles']:
            progress = entry.get('progress', [])
            if not progress:
                continue
            ticks = [x['elapsed_seconds'] for x in progress]
            for axis, field, label in zip(axes, ('objective', 'movement'), ('Makespan (ticks)', 'Movimiento (ticks)')):
                values = [x[field] for x in progress]
                axis.step([*ticks, max(ticks[-1], row['seconds'])], [*values, values[-1]], where='post',
                          color=colors[entry['profile']], linewidth=1.6, label=entry['profile'])
                axis.scatter(ticks, values, color=colors[entry['profile']], s=12, zorder=3)
                axis.set_ylabel(label)
                axis.grid(axis='y', alpha=.24)
        axes[-1].set_xlabel('Tiempo de planificación (s)')
        axes[0].legend(loc='best')
        axes[0].set_title(case.replace('_', ' '))
        fig.tight_layout()
        fig.savefig(out/f'{case}.svg')
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    args = parser.parse_args()
    manifest = read(args.manifest)
    out = args.manifest.parent
    table = {}
    comparisons = {'parallel': Counter(), 'missions': Counter()}
    for case in manifest['campaigns']:
        rows = [one(out, f"{manifest['experiment']}_{case['case']}_{profile}", profile, case, manifest)
                for profile in case['profiles']]
        by_profile = {entry['profile']: entry for entry in rows}
        winners = {}
        for baseline in comparisons:
            winner = compare(by_profile['portfolio']['at_cutoff'], by_profile[baseline]['at_cutoff'])
            winners[baseline] = winner
            comparisons[baseline][winner] += 1
        table[case['case']] = {**case, 'cutoff_comparison': winners, 'profiles': rows}
    atomic_json(out/'comparison.json', dict(snapshot=manifest['snapshot'], comparisons=comparisons, cases=table))
    fields = ['case', 'profile', 'status', 'final', 'at_cutoff', 'loaded', 'empty', 'first_solution',
              'improvements', 'wall', 'full_wall', 'cpu', 'solver_wall', 'rss', 'workers', 'solver_seed', 'evidence']
    with (out/'comparison.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fields, extrasaction='ignore')
        writer.writeheader()
        for case, row in table.items():
            writer.writerows({'case': case, **entry} for entry in row['profiles'])
    plot(out, table)


if __name__ == '__main__':
    main()
