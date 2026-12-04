"""Declare the five fixed layouts before their operational comparison."""

import argparse
from copy import deepcopy
from pathlib import Path

import yaml

from fms.layout.config import LayoutConfig
from fms.orchestration.state import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    inputs = yaml.safe_load(args.template.read_text())
    center = next(candidate for candidate in inputs["candidates"] if candidate["id"] == "center")
    for name, location in (("center_left", 2.75), ("center_right", 3.25)):
        candidate = deepcopy(center)
        candidate["id"] = name
        candidate["machine_positions"]["M0"][0] = location
        candidate["arm_positions"]["R0"][0] = location
        inputs["candidates"].append(candidate)
    inputs["search"]["max_evaluations"] = len(inputs["candidates"])
    args.out.mkdir(parents=True, exist_ok=False)
    for name, profile in (("joint", "spatial-reference"), ("parallel", "spatial-parallel"),
                          ("missions", "spatial-missions")):
        inputs["evaluator"].update(profile=profile, routing_seconds=12.0, solver_seconds=5.0, max_iterations=6)
        experiment = LayoutConfig.model_validate(inputs)
        atomic_json(args.out / f"{name}.json", experiment.model_dump())
    print("Five layouts, one design scenario, two later evaluation scenarios")


if __name__ == "__main__":
    main()
