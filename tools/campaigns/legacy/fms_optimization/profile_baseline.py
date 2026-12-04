"""Instrument the original planner in-process, independently of benchmark timing."""

import argparse
from collections import defaultdict
import cProfile
from functools import wraps
import json
from pathlib import Path
import pstats
from time import perf_counter

from fms.domain.schemas import load_instance
from fms.orchestration.state import atomic_json
from fms.routing import decomposed, parallel, parallel_events, parallel_missions, parallel_routes, parallel_timing
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.spatial import export_spatial


class StageClocks:
    """Charge nested functions exclusively to the currently active category."""

    def __init__(self):
        self.calls = defaultdict(int)
        self.seconds = defaultdict(float)
        self.stages = []

    def instrument(self, obj, member, category):
        original = getattr(obj, member)

        @wraps(original)
        def measured(*args, **kwargs):
            started = perf_counter()
            frame = [0.0]
            self.stages.append(frame)
            self.calls[category] += 1
            try:
                return original(*args, **kwargs)
            finally:
                elapsed = perf_counter() - started
                self.seconds[category] += elapsed - frame[0]
                self.stages.pop()
                if self.stages:
                    self.stages[-1][0] += elapsed

        setattr(obj, member, measured)


def run(args):
    args.out.mkdir(parents=True, exist_ok=False)
    instance = load_instance(args.instance)
    seed = json.loads(args.warm.read_text())
    clocks = StageClocks()
    for mod in (decomposed, parallel_events, parallel_timing):
        clocks.instrument(mod, 'budgeted_solve', 'cp_including_ledger')
    for mod in (decomposed, parallel_missions):
        clocks.instrument(mod, 'build_graph', 'routing_graph')
    for mod in (decomposed, parallel_missions, parallel_routes):
        clocks.instrument(mod, 'route', 'route_search')
    for mod, name in ((decomposed, 'build_model'), (parallel_timing, '_build_model')):
        clocks.instrument(mod, name, 'model_construction')
    for method in ('build_actions', 'build_fleet', 'build_collisions'):
        clocks.instrument(parallel_events._Model, method, 'model_construction')
    clocks.instrument(parallel, 'verify_bundle', 'candidate_validation_and_replay')
    clocks.instrument(parallel_missions, '_nearby_orders', 'ranking')
    clocks.instrument(parallel_missions, '_candidate_patterns', 'ranking')
    clocks.instrument(parallel_missions, '_itinerary', 'itinerary_assembly')

    profiler = cProfile.Profile()
    started = perf_counter()
    profiler.enable()
    try:
        plan = parallel_missions.solve(instance, root=Path.cwd(), max_seconds=args.seconds,
                                       max_iterations=4, warm_start=seed)
    finally:
        profiler.disable()
    wall = perf_counter() - started
    with (args.out / 'callgraph.txt').open('w') as stream:
        pstats.Stats(profiler, stream=stream).strip_dirs().sort_stats('tottime').print_stats(50)
    assert plan.status in {'OPTIMAL', 'FEASIBLE'}
    started = perf_counter()
    bundle = verify_bundle(instance, plan)
    replay = perf_counter() - started
    assert bundle['report']['executable']
    started = perf_counter()
    export_spatial(instance, bundle['trajectories'], bundle['trace'], bundle['report'], args.out)
    export = perf_counter() - started
    atomic_json(args.out / 'result.json', dict(
        objective=[plan.objective, plan.movement_objective], measured_under_profiler=True,
        planning_wall_seconds=wall, phases_exclusive_seconds=dict(clocks.seconds),
        other_planning_seconds=max(0, wall - sum(clocks.seconds.values())), calls=dict(clocks.calls),
        planning_solver_seconds=plan.metadata.get('cp_seconds'), final_replay_seconds=replay,
        export_seconds=export, configuration=instance.solver_config.model_dump(),
        source_snapshot=plan.code_snapshot, profile_limit_seconds=args.seconds,
    ))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', type=Path, required=True)
    parser.add_argument('--warm', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=24)
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args())
