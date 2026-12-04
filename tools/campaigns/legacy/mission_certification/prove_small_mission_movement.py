"""Certify movement at a proven makespan in the stated finite holonomic graph."""

import argparse
from functools import cache
from hashlib import sha256
from heapq import heappop, heappush
import json
from pathlib import Path

from fms.domain.units import travel_ticks
from fms.orchestration.state import atomic_json
from fms.routing.geometry import point_segment_distance
from fms.routing.graph import build_graph
from fms.routing.mission_bounds import exact_mission_witness
from fms.simulation.spacetime_replay import validate_bundle

from prove_small_mission_makespan import enumerate_bounds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    content = args.bundle.read_bytes()
    bundle = json.loads(content)
    instance = validate_bundle(bundle)
    witness = exact_mission_witness(instance, bundle["plan"])
    assert witness["valid"] and bundle["report"]["executable"]
    chosen = {job.id: job.operations[0].alternatives[0].machine_id for job in instance.jobs}
    machine_dock = {machine.id: machine.dock for machine in instance.machines}
    fleet = {vehicle.id: vehicle for vehicle in instance.vehicles}
    assert all(vehicle.profile.motion == "holonomic" for vehicle in fleet.values())
    graphs = {vid: build_graph(instance, vehicle) for vid, vehicle in fleet.items()}
    assert all(graph["status"] == "OK" for graph in graphs.values())
    unit = instance.time_unit.seconds_per_tick
    immobile = {vid for vid, vehicle in fleet.items() if not any(
        job.load_class in vehicle.compatible_load_classes for job in instance.jobs
    )}

    def static_conflict(vid, a, b):
        own = fleet[vid].profile
        tolerance = max(1e-8, instance.spatial_config.tolerance)
        for other in immobile - {vid}:
            obstacle = fleet[other]
            threshold = own.radius + own.margin + obstacle.profile.radius + obstacle.profile.margin + tolerance
            if point_segment_distance(obstacle.initial_position, a, b) <= threshold:
                return True
        return False

    def duration(vid, a, b):
        nodes = graphs[vid]["nodes"]
        return max(1, travel_ticks(nodes[a]["position"], nodes[b]["position"], fleet[vid].profile.speed, unit))

    @cache
    def cost(vid, origin, destination):
        graph = graphs[vid]
        source, target = (graph["endpoints"][key] for key in (origin, destination))
        best = {source: 0}
        queue = [(0, source)]
        while queue:
            elapsed, point = heappop(queue)
            if elapsed != best[point]:
                continue
            if point == target:
                return elapsed
            for successor in graph["edges"][point]:
                if static_conflict(vid, graph["nodes"][point]["position"], graph["nodes"][successor]["position"]):
                    continue
                value = elapsed + duration(vid, point, successor)
                if successor not in best or value < best[successor]:
                    best[successor] = value
                    heappush(queue, (value, successor))
        return None

    graph_errors = []
    for index, segment in enumerate(bundle["trajectories"]["segments"]):
        vid, kind = segment["vehicle_id"], segment["type"]
        graph = graphs[vid]
        origin, destination = tuple(segment["start_position"]), tuple(segment["end_position"])
        nodes = [name for name, value in graph["nodes"].items() if tuple(value["position"]) == origin]
        length = segment["end"] - segment["start"]
        if kind in {"MOVE", "EMPTY_MOVE"}:
            compatible = any(tuple(graph["nodes"][next_]["position"]) == destination and duration(vid, n, next_) == length
                             for n in nodes for next_ in graph["edges"][n])
        else:
            compatible = (kind in {"WAIT", "SERVICE"} and origin == destination
                          and any(graph["nodes"][n]["can_wait"] for n in nodes))
        if vid in immobile and (origin != tuple(fleet[vid].initial_position) or kind != "WAIT"):
            compatible = False
        if not compatible or any(value != int(value) for value in (segment["start"], segment["end"])):
            graph_errors.append(index)

    primary = enumerate_bounds(instance, route_floor=cost)
    objective = bundle["plan"]["objective"]
    movement = bundle["plan"]["movement_objective"]
    patterns = []
    for row in primary["patterns"]:
        lower = row["lower_bound_ticks"]
        if lower is None or lower > objective:
            continue
        route_costs = []
        for vid, itinerary in row["itineraries"].items():
            location = f"initial:{vid}"
            for job, phase in itinerary:
                dock = machine_dock[chosen[job]]
                if phase == 0:
                    pickup, dropoff = 'dock:' + instance.layout.source_dock_id, 'dock:' + dock
                else:
                    pickup, dropoff = 'dock:' + dock, 'dock:' + instance.layout.sink_dock_id
                route_costs.extend([cost(vid, location, pickup), cost(vid, pickup, dropoff)])
                location = dropoff
            if itinerary and fleet[vid].terminal_parking_id:
                route_costs.append(cost(vid, location, 'parking:' + fleet[vid].terminal_parking_id))
        if None not in route_costs:
            patterns.append(dict(itineraries=row["itineraries"], primary_lower_ticks=lower,
                                 per_leg_motion_lower_ticks=route_costs, movement_lower_ticks=sum(route_costs)))
    floor = min((row['movement_lower_ticks'] for row in patterns), default=None)
    primary_certified = not graph_errors and primary["lower_bound_ticks"] == objective
    result = dict(scope="finite holonomic joint graph with integer edges and stationary idle vehicles",
                  omitted_in_lower_bound=["moving traffic", "intermediate buffers and arm contention"],
                  blocked_by_incompatible_idle_vehicles=sorted(immobile),
                  source_bundle_sha256=sha256(content).hexdigest(), instance_hash=instance.content_hash(),
                  graph_keys={vid: graph["cache_key"] for vid, graph in graphs.items()},
                  nonmember_segments=graph_errors, primary_lower_ticks=primary["lower_bound_ticks"],
                  incumbent=[objective, movement], primary_certified=primary_certified,
                  movement_lower_at_incumbent_makespan=floor,
                  lexicographic_optimum_proven=primary_certified and floor == movement, patterns=patterns)
    atomic_json(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k != "patterns"}))


if __name__ == "__main__":
    main()
