"""Join a precommitted campaign estimator with the authenticated attempt receipts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from fms.orchestration.state import atomic_json


def read(path):
    return json.loads(path.read_text())


def lexicographic_winner(delta):
    if delta is None:
        return None
    return "missions" if delta < [0, 0] else "parallel" if delta > [0, 0] else "tie"


def comparison(path, prefix, receipts):
    manifest_path = path / "inputs/manifest.json"
    manifest = read(manifest_path)
    policy = manifest["policy"]
    rows = {}
    for name, item in sorted(manifest["inputs"].items()):
        cases = {}
        for profile in policy["profiles"]:
            label = f"{name}_{profile}"
            file = receipts / f"{prefix}_{label}.json"
            receipt = read(file)
            assert receipt["snapshot"] == manifest["snapshot"]
            candidate = path / label / "result.json"
            row = dict(receipt=receipt["id"], receipt_sha256=sha256(file.read_bytes()).hexdigest(),
                       status="SUPERVISOR_TIMEOUT" if receipt["exit_code"] == 124 else "NO_RECORDED_RESULT",
                       executable=False, supervisor_exit_code=receipt["exit_code"],
                       external_runtime=receipt["runtime"], solver=receipt["solver_usage"])
            if candidate.is_file():
                raw = candidate.read_bytes()
                result = json.loads(raw)
                assert result["source_snapshot"] == manifest["snapshot"]
                assert result["input_sha256"] == item["instance_sha256"] and result["instance_hash"] == item["instance_hash"]
                assert result["requested_wall_seconds"] == policy["planning_seconds_per_attempt"]
                assert result["maximum_iterations"] == policy["max_iterations"] and result["profile"] == profile
                row.update(result, result_sha256=sha256(raw).hexdigest())
            progress_path = path / label / "progress.json"
            if progress_path.is_file():
                progress_bytes = progress_path.read_bytes()
                valid = [event for event in json.loads(progress_bytes)
                         if event["elapsed_seconds"] <= policy["planning_seconds_per_attempt"]]
                row.update(progress_sha256=sha256(progress_bytes).hexdigest(),
                           recorded_incumbent_at_strict_cutoff=valid[-1] if valid else None)
            cases[profile] = row
        parallel, missions = (cases[profile] for profile in ("parallel", "missions"))
        paired = parallel["executable"] and missions["executable"]
        delta = [missions[key] - parallel[key] for key in ("objective", "movement")] if paired else None
        cut_left, cut_right = (case.get("recorded_incumbent_at_strict_cutoff") for case in (parallel, missions))
        strict_delta = [cut_right[key] - cut_left[key] for key in ("objective", "movement")] if cut_left and cut_right else None
        rows[name] = dict(instance=item, profiles=cases, comparable=paired, missions_minus_parallel=delta,
                          winner=lexicographic_winner(delta), missions_minus_parallel_at_strict_cutoff=strict_delta,
                          winner_at_strict_cutoff=lexicographic_winner(strict_delta))
    paired = [row for row in rows.values() if row["comparable"]]
    report = dict(snapshot=manifest["snapshot"], policy_sha256=manifest["policy_sha256"],
                  manifest_sha256=sha256(manifest_path.read_bytes()).hexdigest(), complete_pairs=len(rows),
                  executable_pairs=len(paired), winners={name: sum(row["winner"] == name for row in paired)
                                                         for name in ("missions", "parallel", "tie")},
                  winners_at_strict_cutoff={name: sum(row["winner_at_strict_cutoff"] == name for row in rows.values())
                                            for name in ("missions", "parallel", "tie")},
                  median_makespan_delta=median(row["missions_minus_parallel"][0] for row in paired) if paired else None,
                  trials=rows)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = comparison(args.campaign, args.prefix, args.receipts)
    atomic_json(args.out, result)
    print(json.dumps({key: value for key, value in result.items() if key != "trials"}))


if __name__ == "__main__":
    main()
