"""Re-solve archived C1 models with their exact original settings and ledger."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import ortools
from ortools.sat.python import cp_model

from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    record = json.loads((args.archive / 'result.json').read_text())
    saved = (args.archive / 'model.pb').read_bytes()
    model = cp_model.CpModel()
    model.proto.ParseFromString(saved)
    expected = record['lower_bound_ticks']
    if (sha256(saved).hexdigest() != record['model_sha256'] or model.validate()
            or ortools.__version__ != record['ortools_version']):
        raise ValueError('C1 model provenance or OR-Tools version mismatch')
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = record['workers']
    solver.parameters.random_seed = record['seed']
    solver.parameters.max_time_in_seconds = record['requested_seconds']
    history = []
    started = perf_counter()
    solver.best_bound_callback = lambda value: history.append([perf_counter() - started, value])
    outcome = budgeted_solve(solver, model, root=Path.cwd())
    status = solver.status_name(outcome.status)
    args.output.mkdir(parents=True, exist_ok=False)
    response = solver.response_proto.SerializeToString(deterministic=True) if outcome.invoked else b''
    (args.output / 'response.pb').write_bytes(response)
    reproduced = (status == 'OPTIMAL' and solver.objective_value == solver.best_objective_bound == expected)
    atomic_json(args.output / 'result.json', dict(
        model_sha256=record['model_sha256'], archive=str(args.archive),
        response_sha256=sha256(response).hexdigest(), status=status, reproduced=reproduced,
        scope=record['scope'], original_instance=record['instance_hash'],
        relaxation_optimum=solver.objective_value if status in {'FEASIBLE', 'OPTIMAL'} else None,
        bound=solver.best_objective_bound if outcome.invoked else None,
        solver_seconds=solver.wall_time if outcome.invoked else 0,
        workers=record['workers'], seed=record['seed'],
        ortools_version=ortools.__version__, history=history,
    ))
    return 0 if reproduced else 4


if __name__ == '__main__':
    raise SystemExit(main())
