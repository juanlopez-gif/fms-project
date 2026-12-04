from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance, load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.layout.candidates import scenario_identity
from fms.orchestration.snapshot import snapshot
from fms.routing import parallel, parallel_events, portfolio
from fms.routing.parallel_collision_cache import CollisionCache
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest

BASE = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
OLD = BASE.parent / "fms_optimization"
RELEASE = (BASE / "release_snapshot.txt").read_text().strip()


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def score(plan):
    latest_delivery = max(action["end"] for action in plan["actions"] if action["type"] == "D_sink")
    moving = defaultdict(Fraction)
    for segment in plan["trajectories"]:
        if segment["type"] in {"MOVE", "EMPTY_MOVE", "TURN"}:
            moving[segment["type"]] += Fraction(str(segment["end"])) - Fraction(str(segment["start"]))
    assert latest_delivery == plan["objective"]
    assert abs(sum(moving.values()) - plan["movement_objective"]) < Fraction(1, 10 ** 8)
    return [latest_delivery, plan["movement_objective"]]


def comparison(key, reported):
    directory = Path(reported["benchmark_directory"])
    result = read(directory / "result.json")
    final = read(directory / "plan.json")
    history = read(directory / "progress.json")
    config = read(directory / "configuration.json")
    instance = load_instance(directory / "instance.json")
    assert sha(directory / "result.json") == reported["result_sha256"]
    assert result == reported["result"]
    for field in ("solver_config", "instance_hash", "start", "policy", "profile", "source_snapshot", "max_iterations"):
        assert config[field] == result[field], (key, field)
    assert result["source_snapshot"] == reported["source_snapshot"] == final["code_snapshot"]
    assert result["instance_hash"] == instance.content_hash() == final["instance_hash"]
    assert result["instrument_sha256"] == sha(OLD / "run_case.py")
    assert final["metadata"]["incumbent_history"] == history
    assert result["solver_config"]["workers"] == 1
    assert result["source_snapshot"] in KNOWN_SOURCES
    if key.startswith(("combined_", "reserved_")):
        assert result["start"] == "cold" and result["max_iterations"] == 12 and result["operator_wall_seconds"] == 90
    offsets = [event["elapsed_seconds"] for event in history]
    assert offsets == sorted(offsets)
    objectives = [(event["objective"], event["movement"]) for event in history]
    assert all(a > b for a, b in zip(objectives, objectives[1:]))
    time_cut = config["operator_wall_seconds"]
    eligible = [index for index, event in enumerate(history) if event["elapsed_seconds"] <= time_cut]
    selected = eligible[-1]
    cutoff = history[selected]
    cp_path = directory / "incumbents" / f"{selected + 1:03d}.json"
    assert cp_path == Path(reported["plan"])
    assert sha(cp_path) == reported["plan_sha256"]
    checkpoint = read(cp_path)
    assert checkpoint["instance_hash"] == instance.content_hash()
    assert cutoff == result["last_validated_by_cutoff"] == reported["cutoff"]
    assert score(checkpoint) == [cutoff["objective"], cutoff["movement"]]
    assert digest({"actions": checkpoint["actions"], "trajectory": checkpoint["trajectories"]}) == cutoff["action_trajectory_hash"]
    verified = verify_bundle(instance, checkpoint, code_snapshot=result["source_snapshot"])
    assert verified["report"]["executable"]
    assert digest(verified["trace"]) == reported["replay_trace_hash"]
    assert not final["lexicographic_optimal"] and not final["metadata"]["optimality_certified"]
    assert final["best_bound"] == 0 and final["metadata"]["bound_kind"] == "trivial_nonnegative"
    assert score(final) == [result["objective"], result["movement"]]
    assert score(final) == list(objectives[-1])

    # The instrument starts before the internal search and stops after it
    # returns. Their runtime difference upper-bounds any clock start offset.
    clock_margin = result["planning_wall_seconds"] - final["runtime"]
    assert clock_margin >= 0
    assert cutoff["elapsed_seconds"] + clock_margin <= time_cut, (key, cutoff, clock_margin)
    return dict(source=result["source_snapshot"], instance=instance.content_hash(), cutoff_score=score(checkpoint),
                cutoff_elapsed=cutoff["elapsed_seconds"], cutoff_stage=cutoff["stage"], cooperative_score=score(final),
                cooperative_wall=result["planning_wall_seconds"], replay_timing_upper_bound=cutoff["elapsed_seconds"] + clock_margin,
                excluded_progress_events=history[selected + 1:])


def review_reserve(compared):
    manifest = read(BASE / "reserve_v1/manifest.json")
    assert sha(BASE / "reserve.py") == manifest["code"]
    prior = set()
    for filename, file_sha in manifest["prior"].items():
        path = Path(filename)
        assert sha(path) == file_sha
        prior.add(scenario_identity(load_instance(path)))
    scopes = {}
    for name, case in manifest["cases"].items():
        path = Path(case["path"])
        input_case = load_instance(path)
        assert sha(path) == case["file_hash"]
        assert input_case.content_hash() == case["instance_hash"]
        identity = scenario_identity(input_case)
        assert identity == case["scenario_identity"] and identity not in prior
        prior.add(identity)
        rows = {suffix: compared[f"reserved_{name}_{suffix}"]
                for suffix in ("base_portfolio", "base_missions", "missions_first")}
        assert all(row["instance"] == input_case.content_hash() for row in rows.values())
        assert rows["base_portfolio"]["source"] == rows["base_missions"]["source"] == manifest["base_snapshot"]
        assert rows["missions_first"]["source"] == manifest["candidate_snapshot"]
        scopes[name] = {suffix: row["cutoff_score"] for suffix, row in rows.items()}
    assert scopes == {"cell": {"base_portfolio": [157, 343], "base_missions": [166, 350], "missions_first": [157, 343]},
                      "expanded": {"base_portfolio": [282, 784], "base_missions": [284, 791], "missions_first": [282, 783]}}
    return scopes


def review_r3():
    original = OLD / "evidence/holdout_final_v1/holdout_final_v1_expanded_combined_portfolio/bundle.json"
    saved = read(original)
    instance = Instance.model_validate(saved["instance"])
    plan = saved["plan"]
    assert verify_bundle(instance, plan)["report"]["executable"]
    matching = [attempt for attempt in plan["metadata"]["search_attempts"]
                if attempt.get("candidate") and attempt.get("stage") == "coordinated_schedule"
                and attempt.get("advanced_job") == "J8" and attempt.get("advance_ticks") == 1
                and attempt["candidate"]["objective"] == 282]
    rejected = matching[0]["candidate"]
    replay = verify_bundle(instance, rejected)
    assert not replay["report"]["executable"]
    assert any(row.get("code") == "ARM_CAPACITY" and row.get("resource_id") == "R3"
               and row.get("timestamp") == 272 for row in replay["report"]["diagnostics"])
    occupants = [a for a in rejected["actions"] if a["start"] <= 272 < a["end"]
                 and {"kind": "arm", "id": "R3"} in a["resources"]]
    assert {a["job_id"] for a in occupants} == {"J5", "J8"}
    assert len(occupants) == 2 and next(a.capacity for a in instance.arms if a.id == "R3") == 1
    archive_probe = read(BASE / "r3_probe/attempts.json")
    archive_grow = read(BASE / "r3_grow/attempts.json")
    assert any(row["free_jobs"] == ["J5", "J8"] and row["template"] == "validated" and row["tick"] == 272
               and row["ceiling"] == 282 and row["max_shift_ticks"] == 20 and row["status"] == "INFEASIBLE"
               for row in archive_probe)
    assert any(len(row["free_jobs"]) == 12 and row["max_shift_ticks"] == 20 and row["ceiling"] == 282
               and row["status"] == "INFEASIBLE" for row in archive_grow)
    cache = CollisionCache()
    all_jobs = [job.id for job in instance.jobs]
    controls = []
    for label, template, jobs, cap, restricted in (
        ("rejected_r3_only", rejected, ["J5", "J8"], 282, 10),
        ("validated_r3_only", plan, ["J5", "J8"], 282, 20),
        ("validated_all_jobs", plan, all_jobs, 282, 20),
        ("validated_ceiling_control", plan, all_jobs, plan["objective"], 20),
    ):
        repaired, detail = parallel_events.repair_mission_pattern(
            instance, template, monotonic() + 8, root=Path.cwd(), max_objective=cap,
            jobs=jobs, max_shift=restricted, collision_cache=cache,
        )
        if label == "validated_ceiling_control":
            assert detail["status"] in {"FEASIBLE", "OPTIMAL"} and repaired is not None, detail
            search = parallel._Search(instance, RELEASE, 10, None)
            recoded = search.to_plan(repaired)
            assert verify_bundle(instance, recoded)["report"]["executable"]
            assert score(recoded.model_dump(mode="json"))[0] <= cap
        else:
            assert repaired is None and detail["status"] == "INFEASIBLE", detail
        controls.append(dict(label=label, cap=cap, **detail))

    production = read(BASE / "combined_candidate_arm_v1/plan.json")
    r3_itineraries = [row for row in production["metadata"]["search_attempts"]
                      if row["stage"] == "arm_queue_itinerary" and row.get("arm") == "R3"]
    assert r3_itineraries and all(not row["retained"] for row in r3_itineraries)
    assert {row["status"] for row in r3_itineraries} == {"INFEASIBLE"}
    assert all("fixed routes" in row["bound_scope"] for row in r3_itineraries)
    assert all(row["tested_ceiling_ticks"] == 282 and row["local_bound"] is None for row in r3_itineraries)
    assert portfolio._arm_conflict(rejected["actions"], replay["report"]["diagnostics"])[:2] == ("R3", 272)
    search = parallel._Search(instance, RELEASE, 10, None)
    assert search.evaluate(SpatialSolution.model_validate(plan), "replayed", {})
    search.attempts.extend([
        dict(stage="arm_queue_itinerary", status="INFEASIBLE", local_bound=None),
        dict(stage="arm_queue_timing", status="OPTIMAL", local_bound=281),
    ])
    returned = search.finish("NEIGHBORHOODS_SAMPLED")
    assert returned.status == "FEASIBLE" and returned.best_bound == 0
    assert not returned.lexicographic_optimal and not returned.metadata["optimality_certified"]
    return dict(original=score(plan), rejected=score(rejected), tick=272,
                occupants=[{key: a[key] for key in ("id", "job_id", "start", "end")} for a in occupants],
                rerun=controls, r3_itineraries=len(r3_itineraries), local_result_is_not_global=True)


def main():
    assert snapshot(Path.cwd()) == RELEASE
    evidence = read(BASE / "final_scores_verified.json")
    compared = {key: comparison(key, value) for key, value in evidence.items()}
    expected = {
        "combined_reference_missions": ([276, 791], [276, 791]),
        "combined_reference_portfolio": ([283, 783], [283, 782]),
        "combined_arm_repair": ([283, 783], [283, 782]),
        "combined_missions_first": ([273, 781], [273, 781]),
        "combined_candidate_arm_v1": ([283, 785], [283, 785]),
        "combined_candidate_missions_v1": ([272, 781], [272, 781]),
    }
    for key, (cutoff, end) in expected.items():
        assert compared[key]["cutoff_score"] == cutoff and compared[key]["cooperative_score"] == end
    assert len({compared[key]["instance"] for key in expected}) == 1
    assert compared["combined_reference_missions"]["cutoff_stage"] == "legacy_parallel_continuation"
    assert compared["combined_candidate_missions_v1"]["cutoff_stage"] == "compact_route_envelope"
    assert compared["combined_candidate_arm_v1"]["cutoff_stage"] == "compact_route_envelope"
    cold_run = read(BASE / "combined_candidate_missions_v1/plan.json")
    cold_receipt, = [row for row in cold_run["metadata"]["search_attempts"] if row["stage"] == "legacy_missions_cold_receipt"]
    assert cold_receipt["budget_seconds"] == 81
    assert any(row["stage"] == "legacy_parallel_continuation" and row["retained"] for row in cold_receipt["search_attempts"])
    report = dict(cutoffs=compared, reserves=review_reserve(compared), r3=review_r3(),
                  cold_missions_seconds=cold_receipt["budget_seconds"])
    (OUT / "cutoff_r3_check.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


KNOWN_SOURCES = {
    snapshot(BASE / "coordination_v1"),
    snapshot(BASE / "final_v1"),
    snapshot(OLD / "final_candidate"),
    RELEASE,
}
if __name__ == "__main__":
    main()
