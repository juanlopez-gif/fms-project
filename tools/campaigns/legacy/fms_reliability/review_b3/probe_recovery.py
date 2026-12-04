import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import ortools
from ortools.sat.python import cp_model

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.layout import cache
from fms.layout.evaluator import evaluate
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import ENV, RecoverableSolverError, budgeted_solve, recoverable_solver_errors
from fms.routing import parallel_bounds, portfolio
from fms.simulation.spacetime_replay import reproduce_executable_bundle


ROOT = Path.cwd()
ARTIFACTS = ROOT.parent
OUTPUT = Path(__file__).resolve().parent / sys.argv[1]
CAPTURE = ARTIFACTS.parent / 'fms_optimization/layout_campaign/ortools_legacy_reproducer'
INSTANCE_FILE = ROOT / 'instances/tiny/parallel_static_blocker.json'
NATIVE = 'absl::container_internal::raw_hash_map<>::at'


def read(path):
    return json.loads(path.read_bytes())


def build_native_case():
    model = cp_model.CpModel()
    solver = cp_model.CpSolver()
    model_bytes = (CAPTURE / 'model.pb').read_bytes()
    params_bytes = (CAPTURE / 'parameters.pb').read_bytes()
    capture = read(CAPTURE / 'capture.json')
    assert sha256(model_bytes).hexdigest() == capture['model_sha256']
    assert sha256(params_bytes).hexdigest() == capture['parameters_sha256']
    assert ortools.__version__ == capture['OR_tools']
    model.proto.ParseFromString(model_bytes)
    solver.parameters.ParseFromString(params_bytes)
    assert (len(model.proto.variables), len(model.proto.constraints), model.validate()) == (2739, 5539, '')
    assert solver.parameters.max_time_in_seconds == 5 and solver.parameters.num_search_workers == 1
    return solver, model


def native(*args, **kwargs):
    solver, model = build_native_case()
    return budgeted_solve(solver, model, root=ROOT)


def must_raise(error_type, fn):
    try:
        fn()
    except error_type as caught:
        assert type(caught) is error_type
        return caught
    raise AssertionError(f'{error_type.__name__} did not escape {fn}')


def cli(out, *, profile='spatial-portfolio', seconds=2, extra=()):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(['--root', str(ROOT), 'solve', '--profile', profile, '--instance', str(INSTANCE_FILE),
                     '--out', str(out), '--routing-seconds', str(seconds), '--max-iterations', '1', *extra])
    assert not stderr.getvalue(), stderr.getvalue()
    return code, json.loads(stdout.getvalue())


def plan_identity(plan):
    return {key: plan[key] for key in ('actions', 'vehicle_timeline', 'trajectories', 'assignments', 'vehicle_terminal_states')}


def failure_records(result, stages, *, incumbent):
    failures = result['solver_failures']
    assert set(row['stage'] for row in failures) == set(stages), failures
    for row in failures:
        assert (row['status'], row['error_type'], row['detail']) == ('SOLVER_FAILURE', 'IndexError', NATIVE)
        if row['stage'] != 'makespan_relaxation':
            assert row['incumbent_available'] is incumbent
        lease = read(LEDGER)['leases'][row['budget_lease_id']]
        assert lease['status'] == 'running'
        assert ('measured_seconds' not in lease and lease['reserved_seconds'] == row['effective_solver_time_limit']
                and lease['reserved_seconds'] == lease['requested_seconds'] == 5), lease
        CHECKED_LEASES.add(row['budget_lease_id'])
    return failures


def direct_scopes(instance, accepted):
    outer = must_raise(IndexError, native)
    assert outer.args == (NATIVE,)

    def opt_in():
        with recoverable_solver_errors() as scope:
            error = must_raise(RecoverableSolverError, native)
            assert error.scope is scope and type(error.__cause__) is IndexError
            return error

    opt_in_error = opt_in()
    failure_records({'solver_failures': [{**opt_in_error.diagnostic(), 'stage': 'native',
                                          'incumbent_available': False}]}, ['native'], incumbent=False)

    def run_callback(callback, keyword):
        with patch.object(portfolio.parallel, 'solve', publish(instance, accepted)):
            return portfolio.solve(instance, ROOT_SNAPSHOT, root=ROOT, max_seconds=1, max_iterations=1,
                                   **{keyword: callback})

    for keyword in ('on_incumbent', 'progress'):
        application = IndexError(NATIVE)

        def unrelated(_):
            raise application

        assert must_raise(IndexError, lambda: run_callback(unrelated, keyword)) is application
        assert must_raise(IndexError, lambda: run_callback(lambda _: native(), keyword)).args == (NATIVE,)
        scopes = []

        def owns_scope(_):
            with recoverable_solver_errors() as nested:
                scopes.append(nested)
                native()

        explicit = must_raise(RecoverableSolverError, lambda: run_callback(owns_scope, keyword))
        assert explicit.scope is scopes[0]
        different = cp_model.CpSolver()
        different.parameters.max_time_in_seconds = 0.05
        bug = IndexError('independent solver-wrapper failure')

        def raise_other(model):
            raise bug

        with patch.object(different, 'solve', raise_other), recoverable_solver_errors():
            assert must_raise(IndexError, lambda: budgeted_solve(different, None, root=ROOT)) is bug
    with patch.object(portfolio.parallel, 'solve', native):
        assert must_raise(IndexError, lambda: cli(OUTPUT / 'legacy', profile='spatial-parallel')).args == (NATIVE,)


def publish(instance, plan, *, then_fail=False):
    def delegated(supplied, *, on_incumbent, **kwargs):
        assert supplied.content_hash() == instance.content_hash()
        on_incumbent(plan)
        return native() if then_fail else plan
    return delegated


def cli_cases(instance, accepted):
    retained = OUTPUT / 'cli_retained'

    def optional(*args, **kwargs):
        assert read(retained / 'plan.json')['status'] == 'FEASIBLE'
        assert read(retained / 'incumbent.json')['status'] == 'FEASIBLE'
        return native()

    with patch.object(portfolio.parallel, 'solve', publish(instance, accepted, then_fail=True)), \
            patch.object(parallel_bounds, 'budgeted_solve', optional):
        code, result = cli(retained, extra=['--bound-seconds', '1'])
    assert code == 0 and result['executable'] and result['status'] == 'FEASIBLE'
    failure_records(result, ['legacy_parallel', 'makespan_relaxation'], incumbent=True)
    certificate = read(retained / 'makespan_certificate.json')
    authenticated = reproduce_executable_bundle(read(retained / 'spatial_bundle.json'))['report']
    assert certificate['lower_bound'] is None and certificate['gap'] is None
    assert certificate['plan_hash'] == authenticated['plan_hash']
    assert certificate['solver_failure']['stage'] == 'makespan_relaxation'
    assert plan_identity(read(retained / 'plan.json')) == plan_identity(read(retained / 'incumbent.json'))
    assert plan_identity(read(retained / 'plan.json')) == plan_identity(accepted.model_dump(mode='json'))

    with patch.object(portfolio.parallel, 'solve', side_effect=AssertionError('resumed CLI reentered planner')):
        code, result = cli(OUTPUT / 'cli_resumed', seconds=0, extra=['--warm-start', str(retained / 'incumbent.json')])
    assert code == 0 and result['executable']
    assert plan_identity(read(OUTPUT / 'cli_resumed/plan.json')) == plan_identity(read(retained / 'plan.json'))

    cold = OUTPUT / 'cli_cold'
    with patch.object(portfolio.parallel, 'solve', native), patch.object(portfolio.parallel_missions, 'solve', native):
        code, result = cli(cold)
    assert code == 4 and not result['executable'] and result['status'] == 'UNKNOWN'
    assert result['stop_reason'] == 'SOLVER_FAILURE' and result['objective'] is None
    failure_records(result, ['legacy_parallel', 'legacy_missions'], incumbent=False)
    assert not (cold / 'incumbent.json').exists() and not (cold / 'spatial_bundle.json').exists()
    cold_plan = read(cold / 'plan.json')
    assert not cold_plan['actions'] and not cold_plan['trajectories'] and not cold_plan['optimization_passes']
    assert read(cold / 'makespan_certificate.json')['plan_hash'] is None
    return dict(retained_plan_hash=authenticated['plan_hash'], resumed=True, cold_exit=code)


def layouts(instance):
    good_dir = OUTPUT / 'layout_retained'
    config = dict(profile='spatial-portfolio', routing_seconds=3, max_iterations=1, bound_seconds=1)

    def optional(*args, **kwargs):
        [saved] = list(good_dir.glob('evidence/*/plan.json'))
        assert read(saved)['status'] == 'FEASIBLE'
        native()

    with patch.object(parallel_bounds, 'budgeted_solve', optional):
        good = evaluate(instance, config, ROOT, good_dir)
    assert not good['cache_hit'] and good['status'] == 'FEASIBLE'
    failure_records(good, ['makespan_relaxation'], incumbent=True)
    assert good['bound_solver_seconds'] == 0 and 'additional_relaxation' not in good
    assert 'additional_relaxation_gap' not in good and not good['operational_optimal'] and not good['primary_optimal']
    report = reproduce_executable_bundle(read(Path(good['evidence']['bundle']['path'])))['report']
    assert good['makespan_certificate']['lower_bound_ticks'] <= good['objective']
    before = {path: sha256(path.read_bytes()).hexdigest() for path in good_dir.glob('**/*.json')}
    with patch.object(portfolio, 'solve', side_effect=AssertionError('cache hit reran search')), \
            patch.object(parallel_bounds, 'budgeted_solve', side_effect=AssertionError('cache hit reran bound')):
        hit = evaluate(instance, config, ROOT, good_dir)
    assert hit['cache_hit'] and hit['solver_status'] == 'CACHED_FEASIBILITY_ONLY'
    assert hit['objective'] == good['objective'] and hit['validated_plan_hash'] == report['plan_hash']
    assert hit['best_bound'] is None and hit['gap'] is None and not hit['optimization_passes']
    assert not hit['operational_optimal'] and not hit['primary_optimal']
    assert hit['makespan_certificate'] == good['makespan_certificate']
    for key in ('solver_failures', 'additional_relaxation', 'additional_relaxation_gap'):
        assert key not in hit
    assert hit['original_execution']['solver_failures'] == good['solver_failures']
    assert {path: sha256(path.read_bytes()).hexdigest() for path in good_dir.glob('**/*.json')} == before

    envelope_path = good_dir / (good['cache_key'] + '.json')
    authentic_envelope = envelope_path.read_bytes()
    modified = json.loads(authentic_envelope)
    modified['payload']['receipt'].update(operational_optimal=True, primary_optimal=True,
                                          best_bound=good['objective'], gap=0,
                                          additional_relaxation={'unverified': True})
    modified['payload_hash'] = cache.digest(modified['payload'])
    envelope_path.write_text(json.dumps(modified))
    try:
        with patch.object(portfolio, 'solve', side_effect=AssertionError('cache hit reran search')):
            forged = evaluate(instance, config, ROOT, good_dir)
        assert forged['cache_hit'] and forged['original_execution']['operational_optimal']
        assert not forged['operational_optimal'] and not forged['primary_optimal']
        assert forged['best_bound'] is None and forged['gap'] is None and 'additional_relaxation' not in forged
        assert forged['makespan_certificate'] == good['makespan_certificate']
    finally:
        envelope_path.write_bytes(authentic_envelope)

    cold_dir = OUTPUT / 'layout_cold'
    calls = []

    def cold_native(*args, **kwargs):
        calls.append(len(calls))
        return native()

    cold_config = dict(profile='spatial-portfolio', routing_seconds=2, max_iterations=1)
    with patch.object(portfolio.parallel, 'solve', cold_native), patch.object(portfolio.parallel_missions, 'solve', cold_native):
        cold = evaluate(instance, cold_config, ROOT, cold_dir)
        again = evaluate(instance, cold_config, ROOT, cold_dir)
    assert len(calls) == 4 and not list(cold_dir.glob('*.json'))
    for result in (cold, again):
        assert result['status'] == 'UNKNOWN' and result['stop_reason'] == 'SOLVER_FAILURE'
        assert result['objective'] is None and result['movement'] is None and not result['cache_hit']
        assert set(result['evidence']) == {'plan'} and 'makespan_certificate' not in result
        assert not read(Path(result['evidence']['plan']['path']))['actions']
        failure_records(result, ['legacy_parallel', 'legacy_missions'], incumbent=False)
    return dict(retained_objectives=[good['objective'], good['movement']], authenticated_plan_hash=report['plan_hash'],
                cached_feasibility_only=True, forged_historical_certificate_ignored=True,
                cold_retried_without_cache=True)


if __name__ == '__main__':
    OUTPUT.mkdir()
    ROOT_SNAPSHOT = (ARTIFACTS / 'release_snapshot.txt').read_text().strip()
    assert snapshot(ROOT) == ROOT_SNAPSHOT
    assert subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], text=True).strip() == 'c56bc8b'
    LEDGER = Path(json.loads(os.environ[ENV])[0])
    CHECKED_LEASES = set()
    instance = load_instance(INSTANCE_FILE)
    accepted = portfolio.solve(instance, ROOT_SNAPSHOT, root=ROOT, max_seconds=3, max_iterations=1)
    assert accepted.status == 'FEASIBLE'
    direct_scopes(instance, accepted)
    outcomes = dict(snapshot=ROOT_SNAPSHOT, native_ortools_version=ortools.__version__,
                    scoped_solver_and_callback_cases='passed', cli=cli_cases(instance, accepted), layouts=layouts(instance),
                    conservatively_charged_unique_leases=len(CHECKED_LEASES))
    (OUTPUT / 'outcomes.json').write_text(json.dumps(outcomes, indent=2) + '\n')
    print(json.dumps(outcomes, indent=2))
