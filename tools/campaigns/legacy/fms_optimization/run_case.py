"""Benchmark one solver/profile from identical inputs and preserve every incumbent step."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import resource
from time import perf_counter, process_time

from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_missions
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import bundle_metrics
from fms.visualization.spatial import export_spatial


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', type=Path, required=True)
    parser.add_argument('--profile', choices=('parallel', 'missions', 'portfolio'), required=True)
    parser.add_argument('--seconds', type=float, required=True)
    parser.add_argument('--iterations', type=int, default=12)
    parser.add_argument('--warm-start', type=Path)
    parser.add_argument('--policy', default='portfolio')
    parser.add_argument('--cold-seed-share', type=float)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--render', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    instance = load_instance(args.instance)
    warm = json.loads(args.warm_start.read_text()) if args.warm_start else None
    source = snapshot(Path.cwd())
    settings = dict(profile=args.profile, policy=args.policy, cold_seed_share=args.cold_seed_share,
                    operator_wall_seconds=args.seconds,
                    max_iterations=args.iterations, source_snapshot=source,
                    instance_sha256=file_hash(args.instance), instance_hash=instance.content_hash(),
                    seed_file_sha256=file_hash(args.warm_start) if args.warm_start else None,
                    start='cold' if warm is None else 'warm', solver_config=instance.solver_config.model_dump(),
                    instrument_sha256=file_hash(Path(__file__)))
    atomic_json(args.out / 'configuration.json', settings)
    atomic_json(args.out / 'instance.json', instance.model_dump())
    history = []
    options = {}
    solve = parallel.solve if args.profile == 'parallel' else parallel_missions.solve
    if args.profile == 'portfolio':
        from fms.routing import portfolio
        solve = portfolio.solve
        options['policy'] = args.policy
        if args.cold_seed_share is not None:
            options['cold_seed_share'] = args.cold_seed_share

    def progress(row):
        history.append(row)
        atomic_json(args.out / 'progress.json', history)

    def retain(plan):
        atomic_json(args.out / 'incumbent.json', plan.model_dump())
        atomic_json(args.out / 'incumbents' / f'{len(history):03d}.json', plan.model_dump())

    start, cpu = perf_counter(), process_time()
    plan = solve(instance, code_snapshot=source, root=Path.cwd(), max_seconds=args.seconds,
                 max_iterations=args.iterations, warm_start=warm, progress=progress, on_incumbent=retain, **options)
    elapsed = perf_counter() - start
    result = dict(**settings, status=plan.status, executable=False, objective=plan.objective,
                  movement=plan.movement_objective, planning_wall_seconds=elapsed,
                  planning_cpu_seconds=process_time()-cpu, model_build_seconds=plan.build_runtime,
                  reported_cp_seconds=plan.metadata.get('cp_seconds'),
                  last_validated_by_cutoff=next((row for row in reversed(history)
                                                 if row['elapsed_seconds'] <= args.seconds), None),
                  first_solution_seconds=history[0]['elapsed_seconds'] if history else None,
                  improvements=max(0, len(history)-1), stop_reason=plan.metadata.get('stop_reason'))
    atomic_json(args.out / 'plan.json', plan.model_dump())
    if plan.status in {'OPTIMAL', 'FEASIBLE'}:
        tick = perf_counter()
        bundle = dict(instance=instance.model_dump(), **verify_bundle(instance, plan, code_snapshot=source))
        result['last_replay_seconds'] = perf_counter() - tick
        result['executable'] = bundle['report']['executable']
        atomic_json(args.out / 'bundle.json', bundle)
        if result['executable']:
            metrics = bundle_metrics(bundle)
            atomic_json(args.out / 'metrics.json', metrics)
            result.update(loaded_movement=metrics['loaded_movement'], empty_movement=metrics['empty_movement'],
                          bundle_sha256=file_hash(args.out / 'bundle.json'))
            if args.render:
                tick = perf_counter()
                export_spatial(instance, bundle['trajectories'], bundle['trace'], bundle['report'], args.out)
                result['export_seconds'] = perf_counter() - tick
    result['peak_rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    atomic_json(args.out / 'result.json', result)
    print(json.dumps(result), flush=True)
    return 0 if result['executable'] else 4


if __name__ == '__main__':
    raise SystemExit(main())
