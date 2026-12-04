from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import ortools
from ortools.sat.python import cp_model

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.layout.config import EvaluatorConfig
from fms.layout.evaluator import evaluate
from fms.orchestration.solver_budget import (
    RecoverableSolverError, budgeted_solve, inherited_paths, recoverable_solver_errors,
)
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import parallel, parallel_bounds, parallel_missions, portfolio
from fms.simulation.spacetime_replay import verify_bundle


ROOT = Path.cwd()
REVIEW = Path(__file__).resolve().parent
BASE = REVIEW.parent
V1 = ROOT.name == 'final_v1'
OUT = REVIEW / (sys.argv[1] if len(sys.argv) > 1 else 'native_v1' if V1 else 'native_v2')
ARCHIVE = BASE.parent / 'fms_optimization/layout_campaign/ortools_legacy_reproducer'
INSTANCE_PATH = ROOT / 'instances/tiny/parallel_static_blocker.json'
ERROR = 'absl::container_internal::raw_hash_map<>::at'


def read(path):
    return json.loads(path.read_text())


def native(*args, **kwargs):
    model = cp_model.CpModel()
    model.proto.ParseFromString((ARCHIVE / 'model.pb').read_bytes())
    assert model.validate() == ''
    solver = cp_model.CpSolver()
    solver.parameters.ParseFromString((ARCHIVE / 'parameters.pb').read_bytes())
    budgeted_solve(solver, model, root=ROOT)
    raise AssertionError('real native exception was not reproduced')


def thrown(call):
    try:
        call()
    except (IndexError, RecoverableSolverError) as error:
        return error
    raise AssertionError('expected error did not escape')


def native_failure_rows(plan):
    return [row for row in plan.metadata['search_attempts'] if row.get('status') == 'SOLVER_FAILURE']


def analytic_contents(receipt):
    return {name: detail for name, detail in receipt['makespan_lower_bound'].items()
            if name != 'build_runtime_seconds'}


def run_cli(profile, out, *extras):
    output = StringIO()
    errors = StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        result = main(['--root', str(ROOT), 'solve', '--profile', profile, '--instance', str(INSTANCE_PATH),
                       '--out', str(out), *extras])
    return result, output.getvalue(), errors.getvalue()


def main_review():
    commit_snapshot = snapshot(ROOT)
    snapshot_file = 'candidate_snapshot.txt' if V1 else 'release_snapshot.txt'
    assert commit_snapshot == (BASE / snapshot_file).read_text().strip()
    capture = read(ARCHIVE / 'capture.json')
    for name in ('model', 'parameters'):
        assert sha256((ARCHIVE / f'{name}.pb').read_bytes()).hexdigest() == capture[f'{name}_sha256']
    assert ortools.__version__ == capture['OR_tools']
    inherited = Path(inherited_paths()[0])
    before = read(inherited)['leases']
    instance = load_instance(INSTANCE_PATH)

    raw_exception = thrown(native)
    assert type(raw_exception) is IndexError and raw_exception.args == (ERROR,)
    original_model = cp_model.CpModel()
    value = original_model.new_bool_var('value')
    original_model.add(value == 1)
    real_solver = cp_model.CpSolver()
    real_solver.parameters.max_time_in_seconds = 0.25
    real_solver.parameters.num_workers = 1
    control = budgeted_solve(real_solver, original_model, root=ROOT)
    assert control.status == cp_model.OPTIMAL and real_solver.value(value) == 1

    with recoverable_solver_errors() as outer:
        with recoverable_solver_errors(enabled=False) as disabled:
            assert disabled is None and type(thrown(native)) is IndexError
        with recoverable_solver_errors() as inner:
            foreign = thrown(native)
            assert isinstance(foreign, RecoverableSolverError) and foreign.scope is inner and inner is not outer
        active = thrown(native)
        assert isinstance(active, RecoverableSolverError) and active.scope is outer
        assert type(active.__cause__) is IndexError
    search = SimpleNamespace(incumbent=None, attempts=[])

    def reraised():
        raise foreign

    assert thrown(lambda: portfolio._solver_stage(search, 'unrelated_stage', reraised)) is foreign
    assert search.attempts == []

    def different(*args):
        raise IndexError(ERROR, 'other arguments')

    fake = SimpleNamespace(parameters=SimpleNamespace(max_time_in_seconds=0.05), solve=different)
    unrelated = thrown(lambda: portfolio._solver_stage(search, 'wrong_signature', lambda: budgeted_solve(fake, None)))
    assert type(unrelated) is IndexError and not search.attempts

    normal = portfolio.solve(instance, root=ROOT, max_seconds=6, max_iterations=1)
    assert verify_bundle(instance, normal)['report']['executable']
    saved_plan = OUT / 'normal_seed.json'
    atomic_json(saved_plan, normal.model_dump(mode='json'))
    checkpoints = OUT / 'warm_checkpoint.json'
    with patch.object(parallel_missions, 'solve', native):
        warm = portfolio.solve(instance, root=ROOT, max_seconds=6, max_iterations=1, warm_start=normal,
                               on_incumbent=lambda plan: atomic_json(checkpoints, plan.model_dump(mode='json')))
    warm_rows = native_failure_rows(warm)
    assert [row['stage'] for row in warm_rows] == ['legacy_missions']
    assert warm_rows[0]['incumbent_available'] and not warm_rows[0]['retained']
    assert verify_bundle(instance, warm)['report']['executable'] and not warm.lexicographic_optimal
    resumed = portfolio.solve(instance, root=ROOT, max_seconds=0, warm_start=read(checkpoints))
    assert resumed.actions == warm.actions and resumed.trajectories == warm.trajectories
    assert verify_bundle(instance, resumed)['report']['executable']

    def callback_fault(plan):
        native()

    def incumbent_then_fault(*args, on_incumbent, **kwargs):
        on_incumbent(normal)
        native()

    with patch.object(parallel, 'solve', incumbent_then_fault):
        callback_error = thrown(lambda: portfolio.solve(instance, root=ROOT, max_seconds=4,
                                                        max_iterations=1, on_incumbent=callback_fault))
    assert type(callback_error) is IndexError and callback_error.args == (ERROR,)

    routing_seed = parallel_missions.solve

    def fail_parallel_entry(*args, **kwargs):
        native()

    def good_fallback(*args, **kwargs):
        # The missions entry can still return a seed after the first portfolio stage fails.
        # Avoid re-faulting its nested call to the parallel implementation.
        with patch.object(parallel, 'solve', original_parallel):
            return routing_seed(*args, **kwargs)

    original_parallel = parallel.solve
    with patch.object(parallel, 'solve', fail_parallel_entry), patch.object(parallel_missions, 'solve', good_fallback):
        fallback = portfolio.solve(instance, root=ROOT, max_seconds=8, max_iterations=1)
    assert verify_bundle(instance, fallback)['report']['executable']
    assert any(row['stage'] == 'legacy_parallel' and not row['incumbent_available']
               for row in native_failure_rows(fallback))

    with patch.object(parallel, 'solve', native), patch.object(parallel_missions, 'solve', native):
        code, stdout, stderr = run_cli('spatial-portfolio', OUT / 'cold_cli', '--routing-seconds', '6')
    failure = json.loads(stdout)
    cold = read(OUT / 'cold_cli/plan.json')
    assert code == 4 and not stderr and failure['status'] == 'UNKNOWN' and not failure['executable']
    assert failure['stop_reason'] == 'SOLVER_FAILURE' and failure['objective'] is None
    assert [row['stage'] for row in failure['solver_failures']] == ['legacy_parallel', 'legacy_missions']
    assert all(not row['incumbent_available'] for row in failure['solver_failures'])
    assert not cold['actions'] and not cold['trajectories'] and not (OUT / 'cold_cli/spatial_bundle.json').exists()

    with patch.object(parallel_bounds, 'relaxation_bound', native):
        code, stdout, stderr = run_cli('spatial-portfolio', OUT / 'bound_cli', '--routing-seconds', '0',
                                       '--warm-start', str(saved_plan), '--bound-seconds', '1')
    cli_bound = json.loads(stdout)
    assert code == 0 and not stderr and cli_bound['executable']
    assert cli_bound['solver_failures'][0]['stage'] == 'makespan_relaxation'
    assert read(OUT / 'bound_cli/makespan_certificate.json')['lower_bound'] is None

    def foreign_bound(*args, **kwargs):
        raise foreign

    with patch.object(parallel_bounds, 'relaxation_bound', foreign_bound):
        code, stdout, stderr = run_cli('spatial-portfolio', OUT / 'foreign_bound_cli', '--routing-seconds', '0',
                                       '--warm-start', str(saved_plan), '--bound-seconds', '1')
    assert code != 0 and not stdout and ERROR in stderr
    assert not (OUT / 'foreign_bound_cli/makespan_certificate.json').exists()

    config = EvaluatorConfig(profile='spatial-portfolio', workers=1, seed=0,
                             solver_seconds=1, routing_seconds=6, max_iterations=1, bound_seconds=1)
    control_layout = evaluate(instance, config, ROOT, OUT / 'layout_control')
    assert control_layout['status'] == 'FEASIBLE' and 'additional_relaxation' in control_layout
    assert Path(control_layout['evidence']['bundle']['path']).is_file()
    layout_path = OUT / 'layout_fault'
    planning = []
    persisted_before_bound = []
    original_portfolio = portfolio.solve

    def record_planning(*args, **kwargs):
        plan = original_portfolio(*args, **kwargs)
        bundle = verify_bundle(args[0], plan)
        assert bundle['report']['executable']
        planning.append((plan.objective, plan.movement_objective))
        return plan

    def late_fault(configured, **kwargs):
        paths = list(layout_path.glob('evidence/*/plan.json'))
        persisted_before_bound.extend(paths)
        if paths:
            assert len(paths) == 1 and verify_bundle(configured, read(paths[0]))['report']['executable']
        return native()

    layout_failures = []
    with patch.object(portfolio, 'solve', record_planning), patch.object(parallel_bounds, 'relaxation_bound', late_fault):
        if V1:
            layout_error = thrown(lambda: evaluate(instance, config, ROOT, layout_path))
            assert type(layout_error) is IndexError and layout_error.args == (ERROR,)
            assert planning and not list(layout_path.rglob('*.json')) and not persisted_before_bound
            layout_result = dict(error_type=type(layout_error).__name__, error=str(layout_error), evidence_written=False)
        else:
            fixed = evaluate(instance, config, ROOT, layout_path)
            assert persisted_before_bound and fixed['status'] == 'FEASIBLE' and not fixed['cache_hit']
            assert analytic_contents(fixed) == analytic_contents(control_layout)
            assert fixed['makespan_certificate'] == control_layout['makespan_certificate']
            assert not fixed['bound_solver_seconds'] and fixed['bound_wall_seconds'] > 0
            assert not {'additional_relaxation', 'additional_relaxation_gap'} & fixed.keys()
            layout_failures.extend(fixed['solver_failures'])
            assert [row['stage'] for row in fixed['solver_failures']] == ['makespan_relaxation']
            artifact = read(Path(fixed['evidence']['bundle']['path']))
            assert artifact['report']['executable']
            assert fixed['makespan_certificate']['makespan_ticks'] == artifact['plan']['objective']
            layout_result = dict(recovered=fixed, evidence_written=True, persisted_before_bound=str(persisted_before_bound[0]))

    if not V1:
        def must_not_invoke(*args, **kwargs):
            raise AssertionError('verified cache hit unexpectedly invoked the solver')

        with patch.object(portfolio, 'solve', must_not_invoke), patch.object(parallel_bounds, 'relaxation_bound', must_not_invoke):
            cached = evaluate(instance, config, ROOT, layout_path)
        assert cached['status'] == 'FEASIBLE' and cached['cache_hit']
        assert analytic_contents(cached) == analytic_contents(fixed)
        assert cached['validated_plan_hash'] == artifact['report']['plan_hash']
        assert not {'solver_failures', 'additional_relaxation', 'additional_relaxation_gap'} & cached.keys()
        assert cached['original_execution']['solver_failures'] == fixed['solver_failures']
        cold_path = OUT / 'layout_cold'
        with patch.object(parallel, 'solve', native), patch.object(parallel_missions, 'solve', native), \
                patch.object(parallel_bounds, 'relaxation_bound', native):
            cold_layout = evaluate(instance, config, ROOT, cold_path)
        assert cold_layout['status'] == 'UNKNOWN' and cold_layout['stop_reason'] == 'SOLVER_FAILURE'
        assert cold_layout['objective'] is None and cold_layout['metrics'] is None
        assert analytic_contents(cold_layout) == analytic_contents(fixed)
        assert [row['stage'] for row in cold_layout['solver_failures']] == [
            'legacy_parallel', 'legacy_missions', 'makespan_relaxation']
        assert set(cold_layout['evidence']) == {'plan'} and not list(cold_path.rglob('bundle.json'))
        layout_failures.extend(cold_layout['solver_failures'])
        with patch.object(parallel_bounds, 'relaxation_bound', foreign_bound):
            assert thrown(lambda: evaluate(instance, config, ROOT, OUT / 'layout_foreign')) is foreign
        legacy_config = config.model_copy(update={'profile': 'spatial-parallel'})
        with patch.object(parallel_bounds, 'relaxation_bound', native):
            legacy_error = thrown(lambda: evaluate(instance, legacy_config, ROOT, OUT / 'layout_legacy'))
        assert type(legacy_error) is IndexError and legacy_error.args == (ERROR,)
        limited_config = config.model_copy(update={'solver_seconds': 5.0, 'bound_seconds': 6.0})
        limited_path = OUT / 'layout_bounded_solver'

        def fault_at_real_bound_solver(solver, model, *, root=None):
            assert solver.parameters.max_time_in_seconds == limited_config.solver_seconds
            assert solver.parameters.num_search_workers == 1 and model.validate() == ''
            assert len(list(limited_path.glob('evidence/*/plan.json'))) == 1
            return native()

        with patch.object(parallel_bounds, 'budgeted_solve', fault_at_real_bound_solver):
            limited = evaluate(instance, limited_config, ROOT, limited_path)
        assert limited['status'] == 'FEASIBLE' and 'additional_relaxation' not in limited
        limited_fault = limited['solver_failures'][0]
        assert limited_fault['effective_solver_time_limit'] == limited_config.solver_seconds
        layout_failures.append(limited_fault)
        layout_result.update(validated_cache=True, cache_preserves_original_failure=True, cold=cold_layout,
                             foreign_exception_bubbles=True, legacy_exception_bubbles=True,
                             requested_bound_seconds=limited_config.bound_seconds,
                             applied_bound_cap_seconds=limited_fault['effective_solver_time_limit'])

    new_leases = {key: row for key, row in read(inherited)['leases'].items() if key not in before}
    recovered = warm_rows + native_failure_rows(fallback) + failure['solver_failures'] + cli_bound['solver_failures'] + layout_failures
    for record in recovered:
        entry = new_leases[record['budget_lease_id']]
        assert entry['status'] == 'running' and entry['reserved_seconds'] == record['effective_solver_time_limit']
    atomic_json(OUT / 'native_result.json', dict(
        source_snapshot=commit_snapshot, native_version=ortools.__version__,
        model_sha256=capture['model_sha256'], parameters_sha256=capture['parameters_sha256'],
        ordinary_native_exception=str(raw_exception), tiny_control='OPTIMAL',
        scope_isolation=dict(disabled_bubbles=True, nested_bubbles=True, outer_restored=True,
                             exact_signature_only=True, callback_bubbles=True, foreign_bound_bubbles=True),
        fallback=dict(objective=fallback.objective, movement=fallback.movement_objective,
                      failures=native_failure_rows(fallback)),
        warm=dict(objective=warm.objective, movement=warm.movement_objective, failures=warm_rows),
        resumed_identical_and_replayed=True,
        cold=dict(exit_code=4, failures=failure['solver_failures'], objective=None),
        cli_optional_bound=dict(exit_code=0, status=cli_bound['status'], failures=cli_bound['solver_failures']),
        layout_optional_bound=dict(control_status=control_layout['status'], control_score=[control_layout['objective'],
                                   control_layout['movement']], pre_failure_replayed_scores=planning, **layout_result),
        failed_leases={key: row for key, row in new_leases.items() if row['status'] == 'running'},
    ))
    print('Native recovery reproduced. Layout handling:', 'uncaught failure on v1' if V1 else 'recovered and cached on v2')


if __name__ == '__main__':
    main_review()
