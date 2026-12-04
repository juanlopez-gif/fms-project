"""Separate movement in the strict-cutoff and cooperative-close artifacts."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from fms.orchestration.state import atomic_json


def read(path):
    return json.loads(path.read_text())


def score(path, expected):
    plan = read(path)
    movement = {'loaded': 0, 'empty': 0}
    for segment in plan['trajectories']:
        if segment['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'}:
            category = 'loaded' if segment['loaded'] else 'empty'
            movement[category] += segment['end'] - segment['start']
    if [plan['objective'], sum(movement.values())] != expected or sum(movement.values()) != plan['movement_objective']:
        raise ValueError(f'inconsistent movement for {path}')
    return dict(makespan=plan['objective'], movement=plan['movement_objective'], **movement,
                artifact=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public', type=Path, required=True)
    parser.add_argument('--reserve', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for partition in ('public', 'reserve'):
        source = getattr(args, partition)
        for case, result in read(source)['cases'].items():
            for row in result['profiles']:
                strict = score(Path(row['cutoff_plan']), row['at_cutoff'])
                cooperative = score(Path(row['evidence'])/'plan.json', row['final'])
                rows.append(dict(partition=partition, case=case, profile=row['profile'],
                                 strict_cutoff=strict, cooperative_close=cooperative,
                                 objective_changed_after_cutoff=row['at_cutoff'] != row['final']))
    atomic_json(args.out, dict(scope='movement includes translations and turns, and excludes wait and service',
                               rows=rows))
    labels = ['partition', 'case', 'profile', 'objective_changed_after_cutoff']
    fields = ['makespan', 'movement', 'loaded', 'empty', 'artifact']
    headers = [*labels, *(f'{window}_{field}' for window in ('strict_cutoff', 'cooperative_close') for field in fields)]
    with args.out.with_suffix('.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        for row in rows:
            output = {key: row[key] for key in labels}
            for window in ('strict_cutoff', 'cooperative_close'):
                output.update({f'{window}_{field}': row[window][field] for field in fields})
            writer.writerow(output)


if __name__ == '__main__':
    main()
