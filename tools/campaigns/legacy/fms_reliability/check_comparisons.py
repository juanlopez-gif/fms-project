"""Replay the actual cutoff checkpoint of each benchmark and index its evidence."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def check(folder):
    result = read(folder/'result.json')
    cutoff = result['operator_wall_seconds']
    history = read(folder/'progress.json') if (folder/'progress.json').exists() else []
    events = [(index, event) for index, event in enumerate(history, 1)
              if event['elapsed_seconds'] <= cutoff]
    assert all(a['elapsed_seconds'] <= b['elapsed_seconds'] for a, b in zip(history, history[1:]))
    assert all((a['objective'], a['movement']) > (b['objective'], b['movement'])
               for a, b in zip(history, history[1:]))
    instance = load_instance(folder/'instance.json')
    assert instance.content_hash() == result['instance_hash']
    prefix = dict(profile=result['profile'], policy=result['policy'], cutoff_seconds=cutoff,
                  result=result, benchmark_directory=str(folder.resolve()), result_sha256=sha(folder/'result.json'),
                  instance_hash=instance.content_hash(), source_snapshot=result['source_snapshot'])
    if not events:
        assert result['last_validated_by_cutoff'] is None
        return dict(**prefix, cutoff=None)
    index, event = events[-1]
    plan_path = folder/'incumbents'/f'{index:03d}.json'
    plan = SpatialSolution.model_validate_json(plan_path.read_text())
    fingerprint = digest({
        'actions': [row.model_dump(mode='json') for row in plan.actions],
        'trajectory': [row.model_dump(mode='json') for row in plan.trajectories],
    })
    assert event == result['last_validated_by_cutoff'] and fingerprint == event['action_trajectory_hash']
    assert (plan.objective, plan.movement_objective) == (event['objective'], event['movement'])
    bundle = verify_bundle(instance, plan, code_snapshot=result['source_snapshot'])
    assert bundle['report']['executable']
    assert bundle['report']['status'] == event['status']
    return dict(**prefix, cutoff=event, plan=str(plan_path), plan_sha256=sha(plan_path),
                replay_trace_hash=digest(bundle['trace']), replay_report_hash=digest(bundle['report']),
                checkpoints={str(t): next((e for _, e in reversed(events) if e['elapsed_seconds'] <= t), None)
                             for t in sorted({15, 30, 60, 75, cutoff}) if t <= cutoff})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('folder', nargs='+', type=Path)
    args = parser.parse_args()
    atomic_json(args.out, {folder.name: check(folder) for folder in args.folder})
