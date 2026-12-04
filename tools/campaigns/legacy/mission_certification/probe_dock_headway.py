"""Spend a bounded solver window on the archived C3 ceiling model."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from resource import RUSAGE_SELF, getrusage

import ortools
from ortools.sat.python import cp_model

from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not isfinite(args.seconds) or args.seconds <= 0:
        parser.error("the additional search limit must be finite and positive")
    manifest_bytes = args.prepared.read_bytes()
    manifest = json.loads(manifest_bytes)
    root = Path.cwd()
    if manifest["source_snapshot"] != snapshot(root) or manifest["status"] != "prepared":
        parser.error("replay prepared ceilings on their frozen source")
    fixture = manifest["fixtures"][args.case]
    binary = (args.prepared.parent / fixture["prototype_model_file"]).read_bytes()
    if sha256(binary).hexdigest() != fixture["prototype_model_sha256"]:
        parser.error("the archived CP model differs from its manifest")
    model = cp_model.CpModel()
    model.proto.ParseFromString(binary)
    invalid = model.validate()
    if invalid:
        raise ValueError(invalid)
    args.out.mkdir(parents=True, exist_ok=False)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = args.seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    record = dict(status="running", case=args.case, scope=manifest["scope"],
                  prepared_manifest_sha256=sha256(manifest_bytes).hexdigest(), solver_version=ortools.__version__,
                  requested_seconds=args.seconds, workers=1, seed=0, fixture=fixture)
    result = args.out / "result.json"
    atomic_json(result, record)
    outcome = budgeted_solve(solver, model, root=root)
    status = solver.status_name(outcome.status)
    lower = fixture["floor_ticks"]
    if outcome.invoked:
        response = solver.response_proto.SerializeToString(deterministic=True)
        (args.out / "response.pb").write_bytes(response)
        record.update(response_sha256=sha256(response).hexdigest(), wall_solver_seconds=solver.wall_time,
                      branches=solver.num_branches, conflicts=solver.num_conflicts)
        if status == "INFEASIBLE":
            lower = fixture["ceiling_ticks"] + 1
    assert lower <= fixture["physical_makespan_ticks"]
    record.update(status=status, invoked=outcome.invoked, effective_seconds=outcome.allowance_seconds,
                  reason=outcome.reason, lower_bound_ticks=lower, peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss)
    atomic_json(result, record)
    print(json.dumps({key: value for key, value in record.items() if key != "fixture"}))


if __name__ == "__main__":
    main()
