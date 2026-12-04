"""Reproduce the graph-complete exact reference for one control."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.spacetime_model import solve
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import bundle_metrics
from fms.visualization.spatial import export_spatial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=('machine_mode', 'static_blocker'))
    parser.add_argument('--prepared', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    prepared = json.loads((args.prepared / 'oracle.json').read_text())
    oracle = prepared[args.case]
    expected = oracle['minimum'] if args.case == 'machine_mode' else [
        oracle['finite_graph']['makespan'], oracle['finite_graph']['movement']
    ]
    path = args.prepared / f'{args.case}.json'
    instance = load_instance(path)
    root, started = Path.cwd(), perf_counter()
    source = snapshot(root)
    plan = solve(instance, root=root, code_snapshot=source, max_build_seconds=8)
    elapsed = perf_counter() - started
    atomic_json(args.out / 'plan.json', plan.model_dump())
    result = dict(scope='joint CP-SAT over generated finite route graph', source_snapshot=source,
                  status=plan.status, passes=[p.model_dump() for p in plan.optimization_passes],
                  lexicographic_optimal=plan.lexicographic_optimal,
                  observed=[plan.objective, plan.movement_objective], expected=expected,
                  solver_config=instance.solver_config.model_dump(), wall_seconds=elapsed,
                  build_seconds=plan.build_runtime, solver_seconds=plan.runtime,
                  instance_sha256=sha256(path.read_bytes()).hexdigest(), instance_hash=instance.content_hash())
    result['executable'] = False
    if plan.status in {'OPTIMAL', 'FEASIBLE'}:
        start = perf_counter()
        bundle = dict(instance=instance.model_dump(), **verify_bundle(instance, plan))
        result['executable'] = bundle['report']['executable']
        result['final_replay_seconds'] = perf_counter() - start
        atomic_json(args.out / 'bundle.json', bundle)
        if result['executable']:
            atomic_json(args.out / 'metrics.json', bundle_metrics(bundle))
            export_spatial(instance, bundle['trajectories'], bundle['trace'], bundle['report'], args.out)
            result['plan_hash'] = bundle['report']['plan_hash']
            result['trace_hash'] = bundle['report']['trace_hash']
    result['corroborated'] = (result['executable'] and plan.lexicographic_optimal
                              and result['observed'] == expected)
    atomic_json(args.out / 'result.json', result)
    print(json.dumps(result), flush=True)
    return 0 if result['corroborated'] else 4


if __name__ == '__main__':
    raise SystemExit(main())
