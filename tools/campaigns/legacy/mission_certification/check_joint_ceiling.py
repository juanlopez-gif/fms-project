"""Try to disprove a strictly better objective using the full finite joint model."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import perf_counter

import ortools
from ortools.sat.python import cp_model

from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json
from fms.routing.spacetime_model import _extract, build_model
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import validate_bundle, verify_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--objective", choices=("makespan", "movement"), required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not isfinite(args.seconds) or args.seconds <= 0:
        parser.error("the local solver allowance must be finite and positive")
    bundle_bytes = args.bundle.read_bytes()
    bundle = json.loads(bundle_bytes)
    instance = validate_bundle(bundle)
    if not bundle["report"]["executable"]:
        parser.error("the reference bundle must replay successfully")
    primary, secondary = (bundle["plan"][key] for key in ("objective", "movement_objective"))
    args.out.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    built = build_model(instance)
    if args.objective == "makespan":
        built.model.add(built.makespan <= primary - 1)
    else:
        built.model.add(built.makespan == primary)
        built.model.add(built.spatial["movement"] <= secondary - 1)
    built.model.clear_objective()
    validation_start = perf_counter()
    error = built.model.validate()
    validation_seconds = perf_counter()-validation_start
    if error:
        raise ValueError(error)
    model = built.model.proto.SerializeToString(deterministic=True)
    (args.out / "model.pb").write_bytes(model)
    record = dict(status="running", objective=args.objective, reference=[primary, secondary],
                  source_snapshot=snapshot(Path.cwd()), bundle_sha256=sha256(bundle_bytes).hexdigest(),
                  instance_hash=instance.content_hash(), scope="full spatial-reference finite graph and original horizon",
                  horizon=instance.horizon, model_sha256=sha256(model).hexdigest(),
                  solver_version=ortools.__version__, requested_seconds=args.seconds, workers=1, seed=0,
                  build_seconds=validation_start-start, validation_seconds=validation_seconds,
                  variables=len(built.model.proto.variables), constraints=len(built.model.proto.constraints))
    path = args.out / "result.json"
    atomic_json(path, record)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = args.seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    outcome = budgeted_solve(solver, built.model, root=Path.cwd())
    status = solver.status_name(outcome.status)
    if outcome.invoked:
        response = solver.response_proto.SerializeToString(deterministic=True)
        (args.out / "response.pb").write_bytes(response)
        record.update(response_sha256=sha256(response).hexdigest(), runtime_seconds=solver.wall_time,
                      conflicts=solver.num_conflicts, branches=solver.num_branches)
    if status in {"FEASIBLE", "OPTIMAL"}:
        candidate = assemble(instance, *_extract(instance, built, solver), code_snapshot=record["source_snapshot"],
                             solver_version=ortools.__version__, method="joint_cp_sat", status="FEASIBLE",
                             objective=solver.value(built.makespan), best_bound=0.0, gap=1.0)
        checked = verify_bundle(instance, candidate, code_snapshot=record["source_snapshot"])
        atomic_json(args.out / "candidate.json", dict(instance=instance.model_dump(), **checked))
        record.update(candidate=[candidate.objective, candidate.movement_objective], executable=checked["report"]["executable"])
    record.update(status=status, disproved_strict_improvement=outcome.invoked and status == "INFEASIBLE",
                  invoked=outcome.invoked, effective_seconds=outcome.allowance_seconds, reason=outcome.reason,
                  peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss)
    atomic_json(path, record)
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
