"""Enumerate fleet itineraries and machine orders in small exact-translation controls."""

import argparse
from collections import defaultdict
from itertools import permutations, product
import json
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.domain.units import ticks, travel_ticks
from fms.orchestration.state import atomic_json


STAGES = ("C_source", "LOAD_MOVE", "D", "L", "PROCESS", "U", "C", "UNLOAD_MOVE", "D_sink")
PICKUP = ("C_source", "C")
DELIVERY = ("D", "D_sink")
TRANSLATION = ("LOAD_MOVE", "UNLOAD_MOVE")


def earliest(durations, initial, edges):
    """Longest paths in the finite precedence DAG for one chosen order."""
    values = dict.fromkeys(durations, 0)
    values.update(initial)
    remaining = dict.fromkeys(durations, 0)
    successors = defaultdict(list)
    for predecessor, successor, lag in edges:
        remaining[successor] += 1
        successors[predecessor].append((successor, lag))
    ready = [node for node in remaining if remaining[node] == 0]
    completed = 0
    while ready:
        node = ready.pop()
        completed += 1
        for successor, lag in successors[node]:
            values[successor] = max(values[successor], values[node] + durations[node] + lag)
            remaining[successor] -= 1
            if remaining[successor] == 0:
                ready.append(successor)
    return values if completed == len(durations) else None


def enumerate_bounds(instance, route_floor=None):
    unit = instance.time_unit.seconds_per_tick
    jobs = list(instance.jobs)
    fleet = list(instance.vehicles)
    if not 1 <= len(jobs) <= 2 or not 1 <= len(fleet) <= 2 or any(
        len(job.operations) != 1 or len(job.operations[0].alternatives) != 1 for job in jobs
    ):
        raise ValueError("this exhaustive order control supports one fixed operation per job and at most two jobs and vehicles")
    docks = {dock.id: dock.position for dock in instance.docks}
    machines = {machine.id: machine for machine in instance.machines}
    chosen = {job.id: job.operations[0].alternatives[0] for job in jobs}
    if any(machines[mode.machine_id].capacity != 1 for mode in chosen.values()):
        raise ValueError("this order control requires unary processing resources")
    start, end = 'dock:' + instance.layout.source_dock_id, 'dock:' + instance.layout.sink_dock_id
    arcs = {(job.id, 0): (start, 'dock:' + machines[chosen[job.id].machine_id].dock) for job in jobs}
    arcs.update({(job.id, 1): ('dock:' + machines[chosen[job.id].machine_id].dock, end) for job in jobs})
    positions = {'dock:' + name: point for name, point in docks.items()}
    positions.update({'initial:' + vehicle.id: vehicle.initial_position for vehicle in fleet})

    def cost(vehicle, start, end):
        if route_floor is not None:
            return route_floor(vehicle.id, start, end)
        return travel_ticks(positions[start], positions[end], vehicle.profile.speed, unit)

    service_min = min(ticks(arm.service_duration, unit) for arm in instance.arms)
    base_durations = {(job.id, stage): service_min for job in jobs for stage in STAGES}
    base_durations.update({(job.id, "PROCESS"): ticks(chosen[job.id].duration, unit) for job in jobs})
    fixed_edges = [((job.id, a), (job.id, b), 0) for job in jobs for a, b in zip(STAGES, STAGES[1:])]
    releases = {(job.id, "C_source"): ticks(job.release, unit) for job in jobs}
    compatible = {job.id: [vehicle for vehicle in fleet if job.load_class in vehicle.compatible_load_classes] for job in jobs}
    machine_jobs = defaultdict(list)
    for job in jobs:
        machine_jobs[chosen[job.id].machine_id].append(job.id)

    observations = []
    disconnected_orders = 0
    for assignment in product(*(compatible[mission[0]] for mission in arcs)):
        durations = dict(base_durations)
        assigned = defaultdict(list)
        for (job, phase), vehicle in zip(arcs, assignment):
            durations[job, TRANSLATION[phase]] = cost(vehicle, *arcs[job, phase])
            assigned[vehicle.id].append((job, phase))
        for sequences in product(*(permutations(assigned[vehicle.id]) for vehicle in fleet)):
            if None in durations.values():
                disconnected_orders += 1
                continue
            edges, openings = list(fixed_edges), dict(releases)
            disconnected = False
            for vehicle, seq in zip(fleet, sequences):
                if not seq:
                    continue
                approach = cost(vehicle, 'initial:' + vehicle.id, arcs[seq[0]][0])
                if approach is None:
                    disconnected = True
                    break
                first = seq[0][0], PICKUP[seq[0][1]]
                openings[first] = max(openings.get(first, 0), ticks(vehicle.availability, unit) + approach)
                for before, after in zip(seq, seq[1:]):
                    transit = cost(vehicle, arcs[before][1], arcs[after][0])
                    if transit is None:
                        disconnected = True
                        break
                    edges.append(((before[0], DELIVERY[before[1]]), (after[0], PICKUP[after[1]]), transit))
            if disconnected:
                disconnected_orders += 1
                continue
            for machine_orders in product(*(permutations(rows) for rows in machine_jobs.values())):
                machine_edges = [((a, "U"), (b, "L"), 0) for order in machine_orders for a, b in zip(order, order[1:])]
                values = earliest(durations, openings, edges + machine_edges)
                lower = (max(values[job.id, "D_sink"] + durations[job.id, "D_sink"] for job in jobs)
                         if values is not None else None)
                observations.append(dict(itineraries={v.id: sequence for v, sequence in zip(fleet, sequences)},
                                         machine_orders=machine_orders, lower_bound_ticks=lower))
    candidates = [row for row in observations if row["lower_bound_ticks"] is not None]
    best = min((row["lower_bound_ticks"] for row in candidates), default=None)
    closed = [row["lower_bound_ticks"] for row in candidates if all(
        sum(any(trip[0] == job.id for trip in sequence) for sequence in row["itineraries"].values()) == 1
        for job in jobs)]
    return dict(instance_hash=instance.content_hash(),
                scope="exact translation, integer service timestamps and exact initial pose at tick availability",
                omitted=["robot collisions and obstacles", "arm contention", "buffer capacity", "parking"],
                checked_orders=len(observations), cycles=len(observations) - len(candidates),
                disconnected_itineraries=disconnected_orders, lower_bound_ticks=best,
                no_vehicle_change_lower_bound_ticks=min(closed) if closed else None, patterns=observations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = enumerate_bounds(load_instance(args.instance))
    atomic_json(args.out, result)
    print(json.dumps({key: value for key, value in result.items() if key != "patterns"}))


if __name__ == "__main__":
    main()
