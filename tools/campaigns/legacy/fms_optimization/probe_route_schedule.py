"""Exercise the automatic bilateral proposals on an exact physical warm start."""

import argparse
from collections import Counter
import json
from pathlib import Path
from time import monotonic

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, portfolio_routes
from fms.simulation.spacetime_replay import verify_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    bundle = json.loads(args.bundle.read_text())
    instance = Instance.model_validate(bundle['instance'])
    incumbent = SpatialSolution.model_validate(bundle['plan'])
    code = snapshot(Path.cwd())
    history = []
    search = parallel._Search(instance, code, 14, history.append)
    assert search.evaluate(incumbent, 'input_warm_start', {})
    counters = Counter()
    rows = []
    graphs = {}
    job = max((action for action in incumbent.actions if action.type == 'D_sink'),
              key=lambda action: action.end).job_id
    raw = incumbent.model_dump(mode='json')
    for delta in (1, 2, 4, 8, 3, 6):
        if not search.available():
            break
        proposal, moved = portfolio_routes.advance_job(instance, raw, job, delta)
        if proposal is None:
            rows.append(dict(delta=delta, status='CHAIN_FROZEN'))
            continue
        rows.append(dict(delta=delta, links=sorted(moved)))
        search.evaluate(search.to_plan(proposal), 'counterfactual_advance', dict(job=job, delta=delta))
        for row in portfolio_routes.conflict_legs(instance, proposal, moved)[:4]:
            limit = min(search.deadline, monotonic()+0.8)
            for data in portfolio_routes.alternate_leg(instance, proposal, row, limit, graphs, counters):
                geometry = [segment for segment in data['trajectories']
                            if segment['action_id'] == portfolio_routes._link(row)]
                search.evaluate(search.to_plan(data), 'counterfactual_advance_with_bilateral_path',
                                dict(job=job, delta=delta, other_vehicle=row['vehicle_id'], geometry=geometry))
    plan = search.finish('COUNTERFACTUAL_PROBE')
    output = dict(instance=instance.model_dump(), **verify_bundle(instance, plan))
    assert output['report']['executable']
    atomic_json(args.out / 'result.json', dict(objective=[plan.objective, plan.movement_objective],
                     history=history, candidates=rows, exploration=dict(counters), attempts=search.attempts))
    atomic_json(args.out / 'bundle.json', output)


if __name__ == '__main__':
    main()
