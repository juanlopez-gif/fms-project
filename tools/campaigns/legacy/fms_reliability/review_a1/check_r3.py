"""Confirm the archived R3 conflict, executable cutoffs, and local ceiling scope."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import monotonic
import json
import sys

from fms.domain.schemas import Instance, load_instance
from fms.domain.spatial_solution import PORTFOLIO_SEARCH_METHOD, SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.routing import parallel, parallel_events, parallel_missions, portfolio
from fms.routing.mission_patterns import MissionPatterns
from fms.routing.parallel_collision_cache import CollisionCache
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OPT = BASE.parent / "fms_optimization"
SOURCE = OPT / "holdout_primary/expanded_combined.json"
HISTORICAL = OPT / ("evidence/holdout_final_v1/holdout_final_v1_expanded_combined_portfolio/bundle.json")
INITIAL = ("combined_reference_portfolio", "combined_reference_missions",
           "combined_arm_repair", "combined_missions_first")
TARGET = (276, 791)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def score(plan):
    makespan = max(a["end"] for a in plan["actions"] if a["type"] == "D_sink")
    movement = sum(int(s["end"] - s["start"]) for s in plan["trajectories"]
                   if s["type"] in ("MOVE", "EMPTY_MOVE", "TURN"))
    assert (makespan, movement) == (plan["objective"], plan["movement_objective"])
    return makespan, movement


def replay(instance, plan, snapshot_id):
    return verify_bundle(instance, plan, code_snapshot=snapshot_id)["report"]


def compare(instance, folder, snapshot_id, expected_snapshot=None):
    folder = Path(folder)
    if not folder.is_absolute():
        folder = BASE / folder
    assert folder.exists()
    result = read(folder / "result.json")
    recorded = read(folder / "configuration.json")
    historical = read(BASE / "receipts" / (folder.name + ".json"))
    assert historical["status"] == "finished" and historical["exit_code"] == 0
    assert sha(BASE / historical["log"]) == historical["log_sha256"]
    assert historical["source_snapshot"] == historical["snapshot_after"] == result["source_snapshot"]
    if expected_snapshot is not None:
        assert historical["source_snapshot"] == expected_snapshot
    assert result["solver_config"] == instance.solver_config.model_dump()
    assert recorded == {k: result[k] for k in recorded}
    assert result["operator_wall_seconds"] == 90 and result["start"] == "cold"
    assert result["max_iterations"] == 12 and instance.solver_config.workers == 1
    assert result["instance_sha256"] == sha(SOURCE) and result["instance_hash"] == instance.content_hash()
    assert result["bundle_sha256"] == sha(folder / "bundle.json")
    plan = read(folder / "plan.json")
    progress = read(folder / "progress.json")
    cutoff_index = max(i for i, row in enumerate(progress) if row["elapsed_seconds"] <= 90)
    cutoff_evidence = progress[cutoff_index]
    assert cutoff_evidence == result["last_validated_by_cutoff"]
    assert progress == plan["metadata"]["incumbent_history"]
    all_scores = [(p["objective"], p["movement"]) for p in progress]
    assert all(l > r for l, r in zip(all_scores, all_scores[1:]))
    cutoff = read(folder / "incumbents" / f"{cutoff_index+1:03d}.json")
    cutoff_plan = SpatialSolution.model_validate(cutoff)
    identity = digest({"actions": [a.model_dump(mode="json") for a in cutoff_plan.actions],
                       "trajectory": [a.model_dump(mode="json") for a in cutoff_plan.trajectories]})
    assert identity == cutoff_evidence["action_trajectory_hash"]
    assert score(cutoff) == all_scores[cutoff_index]
    assert score(plan) == all_scores[-1] == (result["objective"], result["movement"])
    for material in (cutoff, plan):
        report = replay(instance, material, snapshot_id)
        assert report["executable"], report["diagnostics"]
        assert material["status"] == "FEASIBLE" and not material["lexicographic_optimal"]
        assert not material["metadata"].get("optimality_certified", False)
        assert material["best_bound"] == 0
    for row in plan["metadata"]["search_attempts"]:
        if row["stage"] in ("arm_queue_itinerary", "arm_queue_timing") and "bound_scope" in row:
            assert row.get("tested_ceiling_ticks") is not None
            assert "fixed routes, vehicle assignments and order" in row["bound_scope"]
            if row["status"] in ("INFEASIBLE", "UNKNOWN", "BUDGET_EXHAUSTED"):
                assert row["retained"] is False
    return dict(case=folder.name, profile=result["profile"], policy=result["policy"],
                source_snapshot=result["source_snapshot"], cutoff_score=all_scores[cutoff_index],
                closing_score=all_scores[-1], latest_cutoff_time=cutoff_evidence["elapsed_seconds"],
                closing_plan_wall=result["planning_wall_seconds"],
                closing_stage=progress[-1]["stage"], recorded_cutoff_stage=cutoff_evidence["stage"],
                meets_target=all_scores[cutoff_index] <= TARGET,
                activities_sha256=identity, progress_sha256=sha(folder/"progress.json"))


def real_r3(instance, snapshot_id):
    original = read(HISTORICAL)["plan"]
    assert score(original) == (283, 782)
    historical_attempt, = [row for row in original["metadata"]["search_attempts"]
                            if row.get("objective") == 282 and row.get("movement") == 787
                            and row.get("stage") == "coordinated_schedule"
                            and any(isinstance(i, dict) and i.get("code") == "ARM_CAPACITY"
                                    and i.get("resource_id") == "R3" and i.get("timestamp") == 272
                                    for i in row.get("diagnostics", ()))]
    rejected = historical_attempt["candidate"]
    assert score(rejected) == (282, 787)
    active = [a for a in rejected["actions"] if a["start"] <= 272 < a["end"]
              and {"kind": "arm", "id": "R3"} in a["resources"]]
    assert {(a["job_id"], a["operation_id"], a["type"]) for a in active} == {
        ("J8", "J8_O2", "U"), ("J5", "J5_O2", "C")}
    invalid = replay(instance, rejected, snapshot_id)
    assert not invalid["executable"]
    assert any(i.get("code") == "ARM_CAPACITY" and i.get("timestamp") == 272
               and i.get("resource_id") == "R3" for i in invalid["diagnostics"] if isinstance(i, dict))
    search = parallel._Search(instance, snapshot_id, 35, None, method=PORTFOLIO_SEARCH_METHOD)
    search.root = Path.cwd()
    assert search.evaluate(SpatialSolution.model_validate(original), "archived_incumbent", {})
    assert not search.evaluate(SpatialSolution.model_validate(rejected), "review_rejected", {})
    cache = CollisionCache()
    results = []
    all_jobs = [job.id for job in instance.jobs]
    for ceiling, jobs, margin in ((282, ["J5", "J8"], 10),
                                  (282, all_jobs, 20),
                                  (283, ["J5", "J8"], 10)):
        rewritten, info = parallel_events.repair_mission_pattern(
            instance, original, monotonic() + 5, root=Path.cwd(), max_objective=ceiling,
            jobs=jobs, collision_cache=cache, max_shift=margin)
        if ceiling == 282:
            assert rewritten is None and info["status"] == "INFEASIBLE", info
        else:
            assert rewritten is not None and info["status"] in ("FEASIBLE", "OPTIMAL"), info
            positive = search.to_plan(rewritten).model_dump(mode="json")
            assert score(positive)[0] <= 283 and replay(instance, positive, snapshot_id)["executable"]
        results.append(dict(ceiling=ceiling, **info))

    graph = parallel_missions._RouteTemplates(instance, None)
    patterns = MissionPatterns(instance, original["actions"])
    base_order = patterns.from_plan(search.incumbent)
    pattern_before = {v.id: chain for v, chain in zip(patterns.vehicles, base_order, strict=True)}
    unwrapped = portfolio._repair
    data_checked = []

    def inspect(search, template, stage, deadline, cache, evidence, **kwargs):
        assert kwargs["max_objective"] == 282
        assert template["assignments"] == (rejected if stage == "arm_queue_timing" else original)["assignments"]
        if stage == "arm_queue_timing":
            assert set(kwargs["jobs"]) == {"J5", "J8"} and kwargs["max_shift"] == 10
        else:
            sequences = {r["vehicle_id"]: tuple(r["mission_ids"]) for r in template["vehicle_sequences"]}
            assert {mid for chain in sequences.values() for mid in chain} == set(patterns.missions)
            changed = {vid for vid in sequences if sequences[vid] != pattern_before[vid]}
            assert changed
            released = {patterns.missions[mid].job for v in changed for mid in (*sequences[v], *pattern_before[v])}
            assert released | {"J5", "J8"} <= set(kwargs["jobs"])
            for vid in set(sequences) - changed:
                for field in ("vehicle_timeline", "trajectories"):
                    assert [r for r in template[field] if r["vehicle_id"] == vid] == [
                        r for r in original[field] if r["vehicle_id"] == vid]
            data_checked.append(dict(changed_vehicles=sorted(changed), released_jobs=sorted(kwargs["jobs"]),
                                     mission=evidence["reordered_mission"], ceiling=282))
        return unwrapped(search, template, stage, deadline, cache, evidence, **kwargs)

    portfolio._repair = inspect
    try:
        portfolio._repair_arm_conflict(search, rejected, search.attempts[-1],
                                       monotonic() + 12, cache, graph)
    finally:
        portfolio._repair = unwrapped
    assert data_checked
    observed = [a for a in search.attempts if a["stage"] in ("arm_queue_timing", "arm_queue_itinerary")]
    assert any(a["stage"] == "arm_queue_itinerary" and a.get("tested_ceiling_ticks") == 282 for a in observed)
    final = search.finish("review")
    assert final.status == "FEASIBLE" and final.best_bound == 0 and not final.lexicographic_optimal
    return dict(original_sha256=sha(HISTORICAL), rejected_score=score(rejected),
                overlap={a["id"]: [a["start"], a["end"]] for a in active},
                fixed_neighborhoods=results, joint_patterns=data_checked,
                joint_statuses=[{k: a.get(k) for k in ("stage", "status", "tested_ceiling_ticks", "retained")}
                                for a in observed])


def main():
    snapshot_id = (BASE / "candidate_snapshot.txt").read_text().strip()
    assert snapshot(Path.cwd()) == snapshot_id
    instance = load_instance(SOURCE)
    if len(sys.argv) == 1:
        r3 = real_r3(instance, snapshot_id)
        rows = [compare(instance, folder, snapshot_id) for folder in INITIAL]
        scores = {row["case"]: (row["cutoff_score"], row["closing_score"]) for row in rows}
        assert scores["combined_arm_repair"] == ((283, 783), (283, 782))
        assert scores["combined_reference_portfolio"] == ((283, 783), (283, 782))
        assert scores["combined_missions_first"] == ((273, 781), (273, 781))
        assert scores["combined_reference_missions"] == (TARGET, TARGET)
        evidence = dict(snapshot=snapshot_id, input_hash=instance.content_hash(), r3=r3, comparison=rows)
        target = HERE / "r3_check.json"
    else:
        rows = [compare(instance, folder, snapshot_id, expected_snapshot=snapshot_id) for folder in sys.argv[1:]]
        evidence = dict(snapshot=snapshot_id, input_hash=instance.content_hash(), comparison=rows)
        name = Path(sys.argv[1]).name if len(rows) == 1 else "comparison"
        target = HERE / f"final_{name}_check.json"
    target.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    print(json.dumps(evidence))


if __name__ == "__main__":
    main()
