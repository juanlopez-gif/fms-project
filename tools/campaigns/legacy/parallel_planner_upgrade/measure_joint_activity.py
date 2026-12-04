"""Find intervals with at least two active resources in each of three categories."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from fms.simulation.spacetime_replay import validate_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = args.bundle.read_bytes()
    bundle = json.loads(data)
    validate_bundle(bundle)
    actions = [event["action"] for event in bundle["trace"]["events"] if event["type"] == "END"]
    makespan = max(row["end"] for row in actions if row["type"] == "D_sink")
    categories = {"translation": [], "processing": [], "handling": []}
    for index, segment in enumerate(bundle["trajectories"]["segments"]):
        if (segment["type"] in {"MOVE", "EMPTY_MOVE"}
                and segment["start_position"] != segment["end_position"]):
            categories["translation"].append(dict(start=segment["start"], end=segment["end"],
                resource=segment["vehicle_id"], job=segment["job_id"], action=segment["action_id"],
                segment_index=index, loaded=segment["loaded"]))
    for row in actions:
        if row["type"] == "PROCESS":
            category, kind = "processing", "machine"
        elif row["type"] in {"C", "C_source", "D", "D_sink", "L", "U"}:
            category, kind = "handling", "arm"
        else:
            continue
        for resource in row["resources"]:
            if resource["kind"] == kind:
                categories[category].append(dict(start=row["start"], end=row["end"],
                    resource=resource["id"], job=row["job_id"], action=row["id"]))
    ticks = {0, makespan}
    for rows in categories.values():
        ticks.update(tick for row in rows for tick in (row["start"], row["end"]) if 0 < tick < makespan)
    ticks = sorted(ticks)
    intervals = []
    for start, end in zip(ticks, ticks[1:]):
        active = {kind: [row for row in rows if row["start"] <= start < row["end"]]
                  for kind, rows in categories.items()}
        if all(len({row["resource"] for row in rows}) >= 2 for rows in active.values()):
            intervals.append(dict(start=start, end=end, **active))
    result = {"bundle_sha256": sha256(data).hexdigest(), "bundle": str(args.bundle),
              "plan_hash": bundle["report"]["plan_hash"], "trace_hash": bundle["report"]["trace_hash"],
              "spatiotemporally_validated": bundle["report"]["executable"], "makespan": makespan,
              "intervals": intervals, "duration_ticks": sum(row["end"]-row["start"] for row in intervals)}
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"intervals": [[row["start"], row["end"]] for row in intervals]}))


if __name__ == "__main__":
    main()
