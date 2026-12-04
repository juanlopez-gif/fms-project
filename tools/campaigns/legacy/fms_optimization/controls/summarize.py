"""Collect control results and attributable solver deltas from supervisor receipts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from fms.orchestration.state import atomic_json


HERE = Path(__file__).resolve().parent


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('id')
    args = parser.parse_args()
    directory = HERE / args.id
    evidence = {}
    total_wall = total_cp = 0.0
    expected = ('prepare', 'reference-machine_mode', 'reference-static_blocker',
                'warm-machine-parallel', 'warm-machine-missions', 'warm-machine-portfolio',
                'machine-no-modes', 'cold-static-blocker')
    for label in expected:
        receipt_path = HERE.parent / 'receipts' / f'{args.id}-{label}.json'
        if not receipt_path.is_file():
            evidence[label] = {'complete': False}
            continue
        receipt = json.loads(receipt_path.read_text())
        cp = receipt['solver_after']['measured_seconds'] - receipt['solver_before']['measured_seconds']
        total_cp += cp
        total_wall += receipt['wall_seconds']
        case = directory / label
        item = dict(complete=True, receipt_sha256=digest(receipt_path), status=receipt['status'],
                    exit_code=receipt['exit_code'], solver_seconds_delta=cp,
                    wall_seconds=receipt['wall_seconds'], root_cwd=receipt['cwd'], source=receipt['source_snapshot'],
                    peak_child_rss_kib=receipt['child_max_rss_kib'])
        if (path := case / 'result.json').is_file():
            result = json.loads(path.read_text())
            item['result_sha256'] = digest(path)
            item['executable'] = result['executable']
            item['pair'] = result.get('observed', [result.get('objective'), result.get('movement')])
            if 'passes' in result:
                item['certified_passes'] = result['passes']
                item['lexicographic_optimal_finite_graph'] = result['corroborated']
            if 'last_validated_by_cutoff' in result:
                item['incumbent_at_common_wall_cutoff'] = result['last_validated_by_cutoff']
                item['common_wall_cutoff_seconds'] = result['operator_wall_seconds']
                item['first_solution_seconds'] = result['first_solution_seconds']
                item['start'] = result['start']
                item['start_sha256'] = result['seed_file_sha256']
                item['policy'] = result['policy']
        if (path := case / 'bundle.json').is_file():
            bundle = json.loads(path.read_text())
            plan = bundle['plan']
            item['bundle_sha256'] = digest(path)
            item['plan_hash'] = bundle['report']['plan_hash']
            item['trace_hash'] = bundle['report']['trace_hash']
            item['assignments'] = plan['assignments']
            item['first_loaded_path'] = [row for row in plan['trajectories'] if row['action_id'] in {
                a['id'] for a in plan['actions'] if a['type'] == 'MOVE' and a['mission_id'].endswith('/0')
            }]
            item['retained_mode_attempts'] = [
                {k: row.get(k) for k in ('stage', 'objective', 'movement', 'selection', 'validation', 'status')}
                for row in plan['metadata'].get('search_attempts', [])
                if row.get('retained') and row['stage'].startswith('joint_mode')
            ]
        if label == 'prepare' and (path := directory / 'prepared/oracle.json').is_file():
            item['oracle_sha256'] = digest(path)
        evidence[label] = item
    aggregate = dict(evidence=evidence, measured_solver_seconds=total_cp, measured_command_wall_seconds=total_wall,
                     owners=['/root/opt_controls'])
    atomic_json(directory / 'summary.json', aggregate)
    print(json.dumps(aggregate, ensure_ascii=False))


if __name__ == '__main__':
    main()
