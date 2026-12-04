"""Try bounded makespan ceilings and retain every proved floor and raw model."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import perf_counter

from fms.domain.schemas import Instance
from fms.orchestration.schemas import Budget
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.orchestration.supervisor import Supervisor
from fms.routing import mission_bounds, parallel_bounds
from fms.scheduling.handling_model import build_model


def next_ceiling(floor, upper, offset, tried):
    candidate = min(floor + offset, upper - 1)
    while candidate >= floor and candidate in tried:
        candidate -= 1
    return candidate if candidate >= floor else None


def archive_model(path, built):
    model = built.model.proto.SerializeToString(deterministic=True)
    path.write_bytes(model)
    return sha256(model).hexdigest()


def restore(args, expected):
    """Check command custody and recover completed proofs from an immutable run."""
    root = Path.cwd()
    receipt_content = args.resume_receipt.read_bytes()
    receipt = json.loads(receipt_content)
    if receipt["snapshot"] != expected["code_snapshot"] or receipt["exit_code"] not in {0, 124}:
        raise ValueError("the parent check must have completed or timed out on the same source snapshot")
    supervisor = Supervisor(root, Budget())
    state = supervisor._read()
    stored = state["commands"][receipt["id"]]
    if stored != receipt:
        raise ValueError("the parent receipt differs from the supervisor record")
    supervisor._check_receipts(state, [receipt["id"]], expected["code_snapshot"], receipt["session_id"],
                               require_success=False)

    path = args.resume.resolve()
    parent_bytes = path.read_bytes()
    digest = sha256(parent_bytes).hexdigest()
    if not path.is_relative_to(root) or receipt["output_artifacts"].get(str(path.relative_to(root))) != digest:
        raise ValueError("the parent checkpoint was not authenticated by the command")
    parent = json.loads(parent_bytes)
    keys = ("code_snapshot", "instance_hash", "scope", "proof_version", "bundle_sha256",
            "physical_makespan", "physical_movement", "analytic_lower_bound_ticks")
    if any(parent[key] != expected[key] for key in keys):
        raise ValueError("the parent checkpoint differs in scope, formulation or incumbent")
    archives = ([parent["baseline"]] if parent["baseline"] else []) + parent["steps"]
    for row in archives:
        if "proto_file" not in row:
            continue
        proto = path.parent / row["proto_file"]
        if (not proto.is_file() or sha256(proto.read_bytes()).hexdigest() != row["proto_sha256"]
                or receipt["output_artifacts"].get(str(proto.relative_to(root))) != row["proto_sha256"]):
            raise ValueError("a parent solver model failed authentication")
    lower, upper = parent["best_lower_bound_ticks"], parent["relaxation_upper_bound_ticks"]
    if not parent["analytic_lower_bound_ticks"] <= lower <= upper <= expected["physical_makespan"]:
        raise ValueError("the authenticated parent has contradictory bounds")
    provenance = {"checkpoint": str(path), "checkpoint_sha256": digest,
                  "receipt": receipt["id"], "receipt_sha256": sha256(receipt_content).hexdigest(),
                  "inherited_lower_bound_ticks": lower, "inherited_relaxation_upper_ticks": upper,
                  "inherited_recorded_solver_seconds": (parent["measured_solver_seconds"]
                      + (parent.get("resumed_from") or {}).get("inherited_recorded_solver_seconds", 0.0))}
    return provenance, {row["ceiling_ticks"] for row in parent["steps"] if row["status"] == "finished"
                         and row["solver"]["status"] in {"INFEASIBLE", "OPTIMAL"}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--baseline-seconds", type=float, required=True)
    parser.add_argument("--seconds-per-probe", type=float, required=True)
    parser.add_argument("--probes", type=int, required=True)
    parser.add_argument("--hint", action="store_true")
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--resume-receipt", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if (not isfinite(args.baseline_seconds) or args.baseline_seconds < 0
            or not isfinite(args.seconds_per_probe) or args.seconds_per_probe <= 0 or args.probes < 1):
        parser.error("explicit positive finite probe allowance and nonnegative baseline allowance required")
    if bool(args.resume) != bool(args.resume_receipt) or (args.resume and args.baseline_seconds):
        parser.error("resume requires both parent files and no additional baseline solve")
    start = perf_counter()
    raw = args.bundle.read_bytes()
    bundle = json.loads(raw)
    instance = Instance.model_validate(bundle["instance"])
    code = snapshot(Path.cwd())
    prior = mission_bounds.ordered_mission_bound(instance, max_seconds=0, code_snapshot=code)
    gap = mission_bounds.gap_against_exact_mission_plan(instance, prior, bundle["plan"])
    if gap["status"] not in {"bounded_incumbent", "primary_optimum_proven"}:
        parser.error("a validated physical incumbent in the exact scope is required")
    upper = gap["makespan_ticks"]
    floor = prior["lower_bound_ticks"]
    results = {
        "bundle_path": str(args.bundle.resolve()), "bundle_sha256": sha256(raw).hexdigest(),
        "scope": mission_bounds.SCOPE, "proof_version": mission_bounds.PROOF_VERSION,
        "code_snapshot": code, "instance_hash": instance.content_hash(),
        "exact_witness": gap["exact_mission_witness"], "trace_hash": gap["nominal_replay_trace_hash"],
        "physical_makespan": upper, "physical_movement": bundle["plan"]["movement_objective"],
        "analytic_lower_bound_ticks": floor, "initial_bound": prior, "baseline": None, "steps": [],
        "requested_solver_seconds": args.baseline_seconds + args.probes * args.seconds_per_probe,
        "status": "running",
    }
    tried = set()
    if args.resume:
        parent, tried = restore(args, results)
        results["resumed_from"] = parent
        floor = parent["inherited_lower_bound_ticks"]
        upper = parent["inherited_relaxation_upper_ticks"]
    args.out.mkdir(parents=True, exist_ok=False)
    path = args.out / "checkpoint.json"

    def checkpoint():
        results.update(
            best_lower_bound_ticks=floor, relaxation_upper_bound_ticks=upper,
            relaxation_optimum_proven=floor == upper,
            physical_primary_optimum_proven=floor == results["physical_makespan"],
            absolute_gap_ticks=results["physical_makespan"] - floor,
            relative_gap=(results["physical_makespan"] - floor) / results["physical_makespan"],
            measured_solver_seconds=sum(row["solver"]["runtime_seconds"]
                                        for row in results["steps"] if row["status"] == "finished")
            + (results["baseline"]["result"]["baseline"]["solver"]["runtime_seconds"]
               if results["baseline"] else 0.0),
            wall_seconds=perf_counter() - start, peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss,
        )
        atomic_json(path, results)

    checkpoint()
    if args.baseline_seconds and floor < upper:
        prior = mission_bounds.ordered_mission_bound(
            instance, max_seconds=args.baseline_seconds, baseline_seconds=args.baseline_seconds,
            code_snapshot=code,
        )
        tested = prior["baseline"]["solver"]
        if prior["status"] != "BOUND" or prior["lower_bound_ticks"] > upper:
            raise ValueError("baseline contradicts the validated physical incumbent")
        baseline = build_model(instance, fleet=True, spatial=True)
        parallel_bounds._add_transport_relaxation(instance, baseline, scope=parallel_bounds.EXACT_SCOPE)
        proto = args.out / "baseline.pb"
        hashed = archive_model(proto, baseline)
        if tested["model_sha256"] is not None and tested["model_sha256"] != hashed:
            raise ValueError("baseline model hash differs from the archived proto")
        floor = max(floor, prior["lower_bound_ticks"])
        results["baseline"] = {"result": prior, "proto_file": proto.name, "proto_sha256": hashed}
        checkpoint()

    offset = 0
    for number in range(1, args.probes + 1):
        ceiling = next_ceiling(floor, upper, offset, tried)
        if ceiling is None:
            break
        tried.add(ceiling)
        proto = args.out / f"step_{number:02d}.pb"
        row = {"probe": number, "ceiling_ticks": ceiling, "prior_floor_ticks": floor,
               "prior_relaxation_upper_ticks": upper, "status": "running"}
        results["steps"].append(row)
        checkpoint()

        def extend(instance, built):
            built.model.add(built.makespan >= floor)
            built.model.add(built.makespan <= ceiling)
            details = mission_bounds._add_ordered_missions(
                instance, built, hint_plan=bundle["plan"] if args.hint else None,
            )
            row.update(proto_file=proto.name, proto_sha256=archive_model(proto, built))
            checkpoint()
            return details

        probe = parallel_bounds._relaxation_bound(
            instance, scope=parallel_bounds.EXACT_SCOPE, root=None, max_seconds=args.seconds_per_probe,
            code_snapshot=code, extend_model=extend,
        )
        solver = probe["solver"]
        if solver["model_sha256"] is not None and solver["model_sha256"] != row["proto_sha256"]:
            raise ValueError("probe model hash differs from the archived proto")
        raw_status = solver["status"]
        row.update(status="finished", solver=solver, components=probe["components"],
                   build_runtime_seconds=probe["build_runtime_seconds"],
                   wall_runtime_seconds=probe["wall_runtime_seconds"], diagnostics=probe["diagnostics"])
        # A timeout never excludes a ceiling. A relaxed incumbent can guide
        # the next ceiling but does not replace the physical incumbent.
        if solver["invoked"] and raw_status == "INFEASIBLE":
            floor = ceiling + 1
            offset = min(12, 2 * offset + 1)
        elif solver["relaxed_incumbent_ticks"] is not None:
            upper = min(upper, solver["relaxed_incumbent_ticks"])
            offset = max(0, (upper - floor - 1) // 2)
        else:
            offset //= 2
        row.update(proved_floor_ticks=floor, relaxation_upper_ticks=upper)
        checkpoint()
        if floor > upper:
            raise ValueError("proofs give contradictory bounds in the same exact scope")
        print("probe", number, "ceiling", ceiling, raw_status, "floor", floor, "relaxed_upper", upper, flush=True)
    results["status"] = "finished"
    checkpoint()


if __name__ == "__main__":
    main()
