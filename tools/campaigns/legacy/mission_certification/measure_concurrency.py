"""Measure independent half-open activity windows from an executable FMS bundle."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import validate_bundle


def activities(bundle):
    actions = [event["action"] for event in bundle["trace"]["events"] if event["type"] == "END"]
    makespan = max((action["end"] for action in actions if action["type"] == "D_sink"), default=0)
    streams = defaultdict(list)
    for index, segment in enumerate(bundle["trajectories"]["segments"]):
        kind = segment["type"]
        if kind not in {"MOVE", "EMPTY_MOVE", "TURN"} or segment["end"] <= segment["start"]:
            continue
        if kind != "TURN" and segment["start_position"] == segment["end_position"]:
            continue
        category = "turning" if kind == "TURN" else "translating"
        row = dict(start=segment["start"], end=segment["end"], resource=segment["vehicle_id"],
                   job=segment["job_id"], action=segment["action_id"], segment=index, loaded=segment["loaded"])
        streams[category].append(row)
    for action in actions:
        kind = action["type"]
        if kind == "PROCESS":
            labels = (("processing", "machine"),)
        elif kind in {"C", "C_source", "D", "D_sink", "L", "U"}:
            vehicle_operation = (("loading", "vehicle"),) if kind in {"C", "C_source"} else (
                (("unloading", "vehicle"),) if kind in {"D", "D_sink"} else ()
            )
            labels = (("handling", "arm"), *vehicle_operation)
        else:
            continue
        for category, resource_kind in labels:
            for resource in action["resources"]:
                if resource["kind"] == resource_kind and action["start"] < action["end"]:
                    streams[category].append(dict(start=action["start"], end=action["end"], resource=resource["id"],
                                                 job=action["job_id"], action=action["id"]))
    return makespan, streams


def summarize(streams, end):
    categories = ("translating", "turning", "loading", "unloading", "processing", "handling")
    timestamps = {0, end}
    for rows in streams.values():
        timestamps.update(value for row in rows for value in (row["start"], row["end"]) if 0 < value < end)
    summary = {name: dict(maximum=0, ticks_with_at_least_two=0.0, first_maximum=None) for name in
               (*categories, "active_vehicles", "active_pieces")}
    overlap = {name: dict(ticks=0.0, first=None) for name in
               ("process_and_transport", "process_and_handling", "two_in_each_category")}
    triple_intervals = []
    bands = sorted(timestamps)
    for start, stop in zip(bands, bands[1:]):
        active = {name: [row for row in streams[name] if row["start"] <= start < row["end"]] for name in categories}
        distinct = {name: {row["resource"] for row in rows} for name, rows in active.items()}
        distinct["active_vehicles"] = set().union(*(distinct[name] for name in categories[:4]))
        # A transfer appears as arm handling and vehicle loading. Sets prevent
        # duplicate piece or resource counts in the combined measures.
        distinct["active_pieces"] = {row["job"] for rows in active.values() for row in rows if row["job"] is not None}
        for name, keys in distinct.items():
            metric = summary[name]
            if len(keys) >= 2:
                metric["ticks_with_at_least_two"] += stop-start
            if len(keys) > metric["maximum"]:
                evidence = active[name] if name in active else active
                metric.update(maximum=len(keys), first_maximum=dict(start=start, end=stop, ids=sorted(keys), actions=evidence))
        conditions = {
            "process_and_transport": bool(active["processing"] and active["translating"]),
            "process_and_handling": bool(active["processing"] and active["handling"]),
            "two_in_each_category": all(len(distinct[name]) >= 2 for name in ("translating", "processing", "handling")),
        }
        for name, enabled in conditions.items():
            if enabled:
                metric = overlap[name]
                metric["ticks"] += stop-start
                evidence = dict(start=start, end=stop, actions=active)
                if metric["first"] is None:
                    metric["first"] = evidence
                if name == "two_in_each_category":
                    triple_intervals.append(evidence)
    for metric in summary.values():
        metric["fraction_with_at_least_two"] = metric["ticks_with_at_least_two"] / end if end else None
    for metric in overlap.values():
        metric["fraction"] = metric["ticks"] / end if end else None
    return dict(window=[0, end], intervals_are_half_open=True, category=summary, overlaps=overlap,
                triple_intervals=triple_intervals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.bundle.read_bytes()
    bundle = json.loads(raw)
    validate_bundle(bundle)
    report = bundle["report"]
    if not report["executable"]:
        parser.error("activity evidence requires a verified executable replay")
    makespan, streams = activities(bundle)
    result = summarize(streams, makespan)
    result.update(bundle_sha256=sha256(raw).hexdigest(), plan_hash=report["plan_hash"], trace_hash=report["trace_hash"],
                  spatially_validated=True, time_unit=bundle["instance"]["time_unit"],
                  denominator="production window through last complete delivery")
    atomic_json(args.out, result)
    print(json.dumps({category: metric["maximum"] for category, metric in result["category"].items()}))


if __name__ == "__main__":
    main()
