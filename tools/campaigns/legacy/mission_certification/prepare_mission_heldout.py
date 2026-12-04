"""Materialize paired inputs from the precommitted mission evaluation policy."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json


def index(size, *fields):
    key = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return sha256(key).digest()[0] % size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fallback", action="store_true")
    args = parser.parse_args()
    tree = Path.cwd()
    assert snapshot(tree) == args.snapshot, "sealed candidate differs from checkout"
    policy_data = args.policy.read_bytes()
    policy = json.loads(policy_data)
    offsets = policy["release_offsets_in_ticks"]
    factors = policy["process_multipliers"]
    seeds = policy["fallback_seeds"] if args.fallback else policy["seeds"]
    args.out.mkdir(parents=True, exist_ok=False)
    inputs = {}
    for geometry in policy["geometries"]:
        source = tree / geometry
        base_instance = load_instance(source)
        for seed in seeds:
            raw = base_instance.model_dump()
            name = f"{source.stem}_{seed}"
            raw["instance_id"] += f"-mission-evaluation-{seed}"
            tick = Fraction(str(base_instance.time_unit.seconds_per_tick))
            for job in raw["jobs"]:
                key = (seed, source.stem, job["id"])
                added = offsets[index(len(offsets), *key, "release")]
                job["release"] = float(Fraction(str(job["release"])) + added * tick)
                for operation in job["operations"]:
                    for mode in operation["alternatives"]:
                        factor = factors[index(len(factors), *key, operation["id"], mode["machine_id"])]
                        mode["duration"] = float(Fraction(str(mode["duration"])) * Fraction(*factor))
            raw["solver_config"].update(random_seed=policy["solver_seed"], workers=policy["workers"],
                                        max_time_seconds=policy["solver_seconds_per_call"])
            raw["seeds"]["solver"] = policy["solver_seed"]
            instance = Instance.model_validate(raw)
            path = (args.out / f"{name}.json").resolve()
            atomic_json(path, instance.model_dump())
            inputs[name] = dict(instance_sha256=sha256(path.read_bytes()).hexdigest(),
                                instance_hash=instance.content_hash(), path=str(path), source=geometry,
                                source_sha256=sha256(source.read_bytes()).hexdigest(), transformation_seed=seed)
    atomic_json(args.out / "manifest.json", dict(snapshot=args.snapshot, policy_sha256=sha256(policy_data).hexdigest(),
                                                fallback=args.fallback, inputs=inputs, policy=policy))
    print(json.dumps({name: item["instance_hash"] for name, item in inputs.items()}))


if __name__ == "__main__":
    main()
