"""Prototype makespan cuts for mandatory service under exact C1/C3 hypotheses."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from fms.domain.units import ticks, travel_ticks
from fms.routing.parallel_bounds import EXACT_SCOPE, _travel_minimum, _transport_pools
from fms.scheduling.handling_model import action_id, carrier


@dataclass(frozen=True)
class Mode:
    literal: object
    duration: int
    resource: str | None


@dataclass(frozen=True)
class Service:
    ident: str
    ready: int
    tail: int
    modes: tuple[Mode, ...]


def overlap(first, second, left, right):
    return max(0, min(second, right) - max(first, left))


def mandatory_energy(ready, latest_end, duration, left, right):
    """Minimum intersection of a fixed-duration task with [left,right)."""
    if ready + duration > latest_end:
        raise ValueError("impossible time window")
    return min(overlap(ready, ready + duration, left, right),
               overlap(latest_end - duration, latest_end, left, right))


def chains(instance, built):
    """Derive safe heads and tails while forgetting all production mode choices."""
    unit = instance.time_unit.seconds_per_tick
    arm_duration = {arm.id: ticks(arm.service_duration, unit) for arm in instance.arms}
    process_duration = {(operation.id, alt.machine_id): ticks(alt.duration, unit)
                        for job in instance.jobs for operation in job.operations for alt in operation.alternatives}
    travel = _travel_minimum(instance, EXACT_SCOPE)
    vehicle_groups = _transport_pools(instance)
    dock_xy = {dock.id: tuple(dock.position) for dock in instance.docks}
    first_arrival = {}
    for mission in built.missions:
        pool = vehicle_groups[mission["job"]]
        if not pool:
            raise ValueError("mission has no compatible vehicle")
        first_arrival[mission["id"]] = min(
            ticks(v.availability, unit) + travel_ticks(v.initial_position, dock_xy[dock], v.profile.speed, unit)
            for v in pool for _, dock in mission["origins"]
        )

    data, arms, docks = defaultdict(list), defaultdict(list), defaultdict(list)
    endpoints, anchors = {}, {}
    for lit, action in built.exports:
        ident, kind = action["id"], action["type"]
        endpoints[ident] = action["start"], action["end"]
        if kind == "MOVE":
            duration = travel(action["job_id"], action["origin_dock_id"], action["destination_dock_id"])
        elif kind == "PROCESS":
            duration = process_duration[action["operation_id"], action["machine_id"]]
        else:
            resources = {r["kind"]: r["id"] for r in action["resources"]}
            arm = resources["arm"]
            duration = arm_duration[arm]
            arms[ident].append(Mode(lit, duration, arm))
            if (dock := resources.get("dock")) is not None:
                docks[ident].append(Mode(lit, duration, dock))
                if kind in ("C_source", "C"):
                    anchors[ident] = first_arrival[action["mission_id"]]
        data[ident].append(duration)

    heads, tails = {}, {}
    for job in instance.jobs:
        ordered = [action_id(job.id, None, "C_source")]
        for index, operation in enumerate(job.operations):
            ordered.append(action_id(job.id, None, "MOVE", index))
            ordered.extend(action_id(job.id, operation.id, kind)
                           for kind in ("D", "L", "PROCESS", "U", "C"))
        ordered.extend((action_id(job.id, None, "MOVE", len(job.operations)), action_id(job.id, None, "D_sink")))
        if any(not data[ident] for ident in ordered):
            raise ValueError(f"mandatory activity has no mode for {job.id}")
        ready = ticks(job.release, unit)
        for ident in ordered:
            ready = max(ready, anchors.get(ident, 0))
            heads[ident] = ready
            ready += min(data[ident])
        remaining = 0
        for ident in reversed(ordered):
            tails[ident] = remaining
            remaining += min(data[ident])
    return heads, tails, endpoints, arms, docks


def subsets(services):
    """Use every subset on small alphabets, with conservative sampling otherwise."""
    choices = {frozenset(m.resource for m in s.modes) for s in services}
    all_resources = sorted(set().union(*choices))
    if len(all_resources) <= 8:
        return [frozenset(ids) for n in range(1, len(all_resources) + 1)
                for ids in combinations(all_resources, n)]
    return sorted(choices | {frozenset(all_resources)} | {frozenset({r}) for r in all_resources},
                  key=lambda ids: (len(ids), sorted(ids)))


def as_services(heads, tails, modes):
    return tuple(Service(ident, heads[ident], tails[ident], tuple(choices))
                 for ident, choices in modes.items())


def analytic_floor(services, capacity):
    """Force a job onto a pool only if its complete alternative set fits there."""
    best, proof = 0, None
    for subset in subsets(services):
        forced = [s for s in services if all(m.resource in subset for m in s.modes)]
        if not forced:
            continue
        total_capacity = sum(capacity[resource] for resource in subset)
        mandatory_ticks = sum(min(m.duration for m in s.modes) for s in forced)
        lead, tail = min(s.ready for s in forced), min(s.tail for s in forced)
        bound = lead + (mandatory_ticks + total_capacity - 1) // total_capacity + tail
        if bound > best:
            best = bound
            proof = dict(resources=sorted(subset), capacity=total_capacity, activity_count=len(forced),
                         mandatory_ticks=mandatory_ticks, head=lead, tail=tail)
    return dict(floor_ticks=best, witness=proof)


def energy_rows(services, ceiling, capacity):
    """Generate optional-mode energy rows for busy parts of each resource."""
    per_resource = defaultdict(list)
    for serv in services:
        for mode in serv.modes:
            latest_end = ceiling - serv.tail
            if serv.ready + mode.duration <= latest_end:
                per_resource[mode.resource].append((serv, mode, latest_end))
    rows = {}
    for res, activities in per_resource.items():
        points = {0, ceiling}
        for s, m, deadline in activities:
            points.update((s.ready, s.ready + m.duration, deadline - m.duration, deadline))
        best = {}
        for left, right in combinations(sorted(points), 2):
            weighted = defaultdict(int)
            for s, m, deadline in activities:
                amount = mandatory_energy(s.ready, deadline, m.duration, left, right)
                if amount:
                    weighted[m.literal.index] += amount
            limit = (right - left) * capacity[res]
            if sum(weighted.values()) <= limit:
                continue
            key = tuple(sorted(weighted.items()))
            if key not in best or limit < best[key][0]:
                best[key] = (limit, res, left, right)
        rows.update({(res, key): row for key, row in best.items()})
    return rows


def add_energy(instance, built, ceiling):
    """Add only necessary inequalities for schedules with makespan <= ceiling."""
    heads, tails, endpoints, arms, docks = chains(instance, built)
    arm_services = as_services(heads, tails, arms)
    dock_services = as_services(heads, tails, docks)
    # The handling core uses NoOverlap for arms, even if a capacity field is present.
    arm_capacity = {r.id: 1 for r in instance.arms}
    dock_capacity = {r.id: r.capacity for r in instance.docks}
    floors = {"arm": analytic_floor(arm_services, arm_capacity),
              "dock": analytic_floor(dock_services, dock_capacity)}
    model = built.model
    for ident, (start, end) in endpoints.items():
        model.add(start >= heads[ident])
        model.add(end <= built.makespan - tails[ident])
    forbidden = 0
    for serv in arm_services:
        for mode in serv.modes:
            if serv.ready + mode.duration > ceiling - serv.tail:
                model.add(mode.literal == 0)
                forbidden += 1
    counts = {}
    windows = {}
    for label, services, capacity in (("arm", arm_services, arm_capacity),
                                      ("dock", dock_services, dock_capacity)):
        rows = energy_rows(services, ceiling, capacity)
        counts[label] = len(rows)
        windows[label] = sorted((dict(capacity=cap, resource=res, left=left, right=right,
                                           modes=len(key), energy_all_modes=sum(weight for _, weight in key))
                                 for (_, key), (cap, res, left, right) in rows.items()),
                                key=lambda row: -row["energy_all_modes"] / row["capacity"])[:8]
        for (_, key), (cap, _, _, _) in rows.items():
            model.add(sum(weight * model.get_bool_var_from_proto_index(index) for index, weight in key) <= cap)
    return dict(floors=floors, precedence_windows=len(endpoints),
                infeasible_service_modes=forbidden, resource_windows=counts, most_constrained=windows)
