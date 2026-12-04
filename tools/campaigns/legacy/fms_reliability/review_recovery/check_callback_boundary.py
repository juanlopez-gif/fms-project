"""Reproduce callback exception handling in both portfolio entry paths."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.solver_budget import RecoverableSolverError, budgeted_solve, recoverable_solver_errors
from fms.routing import portfolio


ROOT = Path.cwd()
RELIABILITY = ROOT.parent
SIGNATURE = 'absl::container_internal::raw_hash_map<>::at'
BUNDLE = RELIABILITY.parent / 'fms_optimization/controls/controls-final-v1/cold-static-blocker/bundle.json'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--explicit', action='store_true', help='let callback create its own opt-in scope')
    args = parser.parse_args(argv)
    bundled = json.loads(BUNDLE.read_text())
    instance = Instance.model_validate(bundled['instance'])
    assert instance.solver_config.workers == 1
    incumbent = SpatialSolution.model_validate(bundled['plan'])

    def nested_native_solve(model):
        raise IndexError(SIGNATURE)

    def on_checkpoint(_plan):
        nested_solver = SimpleNamespace(
            parameters=SimpleNamespace(max_time_in_seconds=0.01), solve=nested_native_solve,
        )
        with recoverable_solver_errors() if args.explicit else nullcontext():
            budgeted_solve(nested_solver, None)

    def delegate(*args, on_incumbent, **kwargs):
        on_incumbent(incumbent)
        raise AssertionError('checkpoint callback should already have raised')

    def repair(*args, **kwargs):
        return None, {'solver_seconds': 0, 'build_seconds': 0, 'status': 'UNKNOWN'}

    results = {}
    with patch.object(portfolio.parallel, 'solve', delegate), patch.object(
        portfolio.parallel_events, 'repair_mission_pattern', repair,
    ):
        for path, warm in (('cold', None), ('warm', incumbent)):
            try:
                plan = portfolio.solve(instance, root=ROOT, max_seconds=2, max_iterations=1,
                                       policy='fixed_timing', warm_start=warm, on_incumbent=on_checkpoint)
            except (IndexError, RecoverableSolverError) as error:
                original = error.__cause__ if isinstance(error, RecoverableSolverError) else error
                assert type(original) is IndexError and original.args == (SIGNATURE,)
                results[path] = {'exception': type(error).__name__, 'detail': str(original)}
            else:
                results[path] = {'returned_status': plan.status, 'misattributed_failures': [
                    row for row in plan.metadata['search_attempts'] if row.get('status') == 'SOLVER_FAILURE'
                ]}
    print(json.dumps(results, indent=2))
    expected_name = 'RecoverableSolverError' if args.explicit else 'IndexError'
    assert all(result.get('exception') == expected_name for result in results.values())
    return results


if __name__ == '__main__':
    main()
