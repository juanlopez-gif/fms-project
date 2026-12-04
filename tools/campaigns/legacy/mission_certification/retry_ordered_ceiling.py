"""Repeat one authenticated C1 ceiling with new search settings and unchanged constraints."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import perf_counter

import ortools
from ortools.sat.python import cp_model

from fms.orchestration.schemas import Budget
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json
from fms.orchestration.supervisor import Supervisor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--ceiling", type=int, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not isfinite(args.seconds) or args.seconds <= 0 or args.workers < 1:
        parser.error("a finite positive allowance and a positive worker count are required")
    root = Path.cwd()
    code = snapshot(root)
    receipt = json.loads(args.receipt.read_text())
    supervisor = Supervisor(root, Budget())
    state = supervisor._read()
    if state["commands"][receipt["id"]] != receipt:
        raise ValueError("the parent receipt differs from its journal")
    supervisor._check_receipts(state, [receipt["id"]], code, receipt["session_id"])

    def origin(path):
        data = path.read_bytes()
        path = str(path.resolve().relative_to(root))
        if sha256(data).hexdigest() != receipt["output_artifacts"].get(path):
            raise ValueError(f"unauthenticated parent artifact {path}")
        return data

    parent_data = origin(args.parent)
    parent = json.loads(parent_data)
    matches = [row for row in parent["steps"] if row["ceiling_ticks"] == args.ceiling and row["status"] == "finished"]
    if len(matches) != 1 or parent["code_snapshot"] != code or args.ceiling < parent["best_lower_bound_ticks"]:
        parser.error("supply a unique completed attempt whose ceiling remains open in the parent")
    step = matches[0]
    body = origin(args.parent.parent / step["proto_file"])
    model_sha = sha256(body).hexdigest()
    if model_sha != step["proto_sha256"] or step["solver"]["status"] != "UNKNOWN":
        parser.error("select an unresolved, matching proto")
    model = cp_model.CpModel()
    model.proto.ParseFromString(body)
    error = model.validate()
    if error:
        raise ValueError(error)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "model.pb").write_bytes(body)
    wall = perf_counter()
    evaluation = dict(status="running", code_snapshot=code, model_sha256=model_sha,
                      parent_sha256=sha256(parent_data).hexdigest(), parent_receipt=receipt["id"],
                      instance_hash=parent["instance_hash"], scope=parent["scope"],
                      ceiling_ticks=args.ceiling, validated_upper_ticks=parent["physical_makespan"],
                      prior_lower_ticks=parent["best_lower_bound_ticks"], requested_seconds=args.seconds,
                      workers=args.workers, seed=args.seed, ortools_version=ortools.__version__)
    destination = args.out / "result.json"
    atomic_json(destination, evaluation)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = args.seconds
    solver.parameters.num_search_workers = args.workers
    solver.parameters.random_seed = args.seed
    outcome = budgeted_solve(solver, model, root=root)
    status = solver.status_name(outcome.status)
    lower = parent["best_lower_bound_ticks"]
    if outcome.invoked:
        response = solver.response_proto.SerializeToString(deterministic=True)
        (args.out / "response.pb").write_bytes(response)
        evaluation.update(solver_seconds=solver.wall_time, response_sha256=sha256(response).hexdigest(),
                          branches=solver.num_branches, conflicts=solver.num_conflicts,
                          solver_bound_raw=solver.best_objective_bound)
        if status == "INFEASIBLE":
            lower = args.ceiling + 1
        if status in {"FEASIBLE", "OPTIMAL"}:
            evaluation["relaxed_incumbent_ticks"] = solver.objective_value
    assert lower <= parent["physical_makespan"]
    evaluation.update(status=status, lower_bound_ticks=lower, invoked=outcome.invoked, reason=outcome.reason,
                      effective_seconds=outcome.allowance_seconds, wall_seconds=perf_counter()-wall,
                      peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss,
                      absolute_gap_ticks=parent["physical_makespan"]-lower)
    atomic_json(destination, evaluation)
    print(json.dumps(evaluation, indent=2))


if __name__ == "__main__":
    main()
