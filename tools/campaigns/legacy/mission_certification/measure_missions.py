"""Reconstruct mission ownership and witnesses from validated replay evidence."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import validate_bundle


def overlap(left_start, left_end, right_start, right_end):
    return max(left_start, right_start), min(left_end, right_end)


def analyse(bundle):
    if not bundle["report"]["executable"]:
        raise ValueError("mission activity metrics require an executable bundle")
    validate_bundle(bundle)
    rows = [event["action"] for event in bundle["trace"]["events"] if event["type"] == "END"]
    makespan = max((row["end"] for row in rows if row["type"] == "D_sink"), default=0)
    missions = defaultdict(dict)
    production = {}
    for action in rows:
        if action.get("mission_id") is not None:
            kind = action["type"]
            phase = "pickup" if kind in {"C_source", "C"} else "dropoff" if kind in {"D", "D_sink"} else "move"
            if kind in {"C_source", "C", "D", "D_sink", "MOVE"}:
                mission = missions[action["mission_id"]]
                assert phase not in mission
                mission[phase] = action
        if action["type"] == "PROCESS":
            production[action["job_id"], action["operation_id"]] = action
    segments = bundle["trajectories"]["segments"]
    trajectories = defaultdict(list)
    moving_by_vehicle = defaultdict(list)
    changes = defaultdict(int)
    activity = defaultdict(float)
    for segment in segments:
        trajectories[segment["vehicle_id"]].append(segment)
        kind = segment["type"]
        if kind in {"MOVE", "EMPTY_MOVE", "TURN"}:
            start, end = segment["start"], segment["end"]
            moving_by_vehicle[segment["vehicle_id"]].append(segment)
            group = "loaded" if segment["loaded"] else "empty"
            activity[kind, group] += end - start
            if start < makespan:
                changes[start] += 1
                changes[min(end, makespan)] -= 1
    largest, concurrent, active, previous = 0, 0, 0, 0
    for instant, delta in sorted(changes.items()):
        if active >= 2:
            concurrent += instant - previous
        active += delta
        largest = max(largest, active)
        previous = instant
    by_dropoff = {}
    by_pickup = {}
    for mission in missions.values():
        assert set(mission) == {"pickup", "move", "dropoff"}
        pickup, dropoff = mission["pickup"], mission["dropoff"]
        assert pickup["vehicle_id"] == mission["move"]["vehicle_id"] == dropoff["vehicle_id"]
        if dropoff["type"] == "D":
            by_dropoff[dropoff["job_id"], dropoff["operation_id"]] = mission
        if pickup["type"] == "C":
            by_pickup[pickup["job_id"], pickup["operation_id"]] = mission
    handoffs, interleavings, waits = [], [], []
    for key, processing in production.items():
        incoming, outgoing = by_dropoff[key], by_pickup[key]
        dropped, picked = incoming["dropoff"], outgoing["pickup"]
        vehicle = dropped["vehicle_id"]
        base = {"job": key[0], "operation": key[1], "dropoff": dropped, "process": processing, "pickup": picked}
        if vehicle != picked["vehicle_id"]:
            handoffs.append(base)
        for segment in trajectories[vehicle]:
            if segment["type"] == "WAIT":
                start, end = overlap(segment["start"], segment["end"], processing["start"], processing["end"])
                if end > start:
                    waits.append(dict(job=key[0], operation=key[1], vehicle=vehicle, start=start, end=end,
                                      position=segment["start_position"], loaded=segment["loaded"]))
        for mission in missions.values():
            start_other, end_other = mission["pickup"], mission["dropoff"]
            if (start_other["job_id"] == key[0] or start_other["vehicle_id"] != vehicle
                    or start_other["start"] < dropped["end"] or end_other["end"] > picked["start"]):
                continue
            translated = []
            for segment in moving_by_vehicle[vehicle]:
                if segment["type"] == "MOVE" and segment["action_id"] == mission["move"]["id"]:
                    start, end = overlap(segment["start"], segment["end"], processing["start"], processing["end"])
                    if end > start:
                        translated.append(dict(start=start, end=end, segment=segment))
            if translated:
                interleavings.append(dict(**base, vehicle=vehicle, intervening=mission, overlap=translated,
                                          same_vehicle_recovers_piece=vehicle == picked["vehicle_id"]))
    return dict(makespan=makespan, horizon=bundle["trajectories"]["horizon"],
                motion_ticks={f"{kind}:{group}": length for (kind, group), length in sorted(activity.items())},
                movement=sum(activity.values()), maximum_vehicles_moving=largest, duration_multiple_vehicles=concurrent,
                interleavings=interleavings, handoffs=handoffs, wait_during_processing=waits,
                executable=bundle["report"]["executable"], plan_hash=bundle["report"]["plan_hash"],
                trace_hash=bundle["report"]["trace_hash"], instance_hash=bundle["report"]["instance_hash"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.bundle.read_bytes()
    value = analyse(json.loads(raw))
    value["bundle_sha256"] = sha256(raw).hexdigest()
    atomic_json(args.out, value)
    print(json.dumps({key: len(item) if isinstance(item, list) else item for key, item in value.items()}))


if __name__ == "__main__":
    main()
