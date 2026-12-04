"""Review exact rational trajectory envelopes and custody from exported bundles."""

from bisect import bisect_left
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from math import ceil, isqrt
from pathlib import Path
from types import SimpleNamespace
import json

from ortools.sat.python import cp_model

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json
from fms.routing import mission_bounds, mission_dock_bounds
from fms.simulation.spacetime_replay import verify_bundle


HERE = Path(__file__).resolve().parent
PHASE = HERE.parent
CODE = "90136edd76fc44a016c427e79cc49f081e0a3de02c51da5b2479be3d0d9f9e22"
TRANSFER = {"C_source": "load", "C": "load", "D": "unload", "D_sink": "unload"}
MOVING = {"MOVE", "EMPTY_MOVE", "TURN"}


def q(x):
    return Fraction(str(x))


def pt(row):
    return tuple(map(q, row))


def delta(left, right):
    return tuple(a - b for a, b in zip(left, right, strict=True))


def sq(vector):
    return sum(x*x for x in vector)


def ticks_distance(a, b, speed):
    ratio = sq(delta(a, b)) / speed**2
    lower = isqrt(ratio.numerator // ratio.denominator)
    return lower if ratio == lower**2 else lower + 1


def pos(seg, at):
    start, end, p1, p2 = seg
    rel = (at - start) / (end - start)
    return tuple((1-rel)*a + rel*b for a, b in zip(p1, p2, strict=True))


def min_dist2(left, right, start, end):
    a = delta(pos(left, start), pos(right, start))
    b = delta(pos(left, end), pos(right, end))
    direction = delta(b, a)
    den = sq(direction)
    frac = min(Fraction(1), max(Fraction(0), -sum(x*y for x, y in zip(a, direction, strict=True)) / den)) if den else Fraction(0)
    return sq(tuple(x + frac*y for x, y in zip(a, direction, strict=True))), start + frac*(end-start)


def from_point2(center, a, b):
    offset, direction = delta(a, center), delta(b, a)
    den = sq(direction)
    t = min(Fraction(1), max(Fraction(0), -sum(x*y for x, y in zip(offset, direction, strict=True)) / den)) if den else Fraction(0)
    return sq(tuple(x + t*y for x, y in zip(offset, direction, strict=True)))


def from_rectangle2(minimum, maximum, a, b):
    enter, exit_ = Fraction(0), Fraction(1)
    for left, right, x, y in zip(minimum, maximum, a, b, strict=True):
        if y == x and not left <= x <= right:
            enter, exit_ = Fraction(1), Fraction(0)
        elif y != x:
            e, f = sorted(((left-x)/(y-x), (right-x)/(y-x)))
            enter, exit_ = max(e, enter), min(f, exit_)
    if enter <= exit_:
        return Fraction(0)
    x0,y0 = minimum
    x1,y1 = maximum
    corners = (minimum,(x0,y1),maximum,(x1,y0),minimum)
    return min(
        d for left, right in zip(corners, corners[1:])
        for d in (from_point2(a,left,right), from_point2(b,left,right),
                  from_point2(left,a,b), from_point2(right,a,b))
    )


def check_capacity(rows, cap):
    counts = Counter()
    for start, end in rows:
        assert start <= end
        counts[start] += 1
        counts[end] -= 1
    running, peak = 0, 0
    for tick in sorted(counts):
        running += counts[tick]
        peak = max(peak, running)
        assert 0 <= running <= cap
    assert running == 0
    return peak


def plan_report(path):
    raw = json.loads(path.read_text())
    problem, plan = raw["instance"], raw["plan"]
    assert raw["trajectories"]["segments"] == plan["trajectories"]
    H, unit = problem["horizon"], q(problem["time_unit"]["seconds_per_tick"])
    vehicles = {v["id"]: v for v in problem["vehicles"]}
    machines = {m["id"]: m for m in problem["machines"]}
    arms = {arm["id"]: arm for arm in problem["arms"]}
    buffers = {buf["id"]: buf for buf in problem["buffers"]}
    docks = {d["id"]: pt(d["position"]) for d in problem["docks"]}
    parking = {p["id"]: pt(p["position"]) for p in problem["parking_slots"]}
    speeds = {key: q(v["profile"]["speed"])*unit for key, v in vehicles.items()}
    radii = {key: q(v["profile"]["radius"])+q(v["profile"]["margin"])
             for key, v in vehicles.items()}
    footprint = [*machines.values(), *arms.values(), *buffers.values()]
    solids = [(pt(body["position"]), q(body["radius"])) for body in footprint]
    walls = [(pt(o["minimum"]), pt(o["maximum"])) for o in problem["obstacles"]]
    width, height = map(q, (problem["layout"]["width"], problem["layout"]["height"]))
    grouped, motion_rows = defaultdict(list), defaultdict(list)
    movement = Counter()
    for s in plan["trajectories"]:
        start, end = q(s["start"]), q(s["end"])
        name = s["vehicle_id"]
        a, b = pt(s["start_position"]), pt(s["end_position"])
        assert start < end and sq(delta(a, b)) <= ((end-start)*speeds[name])**2
        radius = radii[name]
        assert all(radius < x < width-radius and radius < y < height-radius for x,y in (a,b))
        assert all(from_point2(c,a,b) > (radius+r)**2 for c,r in solids)
        assert all(from_rectangle2(lo,hi,a,b) > radius**2 for lo,hi in walls)
        if s["type"] in MOVING:
            movement["loaded" if s["loaded"] else "empty"] += end-start
        if s["type"] not in {"MOVE", "EMPTY_MOVE"}:
            assert a == b
        else:
            motion_rows[name].append((start, end))
        grouped[name].append((start, end, a, b))
    ends = {}
    for key, segments in grouped.items():
        segments.sort(key=lambda s: s[0])
        ends[key] = [seg[1] for seg in segments]
        assert segments[0][0] == 0 and segments[-1][1] == H
        assert segments[0][2] == pt(vehicles[key]["initial_position"])
        for a, b in zip(segments, segments[1:]):
            assert a[1] == b[0] and a[3] == b[2]
    assert set(ends) == set(vehicles)

    def where(key, tick):
        return pos(grouped[key][bisect_left(ends[key], tick)], tick)

    # Use a Cartesian check of all overlapping pairs, including redundant
    # equal endpoints, independent of the two-pointer production witness.
    checks = 0
    closest = None
    for x, y in combinations(sorted(vehicles), 2):
        cutoff = (radii[x]+radii[y])**2
        for a in grouped[x]:
            for b in grouped[y]:
                lo, hi = max(a[0], b[0]), min(a[1], b[1])
                if lo > hi:
                    continue
                checks += 1
                dist2, tick = min_dist2(a, b, lo, hi)
                margin2 = dist2-cutoff
                if closest is None or margin2 < closest["squared_margin"]:
                    closest = {"vehicle_pair": [x, y], "tick": tick,
                               "squared_distance": dist2, "squared_margin": margin2}
                assert dist2 > cutoff
    action_ids = set()
    by_job, by_mission, arm_occupation = defaultdict(list), defaultdict(list), defaultdict(list)
    service_kind, cross_type = defaultdict(list), defaultdict(list)
    resource_expected = set()
    physical_checks = Counter()
    for a in plan["actions"]:
        assert int(a["start"]) == a["start"] and int(a["end"]) == a["end"]
        assert a["id"] not in action_ids and 0 <= a["start"] <= a["end"] <= H
        if a["type"] != "MOVE":
            assert a["start"] < a["end"]
        action_ids.add(a["id"])
        by_job[a["job_id"]].append(a)
        if a["mission_id"] is not None:
            by_mission[a["mission_id"]].append(a)
        for r in a["resources"]:
            if r["kind"] == "arm":
                arm = arms[r["id"]]
                assert a["end"]-a["start"] == ceil(q(arm["service_duration"])/unit)
                arm_occupation[arm["id"]].append((a["start"], a["end"]))
                if a["type"] == "C_source":
                    assert arm["serves_source"]
                elif a["type"] == "D_sink":
                    assert arm["serves_sink"]
                else:
                    assert a["machine_id"] in arm["compatible_machines"]
        if a["type"] in TRANSFER:
            dock, = [r["id"] for r in a["resources"] if r["kind"] == "dock"]
            assert where(a["vehicle_id"], a["start"]) == where(a["vehicle_id"], a["end"]) == docks[dock]
            physical_checks["service_endpoint_count"] += 2
            service_kind[(dock, TRANSFER[a["type"]])].append(a)
            cross_type[dock].append(a)
        if a["type"] == "MOVE":
            assert where(a["vehicle_id"], a["start"]) == docks[a["origin_dock_id"]]
            assert where(a["vehicle_id"], a["end"]) == docks[a["destination_dock_id"]]
            distance = ticks_distance(docks[a["origin_dock_id"]], docks[a["destination_dock_id"]],
                                      speeds[a["vehicle_id"]])
            assert a["end"]-a["start"] >= distance
            physical_checks["loaded_move_distance_floor"] += distance
    for rows in service_kind.values():
        rows.sort(key=lambda x: (x["start"], x["end"], x["id"]))
        for a, b in zip(rows, rows[1:]):
            assert a["end"] + 1 <= b["start"]
    cross_witness = [
        [dock, a["type"], b["type"], a["end"], a["vehicle_id"]]
        for dock, rows in cross_type.items()
        for a, b in sorted(((a,b) for a in rows for b in rows if a["end"] == b["start"]),
                           key=lambda pair: pair[0]["end"])
        if TRANSFER[a["type"]] != TRANSFER[b["type"]] and a["vehicle_id"] == b["vehicle_id"]
    ]

    jobs = {j["id"]: j for j in problem["jobs"]}
    assert set(by_job) == set(jobs)
    deliveries, occupancy = {}, defaultdict(list)
    for job, rows in by_job.items():
        loads = [a for a in rows if a["type"] == "C_source"]
        sinks = [a for a in rows if a["type"] == "D_sink"]
        assert len(loads) == len(sinks) == 1
        assert loads[0]["start"] >= ceil(q(jobs[job]["release"])/unit)
        deliveries[job] = sinks[0]["end"]
        current = loads[0]
        for op_index, op in enumerate(jobs[job]["operations"]):
            subset = [a for a in rows if a["operation_id"] == op["id"]]
            parts = {a["type"]: a for a in subset}
            assert len(subset) == len(parts) == 5 and set(parts) == {"D", "L", "PROCESS", "U", "C"}
            move, = [a for a in by_mission[current["mission_id"]] if a["type"] == "MOVE"]
            chain = [current, move, *(parts[t] for t in ("D", "L", "PROCESS", "U", "C"))]
            assert all(a["end"] <= b["start"] for a,b in zip(chain, chain[1:]))
            active = parts["PROCESS"]
            machine = machines[active["machine_id"]]
            selected, = [x for x in op["alternatives"] if x["machine_id"] == machine["id"]]
            assert active["end"]-active["start"] == ceil(q(selected["duration"])/unit)
            # Capacity on the complete extended machine and buffer occupation.
            expected = (
                ("machine", machine["id"], parts["L"]["start"], parts["U"]["end"]),
                ("buffer", machine["in_buffer"], parts["D"]["start"], parts["L"]["end"]),
                ("buffer", machine["out_buffer"], parts["U"]["start"], parts["C"]["end"]),
            )
            for typ, name, start, end in expected:
                occupancy[(typ,name)].append((start,end))
                resource_expected.add((typ,name,job,op["id"],start,end,1))
                if typ == "machine":
                    assert all(not (start < cal["end"] and cal["start"] < end) for cal in machine["calendar"])
            current = parts["C"]
        final_move, = [a for a in by_mission[current["mission_id"]] if a["type"] == "MOVE"]
        assert current["end"] <= final_move["start"] <= final_move["end"] <= sinks[0]["start"]
    assert resource_expected == {
        (r["kind"], r["resource_id"], r["job_id"], r["operation_id"], r["start"], r["end"], r["demand"])
        for r in plan["resource_reservations"]
    }
    objective = max(deliveries.values())
    assert objective == plan["objective"]
    trace_deliveries = {e["action"]["job_id"]: e["timestamp"] for e in raw["trace"]["events"]
                        if e["action"]["type"] == "D_sink" and e["type"] == "END"}
    assert trace_deliveries == deliveries

    custody = defaultdict(list)
    for ident, actions in by_mission.items():
        load, = [a for a in actions if TRANSFER.get(a["type"]) == "load"]
        unload, = [a for a in actions if TRANSFER.get(a["type"]) == "unload"]
        move, = [a for a in actions if a["type"] == "MOVE"]
        assert len(actions) == 3 and len({a["vehicle_id"] for a in actions}) == 1
        name = load["vehicle_id"]
        assert jobs[load["job_id"]]["load_class"] in vehicles[name]["compatible_load_classes"]
        assert load["end"] <= move["start"] <= move["end"] <= unload["start"]
        custody[name].append((load, move, unload, ident))
    for key, vehicle in vehicles.items():
        sequence = sorted(custody[key], key=lambda row: row[0]["start"])
        current_pose = pt(vehicle["initial_position"])
        current_tick = ceil(q(vehicle["availability"])/unit)
        if sequence:
            assert current_tick <= H and where(key, current_tick) == current_pose
        total_charge = 0
        for load, move, unload, _ in sequence:
            target = docks[move["origin_dock_id"]]
            needed = ticks_distance(current_pose, target, speeds[key])
            assert load["start"] - current_tick >= needed
            total_charge += needed + unload["end"]-load["start"]
            current_pose, current_tick = docks[move["destination_dock_id"]], unload["end"]
            physical_checks["C1_initial_or_successor_checks"] += 1
        assert total_charge + (ceil(q(vehicle["availability"])/unit) if sequence else 0) <= objective
        if sequence and vehicle.get("terminal_parking_id"):
            assert where(key, H) == parking[vehicle["terminal_parking_id"]]
        if not sequence:
            assert all(s[2] == s[3] == current_pose for s in grouped[key])

    for key, intervals in occupancy.items():
        typ, ident = key
        check_capacity(intervals, (machines if typ == "machine" else buffers)[ident]["capacity"])
    for name, intervals in arm_occupation.items():
        check_capacity(intervals, arms[name]["capacity"])
    for resource_name in ("vehicle", "dock", "parking"):
        reservations = defaultdict(list)
        for r in plan["vehicle_reservations"]:
            if r["kind"] == resource_name:
                reservations[r["resource_id"]].append((r["start"], r["end"]))
        for intervals in reservations.values():
            check_capacity(intervals, 1)
    peak_motion = check_capacity([interval for rows in motion_rows.values() for interval in rows], len(vehicles))
    peak_processing = check_capacity([(a["start"], a["end"]) for rows in by_job.values() for a in rows
                                      if a["type"] == "PROCESS"], len(machines))
    peak_arms = check_capacity([x for rows in arm_occupation.values() for x in rows], len(arms))
    total_movement = movement["loaded"] + movement["empty"]
    assert total_movement == plan["movement_objective"]
    if plan["method"] == "operational_portfolio_search":
        assert plan["status"] == "FEASIBLE" and plan["best_bound"] == 0
        assert not plan["lexicographic_optimal"] and not plan["optimization_passes"]
        assert plan["metadata"]["optimality_certified"] is False
        history = plan["metadata"]["incumbent_history"]
        scores = [(entry["objective"], entry["movement"]) for entry in history]
        assert scores and scores[-1] == (objective, total_movement)
        assert all(left > right for left, right in zip(scores, scores[1:]))
        for attempt in plan["metadata"]["search_attempts"]:
            if attempt.get("status") == "OPTIMAL" and "max_shift_ticks" in attempt:
                assert "displacements are capped" in attempt["bound_scope"]
    return {
        "file": str(path), "bundle_sha256": sha256(path.read_bytes()).hexdigest(),
        "snapshot_of_export": plan["code_snapshot"], "objective": objective,
        "objective_movement": int(total_movement), "loaded_movement": int(movement["loaded"]),
        "empty_movement": int(movement["empty"]), "peak_moving_vehicles": peak_motion,
        "peak_processing_machines": peak_processing, "peak_manipulating_arms": peak_arms,
        "deliveries": deliveries, "geometry_pair_checks": checks, **dict(physical_checks),
        "fixed_object_checks": len(plan["trajectories"])*(len(solids)+len(walls)),
        "closest_vehicles": {k: str(v) if k != "vehicle_pair" else v for k,v in closest.items()} if closest else None,
        "same_vehicle_cross_categories_touching": cross_witness, "plan_status": plan["status"],
        "plan_method": plan["method"],
    }


def product_adversaries(control_bundle):
    raw = json.loads(control_bundle.read_text())
    instance, plan = raw["instance"], raw["plan"]
    earlier = Instance.model_validate(instance)
    original_docks = {d.id: d for d in earlier.docks}
    inst = json.loads(json.dumps(instance))
    actor = next(v for v in inst["vehicles"] if v["id"] == "AMR0")
    actor["profile"]["speed"] = 0.999999998
    updated = Instance.model_validate(inst)
    changed = {**plan, "instance_hash": updated.content_hash()}
    nominal = verify_bundle(updated, changed)["report"]
    assert nominal["executable"], nominal
    c3 = mission_dock_bounds.closed_dock_bound(updated, max_seconds=0, baseline_seconds=0)
    comparison = mission_dock_bounds.gap_against_exact_closed_dock_plan(updated, c3, changed)
    assert comparison["status"] == "scope_unverified" and comparison["gap"] is None
    output = {"nominal_replay_valid": nominal["executable"], "certificate_comparison": comparison,
              "perturbed_speed": actor["profile"]["speed"]}
    fake = {**plan, "status":"OPTIMAL", "gap":0, "best_bound":plan["objective"]}
    try:
        SpatialSolution.model_validate(fake)
    except ValueError as exc:
        assert "heuristic cannot inherit optimization certificates" in str(exc)
        output["false_global_certificate"] = "rejected"
    else:
        raise ValueError("operational portfolio admitted a false global certificate")
    # Confirm positive finite arm services and absence of multi-cargo before
    # claiming that a same-carrier load pair needs an intervening unload.
    for typ, field in (("capacity_two", "capacity"), ("initially_loaded", "initial_load")):
        invalid = json.loads(json.dumps(instance))
        invalid["vehicles"][0][field] = 2 if field == "capacity" else "J0"
        try:
            Instance.model_validate(invalid)
        except ValueError as exc:
            output[typ] = "rejected"
        else:
            raise ValueError(f"unexpectedly admitted vehicle outside proof {typ}")
    assert mission_bounds.exact_mission_witness(earlier, plan)["valid"]
    arm = next(a for a in earlier.arms if a.service_duration == earlier.time_unit.seconds_per_tick)
    for label, second_type, separation, present, same_dock, expected in (
        ("same_dock_same_category_touch", "C", 1, 1, True, "INFEASIBLE"),
        ("same_dock_same_category_separated", "C", 2, 1, True, "OPTIMAL"),
        ("same_dock_cross_category_touch", "D", 1, 1, True, "OPTIMAL"),
        ("same_dock_optional_absent", "C", 1, 0, True, "OPTIMAL"),
        ("distinct_docks_overlap", "C", 0, 1, False, "OPTIMAL"),
        ("last_service_at_horizon", "C", earlier.horizon-1, 1, True, "OPTIMAL"),
    ):
        cp = cp_model.CpModel()
        first_kind = "C_source"
        first_dock = original_docks["source_dock"].id
        second_dock = first_dock if same_dock else original_docks["sink_dock"].id
        exports = []
        for ordinal, (kind, dock, start_tick, on) in enumerate(
            ((first_kind, first_dock, 0, 1), (second_type, second_dock, separation, present))
        ):
            selector = cp.new_bool_var(f"presence_{ordinal}")
            cp.add(selector == on)
            action = {"type":kind, "id":str(ordinal), "start":start_tick,
                      "resources":[{"kind":"dock","id":dock},{"kind":"arm","id":arm.id}]}
            exports.append((selector, action))
        components = mission_dock_bounds._add_closed_docks(earlier, SimpleNamespace(model=cp, exports=exports))
        assert components["closed_docks"]["minimum_separation_ticks"] == 1
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 1.0
        solver.parameters.num_search_workers = 1
        result = budgeted_solve(solver, cp, root=Path.cwd())
        status = solver.status_name(result.status)
        assert result.invoked and status == expected, (label, status, expected)
        output[label] = {"status": status, "solver_seconds": solver.wall_time,
                         "actions": [action for _, action in exports]}
    return output


def main():
    actual = snapshot(Path.cwd())
    assert actual == CODE, actual
    evidence = PHASE / "evidence"
    controls = PHASE / "controls/controls-v2"
    paths = (
        evidence / "baseline_cell_cold_parallel/bundle.json",
        evidence / "baseline_expanded_warm_missions/bundle.json",
        evidence / "operational_v3_cell_cold/bundle.json",
        evidence / "operational_v4_expanded_warm/bundle.json",
        evidence / "operational_v4_expanded_cold/bundle.json",
        controls / "warm-machine-portfolio/bundle.json",
        controls / "cold-static-blocker/bundle.json",
    )
    results = {}
    for path in paths:
        result = plan_report(path)
        results[path.parent.name] = result
        print(path.parent.name, result["objective"], result["objective_movement"],
              result["geometry_pair_checks"], flush=True)
    atomic_json(HERE / "plans.json", {"source_snapshot":actual, "bundles":results})
    atomic_json(HERE / "adversaries.json", product_adversaries(paths[-1]))


if __name__ == "__main__":
    main()
