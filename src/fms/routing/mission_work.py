"""A checkable predecessor matching bound on necessary exact fleet work."""

from collections import defaultdict
from math import inf

from fms.domain.units import ticks, travel_ticks


def minimum_assignment(costs):
    """Rectangular Hungarian algorithm with integer primal and dual evidence."""
    n, m = len(costs), len(costs[0])
    if n > m:
        raise ValueError("more successors than possible predecessor columns")
    row_dual, col_dual = [0] * (n + 1), [0] * (m + 1)
    matching, previous = [0] * (m + 1), [0] * (m + 1)
    for row in range(1, n + 1):
        matching[0] = row
        column = 0
        slack, reached = [inf] * (m + 1), [False] * (m + 1)
        while True:
            reached[column] = True
            active = matching[column]
            delta, destination = inf, 0
            for j in range(1, m + 1):
                if reached[j]:
                    continue
                cost = costs[active - 1][j - 1]
                if cost is not None:
                    reduced_cost = cost - row_dual[active] - col_dual[j]
                    if reduced_cost < slack[j]:
                        slack[j], previous[j] = reduced_cost, column
                if slack[j] < delta:
                    delta, destination = slack[j], j
            if destination == 0:
                raise ValueError("no assignment of all successors")
            for j in range(m + 1):
                if reached[j]:
                    row_dual[matching[j]] += delta
                    col_dual[j] -= delta
                else:
                    slack[j] -= delta
            column = destination
            if matching[column] == 0:
                break
        while column:
            predecessor = previous[column]
            matching[column] = matching[predecessor]
            column = predecessor
    columns = [None] * n
    for column, row in enumerate(matching[1:]):
        if row:
            columns[row - 1] = column
    u, v = row_dual[1:], col_dual[1:]
    primal = sum(costs[row][column] for row, column in enumerate(columns))
    if len(set(columns)) != n or any(value > 0 for value in v):
        raise ValueError("invalid assignment or column potential")
    if any(u[row] + v[column] > cost for row, entries in enumerate(costs)
           for column, cost in enumerate(entries) if cost is not None):
        raise ValueError("assignment dual has a negative reduced cost")
    if primal != sum(u) + sum(v):
        raise ValueError("assignment primal and dual differ")
    return primal, columns, u, v


def matching_floor(instance):
    """Necessary custody and incoming work before last unload, under exact translation.

    Mode choices may differ between edges. Paths, precedence times and roots
    of cycles are relaxed in the matching.
    """
    if (not instance.layout.source_dock_id or not instance.layout.sink_dock_id
            or not instance.arms or not instance.vehicles):
        return None
    unit = instance.time_unit.seconds_per_tick
    dwell = min(ticks(arm.service_duration, unit) for arm in instance.arms)
    docks = {dock.id: dock.position for dock in instance.docks}
    machine_docks = {machine.id: machine.dock for machine in instance.machines}
    eligible = defaultdict(list)
    for vehicle in instance.vehicles:
        for load in vehicle.compatible_load_classes:
            eligible[load].append(vehicle)
    if any(not eligible[job.load_class] for job in instance.jobs):
        return None
    missions = []
    for job in instance.jobs:
        positions = [[instance.layout.source_dock_id]]
        positions += [sorted({machine_docks[alt.machine_id] for alt in op.alternatives}) for op in job.operations]
        positions += [[instance.layout.sink_dock_id]]
        missions.extend((job.id, index, job.load_class, source, target)
                        for index, (source, target) in enumerate(zip(positions, positions[1:])))
    custody = []
    costs = []
    for job, index, load, origins, destinations in missions:
        carriers = eligible[load]
        fastest = max(carrier.profile.speed for carrier in carriers)
        loaded = min(travel_ticks(docks[a], docks[b], fastest, unit) for a in origins for b in destinations)
        custody.append(loaded + 2 * dwell)
        current = []
        for vehicle in instance.vehicles:
            approach = min(travel_ticks(vehicle.initial_position, docks[b], vehicle.profile.speed, unit)
                           for b in origins)
            current.append(ticks(vehicle.availability, unit) + approach if vehicle in carriers else None)
        for pj, pi, pload, _, preceding_docks in missions:
            compatible = [carrier.profile.speed for carrier in carriers if pload in carrier.compatible_load_classes]
            if (pj == job and pi >= index) or not compatible:
                current.append(None)
            else:
                speed = max(compatible)
                current.append(min(travel_ticks(docks[a], docks[b], speed, unit)
                                   for a in preceding_docks for b in origins))
        costs.append(current)
    primal, columns, u, v = minimum_assignment(costs)
    total = sum(custody) + primal
    n = len(instance.vehicles)
    return {
        "mission_rows": [[job, index] for job, index, _, _, _ in missions],
        "initial_predecessor_vehicle_ids": [vehicle.id for vehicle in instance.vehicles],
        "mission_predecessor_columns_follow_initial_columns": True,
        "cost_matrix": costs, "custody_minima": custody, "custody_sum": sum(custody),
        "matching_cost": primal, "matching_columns": columns, "dual_row": u, "dual_column": v,
        "total_fleet_work_floor": total, "fleet_size": n, "makespan_floor": (total + n - 1) // n,
    }
