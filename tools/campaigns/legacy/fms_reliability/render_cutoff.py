"""Export an authenticated cutoff plan using the project's normal visualizer."""

import argparse
import json
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.spatial import export_spatial

from check_comparisons import check


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('benchmark', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    verified = check(args.benchmark)
    assert verified['cutoff']
    instance = load_instance(args.benchmark/'instance.json')
    plan = json.loads(Path(verified['plan']).read_text())
    bundle = dict(instance=instance.model_dump(mode='json'),
                  **verify_bundle(instance, plan, code_snapshot=verified['source_snapshot']))
    args.out.mkdir(parents=True, exist_ok=False)
    atomic_json(args.out/'bundle.json', bundle)
    atomic_json(args.out/'score.json', verified)
    export_spatial(instance, bundle['trajectories'], bundle['trace'], bundle['report'], args.out)
