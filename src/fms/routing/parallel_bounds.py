"""Nominal spatial lower bounds and a separate exact translational scope."""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from hashlib import sha256
from math import dist, floor, isfinite, isqrt
from pathlib import Path
from time import perf_counter

from ortools import __version__ as ORTOOLS_VERSION
from ortools.sat.python import cp_model

from fms.domain.schemas import Instance
from fms.domain.units import ticks, travel_ticks
from fms.orchestration.solver_budget import budgeted_solve
from fms.scheduling.handling_model import HandlingModel, build_model
from fms.validation.spatial import TOL as SPATIAL_POSE_TOLERANCE
from fms.validation.spacetime import plan_digest, raw

SCOPE = "validated_spatial_makespan"
PROOF_VERSION = "nominal-spatial-makespan-v1"
EXACT_SCOPE = "exact_translational_spatial_makespan"
EXACT_PROOF_VERSION = "exact-loaded-translation-v1"
EXACT_MOTION_SCOPE = "exact_translational_spatial_integer_motion"
MOTION_SCALE = 10**6
EXACT_HYPOTHESES = (
    "nominal spatial validator and event replay accept the plan",
    "loaded MOVE actions cover exactly their full time and specified dock endpoints",
    "loaded MOVE segments join exactly in time and position",
    "WAIT and TURN within a loaded MOVE are stationary",
    "translation on every loaded MOVE segment respects the exact vehicle speed",
)
COMMON_OMISSIONS = (
    "specific vehicle assignment and order",
    "empty motion, speed and heading",
    "positive travel duration beyond one tick between distinct docks",
    "continuous collision and route geometry",
    "dock dwell outside service",
    "terminal parking",
)
GAP_DEFINITION = "(validated_makespan - lower_bound_ticks) / max(1, validated_makespan)"


@dataclass(frozen=True)
class ServiceTimes:
    unload: int
    insert: int
    extract: int
    load: int


def _minimum_travel(docks, origin, destination):
    # The spatial checker permits a zero-tick MOVE only within its fixed
    # position tolerance. Action start/end are integer, even when segments
    # are fractional. This does not depend on segment count or speed error.
    return int(dist(docks[origin].position, docks[destination].position) > SPATIAL_POSE_TOLERANCE)


def _transport_pools(instance):
    return {
        job.id: tuple(v for v in instance.vehicles if job.load_class in v.compatible_load_classes)
        for job in instance.jobs
    }


def _travel_minimum(instance, scope):
    docks = {d.id: d for d in instance.docks}
    if scope == SCOPE:
        return lambda job, origin, destination: _minimum_travel(docks, origin, destination)

    speeds = {
        job: max(vehicle.profile.speed for vehicle in pool)
        for job, pool in _transport_pools(instance).items() if pool
    }

    @cache
    def bound(job, origin, destination):
        return travel_ticks(
            docks[origin].position, docks[destination].position,
            speeds[job], instance.time_unit.seconds_per_tick,
        )

    return bound


def _initial_report(instance, method, code_snapshot, scope=SCOPE):
    exact = scope == EXACT_SCOPE
    omitted = list(COMMON_OMISSIONS)
    if exact:
        omitted.remove("positive travel duration beyond one tick between distinct docks")
        omitted.remove("empty motion, speed and heading")
        omitted.append("empty motion and heading")
        omitted.append("loaded motion time beyond direct translation at maximum compatible speed")
    return {
        "schema_version": "1",
        "instance_hash": instance.content_hash(),
        "code_snapshot": code_snapshot,
        "scope": scope,
        "method": method,
        "proof_version": EXACT_PROOF_VERSION if exact else PROOF_VERSION,
        "status": "BOUND",
        "lower_bound_ticks": None,
        "proves_infeasible_within_horizon": False,
        "horizon": instance.horizon,
        "seconds_per_tick": instance.time_unit.seconds_per_tick,
        "proof": None,
        "omitted_constraints": omitted,
        "diagnostics": [],
        "components": {},
    }


def _eligible_service(instance, duration, points, permission):
    eligible = []
    for arm in instance.arms:
        if not permission(arm) or any(dist(arm.position, p) > arm.reach + 1e-9 for p in points):
            continue
        if any(
            dist(arm.position, [
                max(obstacle.minimum[k], min(arm.position[k], obstacle.maximum[k]))
                for k in (0, 1)
            ]) <= arm.reach + instance.spatial_config.tolerance
            for obstacle in instance.obstacles
        ):
            continue
        eligible.append(duration[arm.id])
    return min(eligible, default=None)


def _find_machine_services(instance, machines, docks, durations):
    buffers = {b.id: b for b in instance.buffers}
    times = {}
    for machine in machines.values():
        dock = docks[machine.dock].position
        entry = buffers[machine.in_buffer].position
        exit = buffers[machine.out_buffer].position

        def permitted(arm):
            return machine.id in arm.compatible_machines

        pairs = ((dock, entry), (entry, machine.position),
                 (machine.position, exit), (exit, dock))
        values = [_eligible_service(instance, durations, pair, permitted) for pair in pairs]
        if all(value is not None for value in values):
            times[machine.id] = ServiceTimes(*values)
    return times


def _earliest_machine_start(start, length, calendar):
    for unavailable in calendar:
        if start < unavailable.end and unavailable.start < start + length:
            start = unavailable.end
    return start


def _infeasible(report, reason):
    report.update(status="INFEASIBLE", proves_infeasible_within_horizon=True)
    report["diagnostics"].append(reason)
    return report


def analytic_bound(instance: Instance, *, code_snapshot: str | None = None) -> dict:
    """Free machine-mode DP, plus necessary aggregate machine and arm work.

    The per-job state is earliest completion of the last loading service at
    each dock. Each transition ignores contention and may choose the shortest
    allowed duration of each independent service. Its earliest-start map is
    monotone, so later completions at the same dock cannot improve this bound.
    """
    return _analytic_bound(instance, scope=SCOPE, code_snapshot=code_snapshot)


def _analytic_bound(instance, *, scope, code_snapshot):
    started = perf_counter()
    instance = Instance.model_validate(instance.model_dump())
    report = _initial_report(instance, "analytic_route_mode_dp", code_snapshot, scope)
    report["omitted_constraints"].extend([
        "simultaneous machine, arm, buffer and dock capacities",
        "aggregate vehicle sharing except earliest availability",
    ])
    travel_proof = (
        "Charge at least one tick per distinct dock transfer."
        if scope == SCOPE else
        "Charge the rationally rounded direct travel time at maximum compatible speed."
    )
    report["proof"] = (
        "Earliest completion per job and dock with freely chosen machine mode, "
        f"minimum eligible arm durations and the machine calendar. {travel_proof} "
        "Necessary work over mandatory machine subsets and all arms supplies additional bounds."
    )

    def done():
        report["build_runtime_seconds"] = perf_counter() - started
        return report

    source, sink = instance.layout.source_dock_id, instance.layout.sink_dock_id
    if source is None or sink is None:
        report.update(status="UNSUPPORTED", diagnostics=["explicit source and sink docks required"])
        return done()
    unit = instance.time_unit.seconds_per_tick
    docks = {d.id: d for d in instance.docks}
    machines = {m.id: m for m in instance.machines}
    calendars = {
        m.id: sorted(m.calendar, key=lambda window: window.start) for m in instance.machines
    }
    durations = {a.id: ticks(a.service_duration, unit) for a in instance.arms}
    loading = _eligible_service(instance, durations, (instance.layout.source, docks[source].position),
                                lambda arm: arm.serves_source)
    unloading = _eligible_service(instance, durations, (docks[sink].position, instance.layout.sink),
                                  lambda arm: arm.serves_sink)
    if loading is None or unloading is None:
        _infeasible(report, "no eligible arm for source loading or final unloading")
        return done()
    times = _find_machine_services(instance, machines, docks, durations)
    compatible = _transport_pools(instance)
    travel = _travel_minimum(instance, scope)
    job_completion = {}
    machine_work = []
    arm_work = len(instance.jobs) * (loading + unloading)
    for job in instance.jobs:
        if not compatible[job.id]:
            _infeasible(report, f"no compatible vehicle for job {job.id}")
            return done()
        available = min(ticks(vehicle.availability, unit) for vehicle in compatible[job.id])
        at_dock = {source: max(ticks(job.release, unit), available) + loading}
        for operation in job.operations:
            choices = defaultdict(list)
            occupancy = {}
            handling = []
            for alternative in operation.alternatives:
                mid = alternative.machine_id
                if mid not in times:
                    continue
                service = times[mid]
                occupancy[mid] = service.insert + ticks(alternative.duration, unit) + service.extract
                handling.append(service.unload + service.insert + service.extract + service.load)
                dock = machines[mid].dock
                arrival = min(end + travel(job.id, origin, dock)
                              for origin, end in at_dock.items())
                start = _earliest_machine_start(arrival + service.unload, occupancy[mid], calendars[mid])
                choices[dock].append(start + occupancy[mid] + service.load)
            if not choices:
                _infeasible(report, f"no eligible machine with all four services for {job.id}/{operation.id}")
                return done()
            at_dock = {dock: min(ends) for dock, ends in choices.items()}
            machine_work.append((frozenset(occupancy), min(occupancy.values())))
            arm_work += min(handling)
        job_completion[job.id] = min(end + travel(job.id, dock, sink)
                                     for dock, end in at_dock.items()) + unloading

    machine_sets = {pool for pool, _ in machine_work}
    machine_sets.add(frozenset().union(*(pool for pool, _ in machine_work)))
    machine_loads = []
    for pool in sorted(machine_sets, key=lambda subset: sorted(subset)):
        mandatory_work = sum(length for possible, length in machine_work if possible <= pool)
        capacity = len(pool)
        machine_loads.append({
            "machines": sorted(pool),
            "work_ticks": mandatory_work,
            "lower_bound_ticks": (mandatory_work + capacity - 1) // capacity,
        })
    arm_capacity = len(instance.arms)
    arm_load = (arm_work + arm_capacity - 1) // arm_capacity
    lower = max(max(job_completion.values()), max(x["lower_bound_ticks"] for x in machine_loads), arm_load)
    report.update(lower_bound_ticks=lower, components={
        "earliest_sink_completion_by_job": job_completion,
        "machine_workloads": machine_loads,
        "arm_workload": {"arms": arm_capacity, "work_ticks": arm_work, "lower_bound_ticks": arm_load},
    })
    if lower > instance.horizon:
        _infeasible(report, "necessary work or earliest delivery exceeds the horizon")
    return done()


def _add_transport_relaxation(instance: Instance, built: HandlingModel, *, scope=SCOPE) -> None:
    model = built.model
    docks = {d.id: d for d in instance.docks}
    arms = {a.id: a for a in instance.arms}
    pools = _transport_pools(instance)
    travel = _travel_minimum(instance, scope)
    unit = instance.time_unit.seconds_per_tick
    occupied = defaultdict(list)
    for index, mission in enumerate(built.missions):
        pool = pools[mission["job"]]
        load_start, _ = mission["load"]
        _, unload_end = mission["unload"]
        move_start, move_end = mission["move"]
        # No job can select an unsupported vehicle class (proved by analytic_bound).
        model.add(load_start >= min(ticks(v.availability, unit) for v in pool))
        for origin_on, origin in mission["origins"]:
            for destination_on, destination in mission["destinations"]:
                minimum = travel(mission["job"], origin, destination)
                if minimum:
                    conditions = [mode for mode in (origin_on, destination_on) if not isinstance(mode, int)]
                    model.add(move_end >= move_start + minimum).only_enforce_if(conditions)
        duration = model.new_int_var(1, instance.horizon, f"mission:{index}:duration")
        interval = model.new_interval_var(load_start, duration, unload_end, f"mission:{index}:occupation")
        occupied[frozenset(v.id for v in pool)].append(interval)

    unavailable = {}
    for vehicle in instance.vehicles:
        wait = min(instance.horizon, ticks(vehicle.availability, unit))
        if wait:
            unavailable[vehicle.id] = model.new_fixed_size_interval_var(0, wait, f"{vehicle.id}:unavailable")
    # Each mission uses one compatible vehicle throughout [load.start, unload.end).
    # Every subset bound remains true when all assignments are forgotten.
    capacity_pools = occupied.keys() | {frozenset(v.id for v in instance.vehicles)}
    for pool in sorted(capacity_pools, key=lambda subset: sorted(subset)):
        intervals = [interval for eligible, missions in occupied.items() if eligible <= pool for interval in missions]
        intervals.extend(unavailable[vid] for vid in sorted(pool) if vid in unavailable)
        model.add_cumulative(intervals, [1] * len(intervals), len(pool))

    dock_intervals = defaultdict(list)
    for presence, action in built.exports:
        if action["type"] not in {"C_source", "C", "D", "D_sink"}:
            continue
        dock = next(resource["id"] for resource in action["resources"] if resource["kind"] == "dock")
        arm = next(resource["id"] for resource in action["resources"] if resource["kind"] == "arm")
        duration = ticks(arms[arm].service_duration, unit)
        dock_intervals[dock].append(model.new_optional_fixed_size_interval_var(
            action["start"], duration, presence, f'{action["id"]}:{dock}:{arm}'
        ))
    for dock, intervals in dock_intervals.items():
        model.add_cumulative(intervals, [1] * len(intervals), docks[dock].capacity)


def relaxation_bound(
    instance: Instance, *, root: Path | None = None, max_seconds: float | None = None,
    code_snapshot: str | None = None,
) -> dict:
    """Return a global bound from a free-assignment CP-SAT timing relaxation.

    A solver incumbent, optimum or status recorded under the solver subrecord
    concerns only this relaxation. Only the proven objective bound is promoted.
    """
    return _relaxation_bound(instance, scope=SCOPE, root=root, max_seconds=max_seconds,
                             code_snapshot=code_snapshot)


def _relaxation_bound(instance, *, scope, root, max_seconds, code_snapshot, extend_model=None):
    started = perf_counter()
    instance = Instance.model_validate(instance.model_dump())
    analytic = _analytic_bound(instance, scope=scope, code_snapshot=code_snapshot)
    report = _initial_report(instance, "cp_sat_free_assignment_timing_relaxation", code_snapshot, scope)
    report.update(
        analytic=analytic, status=analytic["status"], lower_bound_ticks=analytic["lower_bound_ticks"],
        proves_infeasible_within_horizon=analytic["proves_infeasible_within_horizon"],
        proof=(
            "Project any validated spatial plan to its selected machine and arm modes, integer action times "
            "and extended machine/buffer reservations. Keep those timing constraints, dock service capacity, "
            "and loaded-mission demand on compatible vehicle pools with availability. Preserve makespan. "
            "Drop all route identity and continuity. Thus the relaxed optimum is a lower bound."
        ),
    )
    if scope == EXACT_SCOPE:
        report["hypotheses"] = list(EXACT_HYPOTHESES)
        report["proof"] += (
            " The triangle inequality under exact loaded position, speed and time gives the direct "
            "travel lower bound, rounded up because every MOVE action spans integer ticks."
        )
    report["diagnostics"].extend(analytic["diagnostics"])
    requested = instance.solver_config.max_time_seconds if max_seconds is None else max_seconds
    if isinstance(requested, bool) or not isfinite(requested) or requested < 0:
        raise ValueError("max_seconds must be a finite nonnegative solver allowance")
    allowance = min(requested, instance.solver_config.max_time_seconds)
    solver_record = {
        "version": ORTOOLS_VERSION, "invoked": False, "status": "NOT_RUN",
        "requested_seconds": allowance, "effective_seconds": 0.0, "runtime_seconds": 0.0,
        "seed": instance.solver_config.random_seed, "workers": instance.solver_config.workers,
        "model_statistics": None, "model_sha256": None, "raw_best_objective_bound_ticks": None,
        "accepted_lower_bound_ticks": None, "relaxed_incumbent_ticks": None,
    }
    report["solver"] = solver_record

    def done():
        report.setdefault("build_runtime_seconds", perf_counter() - started)
        report["wall_runtime_seconds"] = perf_counter() - started
        return report

    if analytic["status"] != "BOUND" or allowance == 0:
        return done()
    try:
        built = build_model(instance, fleet=True, spatial=True)
        _add_transport_relaxation(instance, built, scope=scope)
        if extend_model is not None:
            report["components"].update(extend_model(instance, built))
        validation_error = built.model.validate()
    except (ValueError, OverflowError, TypeError) as exc:
        solver_record["status"] = "MODEL_INVALID"
        report["diagnostics"].append(f"cannot build relaxation: {exc}")
        return done()
    solver_record["model_statistics"] = {
        "variables": len(built.model.proto.variables),
        "constraints": len(built.model.proto.constraints),
    }
    # OR-Tools 9.15 exposes a pybind proto. Reconstruct the standard
    # protobuf for a deterministic binary fingerprint.
    from google.protobuf import text_format
    from ortools.sat import cp_model_pb2
    model_proto = text_format.Parse(str(built.model.proto), cp_model_pb2.CpModelProto())
    solver_record["model_sha256"] = sha256(model_proto.SerializeToString(deterministic=True)).hexdigest()
    report["build_runtime_seconds"] = perf_counter() - started
    if validation_error:
        solver_record["status"] = "MODEL_INVALID"
        report["diagnostics"].append(validation_error)
        return done()

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = allowance
    solver.parameters.num_search_workers = instance.solver_config.workers
    solver.parameters.random_seed = instance.solver_config.random_seed
    outcome = budgeted_solve(solver, built.model, root=root)
    status = solver.status_name(outcome.status)
    solver_record.update(invoked=outcome.invoked, status=status, effective_seconds=outcome.allowance_seconds)
    if outcome.reason:
        report["diagnostics"].append(outcome.reason)
    if not outcome.invoked:
        return done()
    solver_record["runtime_seconds"] = solver.wall_time
    if status == "INFEASIBLE":
        _infeasible(report, "CP-SAT proved the free-assignment timing relaxation infeasible at this horizon")
        return done()
    if status in {"OPTIMAL", "FEASIBLE"}:
        solver_record["relaxed_incumbent_ticks"] = solver.value(built.makespan)
    if status in {"OPTIMAL", "FEASIBLE", "UNKNOWN"}:
        raw_bound = solver.best_objective_bound
        if isfinite(raw_bound):
            solver_record["raw_best_objective_bound_ticks"] = raw_bound
            # The CP public bound is a float. Use it conservatively only in the
            # exact-integer range of that format, and only within the modeled domain.
            if instance.horizon <= 2**53 and 0 <= raw_bound <= instance.horizon:
                solver_record["accepted_lower_bound_ticks"] = floor(raw_bound)
    cp_bound = solver_record["accepted_lower_bound_ticks"]
    if cp_bound is not None:
        report["lower_bound_ticks"] = max(report["lower_bound_ticks"], cp_bound)
    relaxed_incumbent = solver_record["relaxed_incumbent_ticks"]
    if relaxed_incumbent is not None and report["lower_bound_ticks"] > relaxed_incumbent:
        report.update(status="INCONSISTENT", lower_bound_ticks=None)
        report["diagnostics"].append("timing lower bound exceeds a relaxation incumbent")
    return done()


def gap_against_validated_makespan(instance: Instance, bound: dict, objective: int) -> dict:
    """Compare a nominal makespan already validated by the caller to its bound."""
    return _gap_against_makespan(instance, bound, objective, SCOPE, PROOF_VERSION)


def _check_bound_identity(instance, bound, scope, proof_version):
    if (bound.get("instance_hash") != instance.content_hash()
            or bound.get("scope") != scope or bound.get("proof_version") != proof_version
            or bound.get("horizon") != instance.horizon):
        raise ValueError("bound is for a different instance or proof scope")


def _gap_against_makespan(instance, bound, objective, scope, proof_version):
    if type(objective) is not int or not 0 < objective <= instance.horizon:
        raise ValueError("validated objective must be a positive integer within the horizon")
    _check_bound_identity(instance, bound, scope, proof_version)
    if bound.get("status") == "INCONSISTENT":
        raise ValueError("the relaxation certificate is inconsistent")
    if bound.get("proves_infeasible_within_horizon"):
        raise ValueError("validated incumbent contradicts the infeasibility proof")
    lower = bound.get("lower_bound_ticks")
    if lower is None:
        return {"status": "heuristic_incumbent", "makespan_ticks": objective,
                "lower_bound_ticks": None, "gap_ticks": None, "gap": None,
                "gap_definition": GAP_DEFINITION, "scope": scope}
    if bound.get("status") != "BOUND" or type(lower) is not int or not 0 <= lower <= objective:
        raise ValueError("invalid lower bound or contradiction with the validated incumbent")
    difference = objective - lower
    status = ("primary_optimum_proven" if difference == 0 else
              "bounded_incumbent" if lower > 0 else "heuristic_incumbent")
    return {"status": status, "makespan_ticks": objective, "lower_bound_ticks": lower,
            "gap_ticks": difference, "gap": difference / max(1, objective),
            "gap_definition": GAP_DEFINITION, "scope": scope}


def _fraction(value):
    if type(value) not in (int, float):
        raise ValueError("expected a finite numeric value")
    return Fraction(str(value))


def _position(point):
    if len(point) != 2:
        raise ValueError("expected a two-dimensional position")
    return tuple(_fraction(value) for value in point)


def _distance_squared(origin, destination):
    return sum((right - left)**2 for left, right in zip(origin, destination))


def _motion_bound(instance):
    """Free-mode dynamic program with directed, downward-rounded travel costs."""
    source, sink = instance.layout.source_dock_id, instance.layout.sink_dock_id
    docks = {dock.id: _position(dock.position) for dock in instance.docks}
    machine_docks = {machine.id: machine.dock for machine in instance.machines}
    compatible = _transport_pools(instance)
    unit = _fraction(instance.time_unit.seconds_per_tick)
    costs = {}
    for job in instance.jobs:
        speed = max(_fraction(vehicle.profile.speed) for vehicle in compatible[job.id])

        @cache
        def travel(origin, destination):
            time_squared = _distance_squared(docks[origin], docks[destination]) / (speed * unit)**2
            # Integer square root rounds downward, even at rational boundaries.
            return isqrt((time_squared.numerator * MOTION_SCALE**2) // time_squared.denominator)

        cost_by_dock = {source: 0}
        for operation in job.operations:
            destinations = sorted({machine_docks[mode.machine_id] for mode in operation.alternatives})
            cost_by_dock = {
                dock: min(previous + travel(origin, dock) for origin, previous in cost_by_dock.items())
                for dock in destinations
            }
        costs[job.id] = min(previous + travel(origin, sink) for origin, previous in cost_by_dock.items())

    total = sum(costs.values())
    return {
        "scope": EXACT_MOTION_SCOPE,
        "objective": "total_motion_ticks",
        "lower_bound_ticks": (total + MOTION_SCALE - 1) // MOTION_SCALE,
        "scaled_loaded_translation_lower_bound": total,
        "scaled_by_job": costs,
        "scale": MOTION_SCALE,
        "proof": (
            "Ignore contention and choose machine modes freely. Floor each exact direct loaded translation "
            "time at maximum compatible speed to the stated scale, minimize over each job's dock sequences, "
            "and sum. Exact total integer motion includes all loaded translation, empty travel and turns, "
            "so round upward only after the sum. This proof assumes exact agreement of the reported "
            "integer objective and measured motion duration."
        ),
    }


def exact_kinematic_bound(
    instance: Instance, *, root: Path | None = None, max_seconds: float | None = None,
    code_snapshot: str | None = None,
) -> dict:
    """Strengthened bound under exact loaded translational kinematics.

    Check the hypotheses on an already validated plan before comparing its
    objectives. This narrower scope cannot prune the nominal layout search.
    """
    started = perf_counter()
    result = _relaxation_bound(instance, scope=EXACT_SCOPE, root=root, max_seconds=max_seconds,
                               code_snapshot=code_snapshot)
    result["motion_bound"] = _motion_bound(instance) if result["status"] == "BOUND" else None
    result["wall_runtime_seconds"] = perf_counter() - started
    return result


def _verify_exact_move(action, segments, docks, speed_per_tick):
    start, end = _fraction(action["start"]), _fraction(action["end"])
    origin = docks[action["origin_dock_id"]]
    destination = docks[action["destination_dock_id"]]
    if start == end:
        if origin != destination or segments:
            raise ValueError("zero-time MOVE must remain exactly at its dock without a segment")
        return
    if not segments:
        raise ValueError("MOVE has no segments for its positive time envelope")
    cursor, position = start, origin
    for index, segment in enumerate(sorted(segments, key=lambda item: _fraction(item["start"]))):
        if segment["vehicle_id"] != action["vehicle_id"] or segment["loaded"] is not True:
            raise ValueError(f"segment {index} disagrees with the MOVE vehicle or load")
        begin, finish = _fraction(segment["start"]), _fraction(segment["end"])
        before, after = _position(segment["start_position"]), _position(segment["end_position"])
        if begin != cursor or before != position:
            raise ValueError(f"segment {index} has an inexact start time or position")
        if not begin < finish <= end:
            raise ValueError(f"segment {index} has an invalid time interval")
        squared = _distance_squared(before, after)
        if segment["type"] in {"WAIT", "TURN"}:
            if squared:
                raise ValueError(f"segment {index} translates while stationary")
        elif segment["type"] != "MOVE":
            raise ValueError(f"segment {index} is not a loaded move, wait or turn")
        elif squared > ((finish - begin) * speed_per_tick)**2:
            raise ValueError(f"segment {index} exceeds exact translational speed")
        cursor, position = finish, after
    if cursor != end or position != destination:
        raise ValueError("MOVE does not end at its exact time and destination dock")


def exact_speed_witness(instance: Instance, plan) -> dict:
    """Check additional scope hypotheses with rational arithmetic and raw trajectories.

    This function accepts a nominally validated plan. It checks loaded MOVE
    proofs from segment data without using the route solver or its durations.
    """
    plan = raw(plan)
    result = {
        "scope": EXACT_SCOPE,
        "proof_version": EXACT_PROOF_VERSION,
        "instance_hash": instance.content_hash(),
        "plan_hash": None,
        "valid": False,
        "checked_loaded_moves": 0,
        "exact_integer_motion_ticks": None,
        "violations": [],
    }
    if not isinstance(plan, dict) or plan.get("instance_hash") != result["instance_hash"]:
        result["violations"].append("plan is for a different instance")
        return result
    try:
        result["plan_hash"] = plan_digest(plan)
        docks = {dock.id: _position(dock.position) for dock in instance.docks}
        unit = _fraction(instance.time_unit.seconds_per_tick)
        vehicles = {vehicle.id: vehicle for vehicle in instance.vehicles}
        jobs = {job.id: job for job in instance.jobs}
        moves = [action for action in plan["actions"] if action["type"] == "MOVE"]
        move_ids = {action["id"] for action in moves}
        if len(moves) != len(move_ids) or len(moves) != sum(len(job.operations) + 1 for job in jobs.values()):
            raise ValueError("loaded MOVE coverage disagrees with job operations")
        by_action = defaultdict(list)
        movement = Fraction(0)
        for segment in plan["trajectories"]:
            action_id = segment.get("action_id")
            segment_type = segment["type"]
            if segment_type in {"MOVE", "EMPTY_MOVE", "TURN"}:
                duration = _fraction(segment["end"]) - _fraction(segment["start"])
                if duration <= 0:
                    raise ValueError("invalid motion duration")
                movement += duration
            if action_id in move_ids:
                by_action[action_id].append(segment)
            elif segment_type == "MOVE":
                raise ValueError("unlinked loaded MOVE segment")
        for action in moves:
            vehicle = vehicles[action["vehicle_id"]]
            if jobs[action["job_id"]].load_class not in vehicle.compatible_load_classes:
                raise ValueError(f'{action["id"]}: load class incompatible with vehicle')
            if type(action["start"]) is not int or type(action["end"]) is not int:
                raise ValueError(f'{action["id"]}: MOVE action does not use integer ticks')
            speed = _fraction(vehicle.profile.speed) * unit
            try:
                _verify_exact_move(action, by_action[action["id"]], docks, speed)
            except ValueError as exc:
                raise ValueError(f'{action["id"]}: {exc}') from exc
            result["checked_loaded_moves"] += 1
        incumbent_motion = plan.get("movement_objective")
        if type(incumbent_motion) is int and movement == incumbent_motion:
            result["exact_integer_motion_ticks"] = incumbent_motion
    except (ValueError, KeyError, OverflowError, TypeError) as exc:
        result["violations"].append(str(exc))
    result["valid"] = not result["violations"]
    return result


def gap_against_validated_exact_plan(instance: Instance, bound: dict, plan) -> dict:
    """Compare a nominally validated plan, only after checking the exact scope."""
    _check_bound_identity(instance, bound, EXACT_SCOPE, EXACT_PROOF_VERSION)
    plan = raw(plan)
    witness = exact_speed_witness(instance, plan)
    if not witness["valid"]:
        return {"status": "scope_unverified", "scope": EXACT_SCOPE, "gap": None,
                "lower_bound_ticks": None, "gap_ticks": None, "exact_speed_witness": witness, "secondary_gap": None}
    objective = plan["objective"]
    if objective != max(action["end"] for action in plan["actions"] if action["type"] == "D_sink"):
        raise ValueError("makespan disagrees with final unloading")
    report = _gap_against_makespan(instance, bound, objective, EXACT_SCOPE, EXACT_PROOF_VERSION)
    report.update(exact_speed_witness=witness, secondary_gap=None)
    motion = witness["exact_integer_motion_ticks"]
    movement_bound = bound.get("motion_bound")
    if motion is not None and movement_bound is not None:
        lower = movement_bound["lower_bound_ticks"]
        if (movement_bound.get("scope") != EXACT_MOTION_SCOPE or movement_bound.get("objective") != "total_motion_ticks"
                or type(lower) is not int or not 0 <= lower <= motion):
            raise ValueError("movement bound contradicts the witness or proof scope")
        if report["status"] == "primary_optimum_proven":
            difference = motion - lower
            report["secondary_gap"] = {
                "status": "lexicographic_optimum_proven" if difference == 0 else "bounded_secondary_incumbent",
                "makespan_ticks": objective, "movement_ticks": motion,
                "lower_bound_ticks": lower, "gap_ticks": difference,
                "gap": difference / max(1, motion),
                "gap_definition": "(movement_ticks - lower_bound_ticks) / max(1, movement_ticks)",
                "scope": EXACT_MOTION_SCOPE,
                "primary_scope": EXACT_SCOPE,
            }
    return report
