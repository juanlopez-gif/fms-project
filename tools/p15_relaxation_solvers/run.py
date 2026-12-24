#!/usr/bin/env python3
"""P15-T08: solve the assignment form of the T07 load relaxations with CP-SAT, SCIP and HiGHS.

Usage (from the tree root, with PYTHONPATH=src):

    PYTHONPATH=src python tools/p15_relaxation_solvers/run.py \
        --protocol experiments/p15_relaxation_solvers.yaml --out results/p15_relaxation_solvers/runs.jsonl \
        [--budgets 30,300,1800] [--seeds 0,1,2]

One JSONL row per (instance_path, family, solver, budget_wall_seconds, seed). Resumable: keys already present
in --out are not run again; new rows are appended (one line each, flushed). Solver messages never go to
--out. OPTIMAL is the optimum of the RELAXATION, not of the FMS (INV-011); ``certified`` is true only when
the value is OPTIMAL and equal to the T07 bound of the family (then ``fms verify-bound`` covers it).
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

KEY = ("instance_path", "family", "solver", "budget_wall_seconds", "seed")


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_commit(root):
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def load_protocol(path):
    import yaml
    protocol = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(protocol, dict):
        raise ValueError("protocol is not a mapping")
    for key in ("instances", "families", "solvers", "budgets", "seeds", "threads", "processes"):
        if key not in protocol:
            raise ValueError(f"protocol lacks {key}")
    if protocol["threads"] != 1 or protocol["processes"] != 1:
        raise ValueError("this runner only supports threads: 1 and processes: 1")
    return protocol


def _split(text, cast):
    return None if text is None else [cast(x) for x in text.split(",") if x.strip()]


def read_keys(out):
    keys = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                keys.add(tuple(row[k] for k in KEY))
    return keys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/p15_relaxation_solvers/run.py",
                                     description=__doc__.split("\n\n")[0])
    parser.add_argument("--protocol", type=Path, required=True, help="frozen protocol YAML")
    parser.add_argument("--out", type=Path, required=True, help="output JSONL (resumable)")
    parser.add_argument("--budgets", help="comma-separated subset of the protocol budgets (seconds)")
    parser.add_argument("--seeds", help="comma-separated subset of the protocol seeds")
    args = parser.parse_args(argv)

    from fms.domain.schemas import load_instance
    from fms.routing.certified_bounds import BoundUnavailable, certificate
    from fms.routing.relaxation_assignment import solve_family
    import ortools

    root = Path.cwd()
    protocol = load_protocol(args.protocol)
    budgets = _split(args.budgets, int) or [int(b) for b in protocol["budgets"]]
    seeds = _split(args.seeds, int) or [int(s) for s in protocol["seeds"]]
    for b in budgets:
        if b not in protocol["budgets"]:
            raise SystemExit(f"budget {b} is not in the protocol")
    for s in seeds:
        if s not in protocol["seeds"]:
            raise SystemExit(f"seed {s} is not in the protocol")

    provenance = dict(commit=git_commit(root), ortools_version=ortools.__version__,
                      lock_sha256=sha256_file(root / "requirements.lock"))
    instances = []
    for entry in protocol["instances"]:
        instance = load_instance(root / entry["path"])
        chash = instance.content_hash()
        if chash != entry["content_hash"]:
            raise SystemExit(f"content_hash mismatch for {entry['path']}: {chash}")
        try:
            lbs = {b["name"]: b["lower_bound_ticks"] for b in certificate(instance)["bounds"]}
        except BoundUnavailable:
            lbs = None
        instances.append((entry["path"], chash, instance, lbs))

    done = read_keys(args.out)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    executed = 0
    with open(args.out, "a", encoding="utf-8") as sink:
        for budget in budgets:
            for path, chash, instance, lbs in instances:
                for family in protocol["families"]:
                    for solver in protocol["solvers"]:
                        for seed in seeds:
                            key = (path, family, solver, budget, seed)
                            if key in done:
                                continue
                            result = solve_family(instance, family, solver, budget, seed)
                            t07 = None if lbs is None else lbs[family]
                            status = result["status"]
                            row = dict(
                                instance_path=path, instance_content_hash=chash, family=family, solver=solver,
                                budget_wall_seconds=budget, seed=seed, seed_applied=result["seed_applied"],
                                threads=1, status=status, objective_ticks=result["objective_ticks"],
                                best_bound_ticks=result["best_bound_ticks"], t07_family_bound_ticks=t07,
                                certified=bool(status == "OPTIMAL" and t07 is not None
                                               and result["objective_ticks"] == t07),
                                items=result["items"], wall_seconds=round(result["wall_seconds"], 6),
                                **provenance)
                            sink.write(json.dumps(row, sort_keys=True) + "\n")
                            sink.flush()
                            done.add(key)
                            executed += 1
                            print(f"{path} {family} {solver} b={budget} s={seed} {status} "
                                  f"obj={row['objective_ticks']} t07={t07}", file=sys.stderr, flush=True)
    print(f"executed {executed} rows into {args.out}", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
