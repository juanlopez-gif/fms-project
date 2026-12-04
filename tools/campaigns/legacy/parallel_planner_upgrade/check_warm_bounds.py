"""Apply the frozen cold bounds to each validated continuation of the same instance."""

import argparse
import json
from pathlib import Path

from fms.routing.parallel_bounds import gap_against_validated_exact_plan, gap_against_validated_makespan
from fms.simulation.spacetime_replay import validate_bundle


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    summary = {}
    for name, cold_case in (("cell", "cell_parallel_180"), ("expanded", "expanded_seed31")):
        cold = args.artifacts / "candidate8" / cold_case
        continuation = args.artifacts / "warm_candidate8" / name
        bundle = read(continuation / "bundle.json")
        instance = validate_bundle(bundle)
        plan = bundle["plan"]
        cold_result = read(cold / "result.json")
        warm_result = read(continuation / "result.json")
        assert instance.content_hash() == cold_result["instance_hash"] == warm_result["instance_hash"]
        exact = gap_against_validated_exact_plan(instance, read(cold / "exact_bound.json")["bound"], plan)
        nominal = gap_against_validated_makespan(instance, read(cold / "lower_bound.json"), plan["objective"])
        assert exact["exact_speed_witness"]["valid"]
        summary[name] = {"snapshot": bundle["report"]["code_snapshot"],
                         "plan_hash": bundle["report"]["plan_hash"], "cold_source": str(cold),
                         "makespan": plan["objective"], "movement": plan["movement_objective"],
                         "nominal_certificate": nominal, "exact_translation_certificate": exact}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({name: (result["makespan"], result["movement"]) for name, result in summary.items()}))


if __name__ == "__main__":
    main()
