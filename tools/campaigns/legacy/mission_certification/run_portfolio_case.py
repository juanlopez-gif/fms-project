"""Benchmark the released parallel and candidate mission schedulers fairly."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import resource
import time

from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_missions
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest
from fms.visualization.spatial import export_spatial

from measure_missions import analyse


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, required=True)
    parser.add_argument("--profile", choices=("parallel", "missions"), required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--warm-start", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    root = Path.cwd()
    code = snapshot(root)
    instance = load_instance(args.instance)
    seed = json.loads(args.warm_start.read_text()) if args.warm_start else None
    configuration = dict(source_snapshot=code, input_sha256=file_hash(args.instance), input_path=str(args.instance),
                         experiment_sha256=file_hash(Path(__file__)),
                         instance_hash=instance.content_hash(), profile=args.profile,
                         start="warm" if seed is not None else "cold",
                         seed_sha256=file_hash(args.warm_start) if args.warm_start else None,
                         requested_wall_seconds=args.seconds, maximum_iterations=args.iterations,
                         solver_config=instance.solver_config.model_dump())
    atomic_json(args.out / "instance.json", instance.model_dump())
    atomic_json(args.out / "configuration.json", configuration)
    progress = []

    def record(entry):
        progress.append(entry)
        atomic_json(args.out / "progress.json", progress)

    def retain(plan):
        atomic_json(args.out / "incumbent.json", plan.model_dump())

    solver = parallel_missions.solve if args.profile == "missions" else parallel.solve
    inputs = dict(code_snapshot=code, root=root, max_seconds=args.seconds, max_iterations=args.iterations,
                  warm_start=seed, progress=record)
    if args.profile == "missions":
        inputs["on_incumbent"] = retain
        inputs["on_mission_incumbent"] = lambda plan: atomic_json(args.out / "mission_incumbent.json", plan.model_dump())
    begin, cpu_start = time.perf_counter(), time.process_time()
    plan = solver(instance, **inputs)
    planning = time.perf_counter() - begin
    cpu = time.process_time() - cpu_start
    atomic_json(args.out / "plan.json", plan.model_dump())
    valid, evidence = False, None
    if plan.status in {"OPTIMAL", "FEASIBLE"}:
        bundle = dict(instance=instance.model_dump(), **verify_bundle(instance, plan, code_snapshot=code))
        atomic_json(args.out / "bundle.json", bundle)
        valid = bundle["report"]["executable"]
        if valid:
            evidence = analyse(bundle)
            atomic_json(args.out / "mission_metrics.json", evidence)
            if args.render:
                export_spatial(instance, bundle["trajectories"], bundle["trace"], bundle["report"], args.out)
    status = dict(**configuration, status=plan.status, executable=valid, objective=plan.objective, movement=plan.movement_objective,
                  planning_wall_seconds=planning, planning_cpu_seconds=cpu,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  incumbent_count=len(progress), first_validated_seconds=progress[0]["elapsed_seconds"] if progress else None,
                  reported_cp_seconds=plan.metadata.get("cp_seconds"), stop_reason=plan.metadata.get("stop_reason"))
    if evidence is not None:
        status.update(interleavings=len(evidence["interleavings"]), handoffs=len(evidence["handoffs"]),
                      trace_hash=evidence["trace_hash"], plan_hash=evidence["plan_hash"])
    mission_evidence = plan.metadata.get("best_mission_candidate")
    status.update(winning_stage=plan.metadata.get("winning_stage"), mission_candidate=mission_evidence)
    if mission_evidence is not None:
        mission_plan = json.loads((args.out / "mission_incumbent.json").read_text())
        if digest(mission_plan) != mission_evidence["plan_hash"]:
            raise ValueError("mission family archive does not match the retained candidate")
        mission_bundle = dict(instance=instance.model_dump(),
                              **verify_bundle(instance, mission_plan, code_snapshot=code))
        if not mission_bundle["report"]["executable"]:
            raise ValueError("mission family archive failed replay")
        mission_result = analyse(mission_bundle)
        atomic_json(args.out / "mission_bundle.json", mission_bundle)
        atomic_json(args.out / "mission_candidate_metrics.json", mission_result)
        status["mission_candidate"] = dict(mission_evidence, executable=True, handoffs=len(mission_result["handoffs"]),
                                           interleavings=len(mission_result["interleavings"]),
                                           trace_hash=mission_result["trace_hash"])
        if args.render:
            export_spatial(instance, mission_bundle["trajectories"], mission_bundle["trace"],
                           mission_bundle["report"], args.out / "mission_candidate")
    atomic_json(args.out / "result.json", status)
    print(json.dumps(status, indent=2))
    return 0 if valid else 4


if __name__ == "__main__":
    raise SystemExit(main())
