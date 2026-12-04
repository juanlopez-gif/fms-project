"""Inject the real archived CP-SAT model at two production solver calls."""
import json
import os
from pathlib import Path
from unittest.mock import patch

from ortools.sat.python import cp_model

from fms.layout.evaluator import evaluate
from fms.routing import decomposed, parallel_timing
from fms.simulation.spacetime_replay import reproduce_executable_bundle
import probe_recovery as common


common.LEDGER = Path(json.loads(os.environ[common.ENV])[0])
common.CHECKED_LEASES = set()
common.OUTPUT.mkdir()
instance = common.load_instance(common.INSTANCE_FILE)


def production_failure(solver, model, *, root=None):
    assert isinstance(solver, cp_model.CpSolver) and isinstance(model, cp_model.CpModel)
    assert len(model.proto.constraints) > 0 and model.validate() == ''
    return common.native()


with patch.object(decomposed, 'budgeted_solve', production_failure):
    cold_path = common.OUTPUT / 'cli_cold'
    cli_code, cli_result = common.cli(cold_path)
    config = dict(profile='spatial-portfolio', routing_seconds=2, max_iterations=1)
    layout = evaluate(instance, config, common.ROOT, common.OUTPUT / 'layout_cold')
assert cli_code == 4 and 'incumbent.json' not in {p.name for p in cold_path.iterdir()}
assert cli_result['status'] == layout['status'] == 'UNKNOWN'
assert cli_result['stop_reason'] == layout['stop_reason'] == 'SOLVER_FAILURE'
assert not cli_result['executable'] and not layout['cache_hit']
assert cli_result['objective'] is layout['objective'] is None
for result in (cli_result, layout):
    common.failure_records(result, ['legacy_parallel', 'legacy_missions'], incumbent=False)
assert set(layout['evidence']) == {'plan'} and 'makespan_certificate' not in layout

warm_path = common.OUTPUT / 'cli_retained'

def repair_failure(solver, model, *, root=None):
    assert common.read(warm_path / 'incumbent.json')['status'] == 'FEASIBLE'
    return production_failure(solver, model, root=root)

with patch.object(parallel_timing, 'budgeted_solve', repair_failure):
    code, retained = common.cli(warm_path)
assert code == 0 and retained['executable'] and retained['status'] == 'FEASIBLE'
common.failure_records(retained, ['legacy_parallel'], incumbent=True)
verified = reproduce_executable_bundle(common.read(warm_path / 'spatial_bundle.json'))['report']
assert verified['executable']
assert common.plan_identity(common.read(warm_path / 'incumbent.json')) == common.plan_identity(common.read(warm_path / 'plan.json'))

outcome = dict(cli_cold_exit=cli_code, layout_cold_status=layout['status'], retained_cli_plan_hash=verified['plan_hash'],
               unique_unsettled_reservations=len(common.CHECKED_LEASES))
(common.OUTPUT / 'outcomes.json').write_text(json.dumps(outcome, indent=2) + '\n')
print(json.dumps(outcome, indent=2))
