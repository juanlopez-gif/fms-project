"""Measure the joint reference construction without allocating its full demo tables."""

import argparse
from itertools import combinations
import json
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import monotonic, perf_counter

from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.graph import build_graph
from fms.routing.spacetime_model import BuildBudgetExceeded, build_model, expand_graph


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, required=True)
    parser.add_argument("--build-seconds", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 0 <= args.build_seconds <= 20:
        parser.error("choose a construction allowance from zero to 20 seconds")
    instance = load_instance(args.instance)
    deadline = monotonic() + 20
    start = perf_counter()
    graphs = {vehicle.id: build_graph(instance, vehicle, use_cache=False, deadline=deadline)
              for vehicle in instance.vehicles}
    graph_seconds = perf_counter() - start
    start = perf_counter()
    complexity = {}
    for vehicle in instance.vehicles:
        graph = graphs[vehicle.id]
        automaton = expand_graph(instance, vehicle, graph, deadline=deadline)
        complexity[vehicle.id] = dict(graph_nodes=len(graph["nodes"]), orientations=len(automaton["yaws"]),
                                      states=len(automaton["states"]), transitions=len(automaton["transitions"]))
    automata_seconds = perf_counter() - start
    rows = [row["transitions"] for row in complexity.values()]
    pair_work = sum(a * b for a, b in combinations(rows, 2))
    transition_rows = instance.horizon * sum(rows)
    profile = dict(instance_hash=instance.content_hash(), source_snapshot=snapshot(Path.cwd()),
                   horizon=instance.horizon, graph_seconds=graph_seconds, automata_seconds=automata_seconds,
                   automata=complexity, transition_table_rows_at_horizon=transition_rows,
                   transition_tuple_cells_at_horizon=3 * transition_rows,
                   pair_transition_conflict_checks_before_tick_replication=pair_work,
                   build_allowance_seconds=args.build_seconds, cp_solver_seconds=0.0,
                   peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss)
    profile["build_status"] = "started" if args.build_seconds else "not_requested"
    atomic_json(args.out, profile)
    if not args.build_seconds:
        print(json.dumps(profile, indent=2))
        return
    start = perf_counter()
    try:
        built = build_model(instance, graphs, max_build_seconds=args.build_seconds)
    except BuildBudgetExceeded as error:
        profile.update(build_status="BUDGET_EXHAUSTED", reason=str(error))
    else:
        profile.update(build_status="BUILT", variables=len(built.model.proto.variables),
                       constraints=len(built.model.proto.constraints),
                       serialized_bytes=built.model.proto.ByteSize())
        start_validation = perf_counter()
        profile.update(validation=built.model.validate(), validation_seconds=perf_counter()-start_validation)
    profile.update(model_stage_seconds=perf_counter()-start, peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss)
    atomic_json(args.out, profile)
    print(json.dumps(profile, indent=2))


if __name__ == "__main__":
    main()
