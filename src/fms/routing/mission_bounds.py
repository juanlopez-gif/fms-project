"""An event-time lower bound with ordered missions and exact translation."""

from bisect import bisect_left
from collections import defaultdict
from fractions import Fraction
from functools import cache
from math import isfinite
from pathlib import Path
from time import perf_counter

from fms.domain.schemas import Instance
from fms.domain.units import ticks, travel_ticks
from fms.orchestration.snapshot import snapshot
from fms.routing import parallel_bounds as base
from fms.routing.mission_work import matching_floor
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import raw


SCOPE = "exact_ordered_mission_spatial_makespan"
PROOF_VERSION = "exact-ordered-missions-v1"
METHOD = "cp_sat_ordered_mission_timing_relaxation"
HYPOTHESES = base.EXACT_HYPOTHESES + (
    "per-vehicle trajectory covers the horizon with exactly joined times and positions",
    "every empty translation meets the exact speed limit and non-translating segments are stationary",
    "initial position is exact at availability and mission load and unload boundaries are exactly at their docks",
)
MISSION_STAGE = {"C_source": "load", "C": "load", "MOVE": "move", "D": "unload", "D_sink": "unload"}


def _conditions(arc, *modes):
    return [arc, *(mode for mode in modes if type(mode) is not int)]


def _add_ordered_missions(instance, built, *, hint_plan=None):
    """Keep the exact translation bound of each chosen successor and vehicle group."""
    model = built.model
    missions = built.missions
    unit = instance.time_unit.seconds_per_tick
    docks = {dock.id: tuple(dock.position) for dock in instance.docks}
    classes = {job.id: job.load_class for job in instance.jobs}
    groups = defaultdict(list)
    for vehicle in instance.vehicles:
        signature = Fraction(str(vehicle.profile.speed)), frozenset(vehicle.compatible_load_classes)
        groups[signature].append(vehicle)
    groups = list(groups.values())
    group_by_vehicle = {vehicle.id: group for group, vehicles in enumerate(groups) for vehicle in vehicles}
    hinted_first, hinted_group, hinted_edges = {}, {}, set()
    if hint_plan is not None:
        order = {row["vehicle_id"]: row["mission_ids"] for row in hint_plan["vehicle_sequences"]}
        indices = {mission["id"]: index for index, mission in enumerate(missions)}
        if set(indices) == {mission for sequence in order.values() for mission in sequence}:
            for vehicle, sequence in order.items():
                group = group_by_vehicle[vehicle]
                stops = [indices[mission] for mission in sequence]
                if stops:
                    hinted_first[vehicle] = stops[0]
                hinted_group.update((stop, group) for stop in stops)
                hinted_edges.update((group, before, after) for before, after in zip(stops, stops[1:]))
    eligible = {
        index: [group for group, vehicles in enumerate(groups)
                if classes[mission["job"]] in vehicles[0].compatible_load_classes]
        for index, mission in enumerate(missions)
    }
    selected = {}
    for index, allowed in eligible.items():
        for group in allowed:
            selected[index, group] = 1 if len(allowed) == 1 else model.new_bool_var(f"group:{index}:{group}")
            if hinted_group and len(allowed) > 1:
                model.add_hint(selected[index, group], int(hinted_group[index] == group))
        model.add_exactly_one([selected[index, group] for group in allowed])

    @cache
    def travel(origin, destination, group):
        return travel_ticks(origin, destination, groups[group][0].profile.speed, unit)

    incoming, outgoing, root_arcs = defaultdict(list), defaultdict(list), defaultdict(list)
    charge = {(index, group): model.new_int_var(0, instance.horizon, f"inbound:{index}:{group}")
              for index, group in selected}
    for (index, group), chosen in selected.items():
        mission = missions[index]
        load_start, _ = mission["load"]
        for vehicle in groups[group]:
            arc = model.new_bool_var(f"first:{vehicle.id}:{index}")
            incoming[index, group].append(arc)
            root_arcs[vehicle.id].append(arc)
            if hinted_group:
                model.add_hint(arc, int(hinted_first.get(vehicle.id) == index))
            available = ticks(vehicle.availability, unit)
            for present, dock in mission["origins"]:
                earliest = available + travel(tuple(vehicle.initial_position), docks[dock], group)
                conditions = _conditions(arc, present)
                model.add(load_start >= earliest).only_enforce_if(conditions)
                model.add(charge[index, group] >= earliest).only_enforce_if(conditions)

        move_start, move_end = mission["move"]
        if len(eligible[index]) > 1:
            for origin_mode, origin in mission["origins"]:
                for dest_mode, dest in mission["destinations"]:
                    duration = travel(docks[origin], docks[dest], group)
                    model.add(move_end >= move_start + duration).only_enforce_if(
                        _conditions(chosen, origin_mode, dest_mode)
                    )

    for (before, group), _ in selected.items():
        mission = missions[before]
        unload_end = mission["unload"][1]
        for after, successor in enumerate(missions):
            # A later mission of the same job cannot precede an earlier one.
            # HandlingModel emits missions in production order within each job.
            if (after == before or (after, group) not in selected
                    or (after < before and mission["job"] == successor["job"])):
                continue
            arc = model.new_bool_var(f"successor:{group}:{before}:{after}")
            incoming[after, group].append(arc)
            outgoing[before, group].append(arc)
            if hinted_group:
                model.add_hint(arc, int((group, before, after) in hinted_edges))
            for dest_mode, previous_dock in mission["destinations"]:
                for origin_mode, next_dock in successor["origins"]:
                    minimum = travel(docks[previous_dock], docks[next_dock], group)
                    conditions = _conditions(arc, dest_mode, origin_mode)
                    model.add(successor["load"][0] >= unload_end + minimum).only_enforce_if(conditions)
                    if minimum:
                        model.add(charge[after, group] >= minimum).only_enforce_if(conditions)

    for arcs in root_arcs.values():
        model.add_at_most_one(arcs)
    work = defaultdict(list)
    for (index, group), chosen in selected.items():
        model.add(sum(incoming[index, group]) == chosen)
        model.add(sum(outgoing[index, group]) <= chosen)
        mission = missions[index]
        elapsed = mission["unload"][1] - mission["load"][0] + charge[index, group]
        if type(chosen) is not int:
            when_used = model.new_int_var(0, instance.horizon, f"work:{index}:{group}")
            model.add(when_used == elapsed).only_enforce_if(chosen)
            model.add(when_used == 0).only_enforce_if(chosen.Not())
            elapsed = when_used
        work[group].append(elapsed)
    for group, vehicles in enumerate(groups):
        model.add(sum(work[group]) <= len(vehicles) * built.makespan)

    return {"ordered_missions": {
        "mission_count": len(missions),
        "vehicle_group_sizes": [len(vehicles) for vehicles in groups],
        "initial_arcs": sum(map(len, root_arcs.values())),
        "successor_arcs": sum(map(len, outgoing.values())),
        "mission_order_hints": bool(hinted_group),
    }}


def ordered_mission_bound(
    instance: Instance, *, root: Path | None = None, max_seconds: float | None = None,
    baseline_seconds: float | None = None, code_snapshot: str | None = None, warm_start=None,
) -> dict:
    """Return a makespan bound on the stated exact-translation subdomain.

    The total CP allowance includes the baseline and ordered stages. The
    baseline stage defaults to up to two seconds and at most 20% of that
    allowance. Set baseline_seconds=0 to measure the ordered stage alone.
    Production assignments and vehicle order remain free throughout.
    """
    return _ordered_mission_bound(instance, root=root, max_seconds=max_seconds,
                                  baseline_seconds=baseline_seconds, code_snapshot=code_snapshot,
                                  warm_start=warm_start)


def _ordered_mission_bound(instance, *, root, max_seconds, baseline_seconds, code_snapshot,
                           warm_start, add_constraints=None):
    started = perf_counter()
    code = code_snapshot if code_snapshot is not None else snapshot(root or Path.cwd())
    limit = instance.solver_config.max_time_seconds
    if max_seconds is not None:
        _validate_seconds(max_seconds)
        limit = min(limit, max_seconds)
    if baseline_seconds is None:
        baseline_seconds = min(2.0, limit / 5)
    _validate_seconds(baseline_seconds)
    baseline_seconds = min(baseline_seconds, limit)
    matching = matching_floor(instance)
    baseline = base.exact_kinematic_bound(
        instance, root=root, max_seconds=baseline_seconds, code_snapshot=code,
    ) if baseline_seconds else None
    floor = max(matching["makespan_floor"] if matching else 0,
                baseline["lower_bound_ticks"] if baseline and baseline["status"] == "BOUND" else 0)
    if baseline and baseline["proves_infeasible_within_horizon"]:
        elapsed_budget = 0
    else:
        elapsed_budget = limit - baseline_seconds
    if floor > instance.horizon:
        elapsed_budget = 0

    def extend(instance, built):
        if floor:
            built.model.add(built.makespan >= floor)
        components = _add_ordered_missions(instance, built, hint_plan=hint_plan)
        if add_constraints is not None:
            components.update(add_constraints(instance, built))
        return components

    hint_plan = raw(warm_start)
    if hint_plan is not None and (elapsed_budget == 0 or not verify_bundle(instance, hint_plan)["report"]["executable"]):
        hint_plan = None
    report = base._relaxation_bound(
        instance, scope=base.EXACT_SCOPE, root=root, max_seconds=elapsed_budget,
        code_snapshot=code, extend_model=extend,
    )
    if report["status"] == "BOUND":
        report["lower_bound_ticks"] = max(report["lower_bound_ticks"], floor)
    if floor > instance.horizon:
        base._infeasible(report, "necessary exact fleet work exceeds the horizon")
    elif baseline and baseline["proves_infeasible_within_horizon"]:
        base._infeasible(report, "baseline exact-loaded relaxation proves infeasibility in this horizon")
    if matching is not None:
        report["components"]["fleet_matching"] = matching
    report.update(
        method=METHOD, scope=SCOPE, proof_version=PROOF_VERSION, hypotheses=list(HYPOTHESES),
        baseline=baseline, adopted_floor_before_ordered_search=floor,
        total_requested_solver_seconds=limit, ordered_stage_wall_seconds=report["wall_runtime_seconds"],
        wall_runtime_seconds=perf_counter() - started,
        omitted_constraints=[
            "continuous collision and route geometry, headings and turns",
            "vehicle dwell outside transfer service and terminal parking",
            "travel time beyond the exact direct-distance speed lower bounds",
            "full arm kinematics",
        ],
        proof=(
            "Project validated machine and arm modes and event times onto the handling core. "
            "Each vehicle's mission order induces a path rooted at its individual initial pose and "
            "availability. Successors have the same exact speed and compatibility group. Each path "
            "ends no later than makespan. Exact continuity and segment speed imply the rationally "
            "rounded lower bounds on loaded moves and on elapsed time before the next pickup. "
            "The charged custody, initial availability and incoming travel fit disjoint portions "
            "of these paths. Service durations are positive, so selected successor cycles are "
            "impossible. Relaxing the paths to predecessor matching and taking independent custody "
            "minima gives a checkable fleet work floor. The exact-loaded C8 bound also applies in "
            "this subset of its domain. The ordered model keeps the strongest compatible floor."
        ),
    )
    return report


def _validate_seconds(value):
    if isinstance(value, bool) or not isfinite(value) or value < 0:
        raise ValueError("solver allowance must be finite and nonnegative")


def _exact_paths(instance, segments):
    paths = defaultdict(list)
    vehicles = {vehicle.id: vehicle for vehicle in instance.vehicles}
    for segment in segments:
        paths[segment["vehicle_id"]].append(segment)
    unit = base._fraction(instance.time_unit.seconds_per_tick)
    for vehicle_id, vehicle in vehicles.items():
        position = base._position(vehicle.initial_position)
        time = Fraction(0)
        speed = base._fraction(vehicle.profile.speed) * unit
        chain = []
        for segment in sorted(paths[vehicle_id], key=lambda s: base._fraction(s["start"])):
            start, end = base._fraction(segment["start"]), base._fraction(segment["end"])
            origin, dest = base._position(segment["start_position"]), base._position(segment["end_position"])
            if not start == time < end or origin != position:
                raise ValueError(f"{vehicle_id}: inexact vehicle path at {start}")
            squared = base._distance_squared(origin, dest)
            if segment["type"] in {"MOVE", "EMPTY_MOVE"}:
                if squared > ((end - start) * speed)**2:
                    raise ValueError(f"{vehicle_id}: exact translation exceeds speed at {start}")
            elif squared:
                raise ValueError(f"{vehicle_id}: non-translating segment moves at {start}")
            chain.append((start, end, origin, dest))
            time, position = end, dest
        if time != instance.horizon:
            raise ValueError(f"{vehicle_id}: exact vehicle path does not cover horizon")
        yield vehicle, chain


def _position_at(chain, ends, tick):
    return _position_on_segment(chain[bisect_left(ends, tick)], tick)


def _position_on_segment(segment, tick):
    start, end, origin, dest = segment
    fraction = (tick - start) / (end - start)
    return tuple(a + fraction * (b - a) for a, b in zip(origin, dest))


def _mission_activities(plan):
    by_type = defaultdict(dict)
    for action in plan["actions"]:
        slot = MISSION_STAGE.get(action["type"])
        if slot is not None:
            mission = by_type[action["mission_id"]]
            if slot in mission:
                raise ValueError("duplicate mission activity")
            mission[slot] = action
    grouped = defaultdict(list)
    for activities in by_type.values():
        grouped[activities["move"]["vehicle_id"]].append(activities)
    return grouped


def exact_mission_witness(instance: Instance, plan) -> dict:
    """Check exact boundary positions and the full rational trajectory chain.

    The input plan requires a successful independent nominal replay.
    """
    plan = raw(plan)
    loaded = base.exact_speed_witness(instance, plan)
    result = {
        "scope": SCOPE, "proof_version": PROOF_VERSION, "instance_hash": loaded["instance_hash"],
        "plan_hash": loaded["plan_hash"], "valid": False, "loaded_witness": loaded,
        "checked_vehicle_chains": 0, "checked_initial_approaches": 0, "checked_successors": 0,
        "violations": list(loaded["violations"]),
    }
    if not loaded["valid"]:
        return result
    try:
        unit = instance.time_unit.seconds_per_tick
        docks = {dock.id: dock.position for dock in instance.docks}
        grouped = _mission_activities(plan)
        for vehicle, chain in _exact_paths(instance, plan["trajectories"]):
            result["checked_vehicle_chains"] += 1
            missions = sorted(grouped[vehicle.id], key=lambda trip: trip["load"]["start"])
            if not missions:
                continue
            ends = [end for _, end, _, _ in chain]
            previous = vehicle.initial_position
            eligible_since = ticks(vehicle.availability, unit)
            if (eligible_since > instance.horizon
                    or _position_at(chain, ends, eligible_since) != base._position(previous)):
                raise ValueError(f"{vehicle.id}: initial pose differs at exact availability")
            result["checked_initial_approaches"] += 1
            for index, activities in enumerate(missions):
                start, end = activities["load"]["start"], activities["unload"]["end"]
                move = activities["move"]
                origin, destination = docks[move["origin_dock_id"]], docks[move["destination_dock_id"]]
                if (type(start) is not int or type(end) is not int
                        or not 0 <= eligible_since <= start < end <= instance.horizon):
                    raise ValueError(f"{vehicle.id}: inexact time or order for {move['mission_id']}")
                if (_position_at(chain, ends, start) != base._position(origin)
                        or _position_at(chain, ends, end) != base._position(destination)):
                    raise ValueError(f"{vehicle.id}: inexact custody boundary for {move['mission_id']}")
                if start - eligible_since < travel_ticks(previous, origin, vehicle.profile.speed, unit):
                    raise ValueError(f"{vehicle.id}: insufficient exact incoming travel for {move['mission_id']}")
                result["checked_successors"] += int(index > 0)
                previous, eligible_since = destination, end
    except (ValueError, KeyError, IndexError, TypeError, OverflowError) as exc:
        result["violations"].append(str(exc))
    result["valid"] = not result["violations"]
    return result


def gap_against_exact_mission_plan(instance: Instance, bound: dict, plan) -> dict:
    """Replay the nominal plan and check membership before forming a gap."""
    return _compare_witness(instance, bound, plan, scope=SCOPE, proof_version=PROOF_VERSION,
                            name="exact_mission_witness", check=exact_mission_witness)


def _compare_witness(instance, bound, plan, *, scope, proof_version, name, check):
    base._check_bound_identity(instance, bound, scope, proof_version)
    plan = raw(plan)
    replay = verify_bundle(instance, plan)
    if not replay["report"]["executable"]:
        return {"status": "invalid_incumbent", "scope": scope, "gap": None, "gap_ticks": None,
                "lower_bound_ticks": None, "diagnostics": replay["report"]["diagnostics"]}
    witness = check(instance, plan)
    if not witness["valid"]:
        return {"status": "scope_unverified", "scope": scope, "gap": None, "gap_ticks": None,
                "lower_bound_ticks": None, name: witness}
    objective = max(action["end"] for action in plan["actions"] if action["type"] == "D_sink")
    if objective != plan["objective"]:
        raise ValueError("makespan disagrees with final unloading")
    result = base._gap_against_makespan(instance, bound, objective, scope, proof_version)
    result[name] = witness
    result["nominal_replay_trace_hash"] = replay["report"]["trace_hash"]
    return result
