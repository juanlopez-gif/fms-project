"""Drive portfolio recovery with the real archived OR-Tools failure."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import ortools
from ortools.sat.python import cp_model

from fms.domain.schemas import Instance
from fms.orchestration.solver_budget import budgeted_solve, inherited_paths, summary
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_missions, portfolio
from fms.simulation.spacetime_replay import verify_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reproducer', type=Path)
    parser.add_argument('incumbent_bundle', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    capture = json.loads((args.reproducer/'capture.json').read_text())
    body, parameters = [(args.reproducer/name).read_bytes() for name in ('model.pb', 'parameters.pb')]
    assert sha256(body).hexdigest() == capture['model_sha256']
    assert sha256(parameters).hexdigest() == capture['parameters_sha256']
    assert ortools.__version__ == capture['OR_tools']
    seed = json.loads(args.incumbent_bundle.read_text())
    instance = Instance.model_validate(seed['instance'])
    start = seed['plan']
    assert verify_bundle(instance, start)['report']['executable']
    args.out.mkdir(parents=True)
    calls = []

    def fail(instance, **inputs):
        model = cp_model.CpModel()
        model.proto.ParseFromString(body)
        assert not model.validate()
        solver = cp_model.CpSolver()
        solver.parameters.ParseFromString(parameters)
        calls.append({'incumbent': inputs.get('warm_start') is not None,
                      'solver_allowance': solver.parameters.max_time_in_seconds})
        budgeted_solve(solver, model, root=inputs['root'])
        raise AssertionError('the archived library failure did not reproduce')

    ledger = Path(inherited_paths()[0])
    before = summary(ledger)
    with patch.object(parallel_missions, 'solve', fail):
        retained = portfolio.solve(instance, root=Path.cwd(), max_seconds=20, max_iterations=1, warm_start=start,
                                   on_incumbent=lambda plan: atomic_json(args.out/'incumbent.json', plan.model_dump()))
    assert len(calls) == 1 and retained.status == 'FEASIBLE'
    assert (retained.objective, retained.movement_objective) <= (start['objective'], start['movement_objective'])
    assert verify_bundle(instance, retained)['report']['executable']
    assert not retained.lexicographic_optimal
    checkpoint = json.loads((args.out/'incumbent.json').read_text())
    resumed = portfolio.solve(instance, root=Path.cwd(), max_seconds=0, warm_start=checkpoint)
    assert resumed.actions == retained.actions and resumed.trajectories == retained.trajectories
    with patch.object(parallel, 'solve', fail), patch.object(parallel_missions, 'solve', fail):
        cold = portfolio.solve(instance, root=Path.cwd(), max_seconds=20, max_iterations=1)
    assert len(calls) == 3
    assert cold.status == 'UNKNOWN' and cold.metadata['stop_reason'] == 'SOLVER_FAILURE'
    assert not cold.actions and not cold.trajectories and cold.objective is None
    faults = lambda plan: [row for row in plan.metadata['search_attempts'] if row.get('status') == 'SOLVER_FAILURE']
    assert len(faults(retained)) == 1 and len(faults(cold)) == 2
    after = summary(ledger)
    assert after['reserved_seconds'] > before['reserved_seconds']
    atomic_json(args.out/'result.json', dict(model_sha256=capture['model_sha256'], solver_version=ortools.__version__,
                calls=calls, warm_score=[retained.objective, retained.movement_objective], warm_failures=faults(retained),
                cold_failures=faults(cold), cold_status=cold.status, resumed_replayed=verify_bundle(instance, resumed)['report']['executable'],
                conservative_reservation_delta=after['reserved_seconds']-before['reserved_seconds'],
                source_snapshot=retained.code_snapshot))


if __name__ == '__main__':
    main()
