"""Improve the lower bound in the unchanged C1 relaxation with a verified ceiling."""

import argparse
from hashlib import sha256
import json
from math import floor, isfinite
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import perf_counter

import ortools
from ortools.sat.python import cp_model

from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json
from fms.orchestration.supervisor import Supervisor
from fms.routing import mission_bounds, parallel_bounds
from fms.scheduling.handling_model import build_model
from fms.simulation.spacetime_replay import validate_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--prior-proof", type=Path, required=True)
    parser.add_argument("--prior-receipt", type=Path, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not isfinite(args.seconds) or args.seconds <= 0:
        parser.error("supply a finite positive CP budget")
    root = Path.cwd()
    code = snapshot(root)
    prior_bytes = args.prior_proof.read_bytes()
    prior = json.loads(prior_bytes)
    receipt = json.loads(args.prior_receipt.read_text())
    authority = Supervisor(root)
    state = authority._read()
    if state["commands"][receipt["id"]] != receipt:
        raise ValueError("prior receipt differs from the journal")
    authority._check_receipts(state, [receipt["id"]], code, receipt["session_id"])
    prior_sha = sha256(prior_bytes).hexdigest()
    path = str(args.prior_proof.resolve().relative_to(root))
    if receipt["output_artifacts"].get(path) != prior_sha or not prior["invoked"] or prior["status"] != "INFEASIBLE":
        raise ValueError("prior infeasibility proof is not authenticated")
    certified_floor = prior["lower_bound_ticks"]
    assert certified_floor == prior["ceiling_ticks"] + 1

    raw = args.bundle.read_bytes()
    bundle = json.loads(raw)
    instance = validate_bundle(bundle)
    exact = mission_bounds.exact_mission_witness(instance, bundle["plan"])
    upper = bundle["plan"]["objective"]
    if (not bundle["report"]["executable"] or not exact["valid"] or prior["scope"] != mission_bounds.SCOPE
            or prior["instance_hash"] != instance.content_hash() or not certified_floor <= upper or upper > 2**53
            or upper != prior["validated_upper_ticks"]):
        raise ValueError("no comparable physical incumbent for this relaxation")
    start = perf_counter()
    built = build_model(instance, fleet=True, spatial=True)
    parallel_bounds._add_transport_relaxation(instance, built, scope=parallel_bounds.EXACT_SCOPE)
    built.model.add(built.makespan >= certified_floor)
    built.model.add(built.makespan <= upper)
    components = mission_bounds._add_ordered_missions(instance, built, hint_plan=bundle["plan"])
    invalid = built.model.validate()
    if invalid:
        raise ValueError(invalid)
    body = built.model.proto.SerializeToString(deterministic=True)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "model.pb").write_bytes(body)
    record = dict(status="running", source_snapshot=code, instance_hash=instance.content_hash(),
                  scope=mission_bounds.SCOPE, proof_version=mission_bounds.PROOF_VERSION,
                  prior_proof_sha256=prior_sha, prior_receipt=receipt["id"], inherited_lower_ticks=certified_floor,
                  validated_upper_ticks=upper, physical_movement=bundle["plan"]["movement_objective"],
                  physical_bundle_sha256=sha256(raw).hexdigest(), model_sha256=sha256(body).hexdigest(),
                  bound_artifact_kind="CP-SAT objective lower bound on the exact C1 relaxation",
                  ortools_version=ortools.__version__, workers=4, seed=1, requested_seconds=args.seconds,
                  components=components, build_seconds=perf_counter()-start)
    output = args.out / "result.json"
    atomic_json(output, record)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = args.seconds
    solver.parameters.num_search_workers = 4
    solver.parameters.random_seed = 1
    history = []
    start = perf_counter()
    solver.best_bound_callback = lambda bound: history.append([perf_counter() - start, bound])
    outcome = budgeted_solve(solver, built.model, root=root)
    status = solver.status_name(outcome.status)
    candidate = certified_floor
    if outcome.invoked:
        response = solver.response_proto.SerializeToString(deterministic=True)
        (args.out / "response.pb").write_bytes(response)
        record.update(response_sha256=sha256(response).hexdigest(), solver_seconds=solver.wall_time,
                      branches=solver.num_branches, conflicts=solver.num_conflicts,
                      raw_objective_bound_ticks=solver.best_objective_bound,
                      lower_bound_observations=[entry for entry in history if isfinite(entry[1])])
        if status in {"OPTIMAL", "FEASIBLE", "UNKNOWN"}:
            bound = solver.best_objective_bound
            if isfinite(bound) and 0 <= bound <= upper:
                candidate = max(candidate, floor(bound))
        if status in {"OPTIMAL", "FEASIBLE"}:
            value = solver.value(built.makespan)
            if not candidate <= value <= upper:
                raise ValueError("objective bound contradicts the relaxation incumbent")
            record["relaxed_incumbent_ticks"] = value
    if status in {"INFEASIBLE", "MODEL_INVALID"}:
        raise ValueError("relaxation contradicts the certified inclusion or has an invalid model")
    record.update(status=status, lower_bound_ticks=candidate, invoked=outcome.invoked, reason=outcome.reason,
                  absolute_gap_ticks=upper-candidate, effective_seconds=outcome.allowance_seconds,
                  peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss)
    atomic_json(output, record)
    print(json.dumps({key: value for key, value in record.items() if key not in {"components", "lower_bound_observations"}}))


if __name__ == "__main__":
    main()
