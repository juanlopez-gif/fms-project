"""Predeclare a three-layout Cell comparison with the same operational budget in both profiles."""

import argparse
from hashlib import sha256
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.layout.candidates import apply_candidate
from fms.layout.config import LayoutConfig
from fms.orchestration.state import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    instance = load_instance(args.instance)
    machine = next(row for row in instance.machines if row.id == "M1")
    x, y = machine.position
    candidates = [
        {"id": name, "machine_positions": {machine.id: [x + delta, y]}}
        for name, delta in (("original", 0.0), ("toward_source", -0.5), ("toward_sink", 0.5))
    ]
    identity = {entry["id"]: apply_candidate(instance, entry).content_hash() for entry in candidates}
    config = dict(schema_version="1", scenarios=[dict(id="cell_design", instance=str(args.instance.resolve()))],
                  design_scenario_ids=["cell_design"], evaluation_scenario_ids=[], candidates=candidates,
                  search=dict(method="enumeration", max_evaluations=len(candidates), seed=0, start_candidate_id="original"))
    args.out.mkdir(parents=True, exist_ok=False)
    outputs = {}
    for label, profile in (("parallel", "spatial-parallel"), ("missions", "spatial-missions")):
        experiment = LayoutConfig.model_validate(dict(**config, evaluator=dict(profile=profile, routing_seconds=90.0,
                                            solver_seconds=5.0, max_iterations=12, workers=1, seed=0)))
        path = args.out / f"{label}.json"
        atomic_json(path, experiment.model_dump())
        outputs[label] = sha256(path.read_bytes()).hexdigest()
    atomic_json(args.out / "manifest.json", dict(finite_candidates=identity, configurations=outputs,
                                                source_sha256=sha256(args.instance.read_bytes()).hexdigest()))


if __name__ == "__main__":
    main()
