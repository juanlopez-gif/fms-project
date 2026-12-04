"""Independently test the frozen recovery interfaces without re-running the archived model."""

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from math import isclose
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import ortools
from ortools.sat.python import cp_model

from fms.cli import main as cli
from fms.domain.schemas import Instance, load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration import solver_budget
from fms.orchestration.snapshot import snapshot
from fms.routing import parallel, parallel_bounds, parallel_missions, portfolio
from fms.simulation.spacetime_replay import reproduce_executable_bundle, verify_bundle


ROOT = Path.cwd()
RELIABILITY = ROOT.parent
OUTPUT = Path(__file__).resolve().parent / ROOT.name
OPTIMIZATION = RELIABILITY.parent / 'fms_optimization'
SOURCE = OPTIMIZATION / 'controls/controls-final-v1/cold-static-blocker/bundle.json'
PROTO = OPTIMIZATION / 'layout_campaign/ortools_legacy_reproducer'
INSTANCE = OUTPUT / 'archived_instance.json'
ARCHIVED_SNAPSHOT = '4730483843efc4cafe82910416d2fe706833df8d394c4a8e9cd19428fcad52a2'
REVIEWED = {
    'recovery_v1': ('2215e43900522d981247629e6888bbc754ebe1e3', ARCHIVED_SNAPSHOT),
    'recovery_fixed': ('2304fef8e8333ede200d869777756c77d8519ac8',
                       '4971bbaafa4e40c3f034c089dc344b8890bc84a076a925f27c45017eaf491a4a'),
    'final_v1': ('cacf26f655031395bdaecc9fa500e1aa2dc02d94',
                 'bab2676064d1641698bbc6be419b25e05da05f93e5ab6b6d3aba0f5aed632889'),
}
SIGNATURE = 'absl::container_internal::raw_hash_map<>::at'


def document(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def solve_stub(*, error=None):
    def solve(_):
        if error is not None:
            raise error
        return cp_model.UNKNOWN

    solver = SimpleNamespace(parameters=SimpleNamespace(max_time_in_seconds=0.02), solve=solve,
                             wall_time=0.001)
    return solver_budget.budgeted_solve(solver, None)


def fail_native(*args, **kwargs):
    solve_stub(error=IndexError(SIGNATURE))
    raise AssertionError('expected simulated native exception')


@contextmanager
def raises_original(expected):
    try:
        yield
    except Exception as observed:
        assert observed is expected, (type(observed).__name__, str(observed))
    else:
        raise AssertionError(f'{type(expected).__name__} did not propagate')


def failures(plan):
    return [row for row in plan.metadata['search_attempts'] if row.get('status') == 'SOLVER_FAILURE']


def run_cli(profile, name, *options):
    stdout, stderr = StringIO(), StringIO()
    destination = OUTPUT / name
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = cli(['--root', str(ROOT), 'solve', '--profile', profile, '--instance', str(INSTANCE),
                    '--max-iterations', '1', '--out', str(destination), *options])
    return code, stdout.getvalue(), stderr.getvalue(), destination


def authenticate_archive(instance, incumbent):
    commit, source_snapshot = REVIEWED[ROOT.name]
    assert snapshot(ROOT) == source_snapshot
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == commit
    assert not subprocess.check_output(['git', 'status', '--porcelain'])
    result_path = RELIABILITY / 'recovery_evidence/result.json'
    result = document(result_path)
    capture = document(PROTO / 'capture.json')
    recorded_reproduction = document(PROTO / 'standalone.json')
    receipt = document(RELIABILITY / 'receipts/real_solver_recovery_v1.json')
    ledger = document(RELIABILITY / 'ledger.json')
    assert [row for row in ledger['commands'] if row['id'] == receipt['id']] == [receipt]
    assert receipt['cwd'] == str(RELIABILITY / 'recovery_v1')
    assert receipt['exit_code'] == 0 and receipt['status'] == 'finished'
    assert receipt['source_snapshot'] == receipt['snapshot_after'] == result['source_snapshot'] == ARCHIVED_SNAPSHOT
    assert receipt['argv'][2:] == [str(PROTO), str(SOURCE), str(result_path.parent)]
    assert digest(RELIABILITY / receipt['log']) == receipt['log_sha256']
    assert digest(PROTO / 'model.pb') == result['model_sha256'] == capture['model_sha256']
    assert digest(PROTO / 'parameters.pb') == capture['parameters_sha256']
    assert ortools.__version__ == result['solver_version'] == capture['OR_tools']
    assert recorded_reproduction == dict(error=SIGNATURE, model_sha256=result['model_sha256'],
                                         ortools=ortools.__version__, reproduced=True, validation='')
    model = cp_model.CpModel()
    model.proto.ParseFromString((PROTO / 'model.pb').read_bytes())
    assert len(model.proto.variables) == capture['variables']
    assert len(model.proto.constraints) == capture['constraints']
    assert model.validate() == capture['model_validation'] == ''
    solver = cp_model.CpSolver()
    solver.parameters.ParseFromString((PROTO / 'parameters.pb').read_bytes())
    assert solver.parameters.num_search_workers == capture['config']['workers'] == 1
    assert solver.parameters.max_time_in_seconds == capture['config']['solver_seconds'] == 5
    assert result['calls'] == [{'incumbent': True, 'solver_allowance': 5},
                               {'incumbent': False, 'solver_allowance': 5},
                               {'incumbent': False, 'solver_allowance': 5}]
    assert result['cold_status'] == 'UNKNOWN' and result['resumed_replayed'] is True
    assert [row['stage'] for row in result['warm_failures']] == ['legacy_missions']
    assert [row['stage'] for row in result['cold_failures']] == ['legacy_parallel', 'legacy_missions']
    rows = result['warm_failures'] + result['cold_failures']
    assert len({row['budget_lease_id'] for row in rows}) == 3
    for row in rows:
        assert row['status'] == 'SOLVER_FAILURE' and row['error_type'] == 'IndexError'
        assert row['detail'] == SIGNATURE and row['retained'] is False
        assert row['incumbent_available'] == (row in result['warm_failures'])
        lease = ledger['leases'][row['budget_lease_id']]
        assert lease['status'] == 'running' and lease['pid'] == receipt['child_pid']
        assert receipt['started_at'] < lease['started_at'] < receipt['finished_at']
        assert lease['requested_seconds'] == lease['reserved_seconds'] == row['effective_solver_time_limit'] == 5
    delta = receipt['solver_after']['reserved_seconds'] - receipt['solver_before']['reserved_seconds']
    assert isclose(delta, 15) and result['conservative_reservation_delta'] == 15
    checkpoint = SpatialSolution.model_validate(document(result_path.parent / 'incumbent.json'))
    assert verify_bundle(instance, checkpoint)['report']['executable']
    resumed = portfolio.solve(instance, root=ROOT, max_seconds=0, warm_start=checkpoint)
    assert resumed.actions == checkpoint.actions and resumed.trajectories == checkpoint.trajectories
    assert resumed.status == 'FEASIBLE' and resumed.method == 'operational_portfolio_search'
    assert resumed.actions == incumbent.actions and resumed.trajectories == incumbent.trajectories
    assert list((resumed.objective, resumed.movement_objective)) == result['warm_score']
    assert not resumed.lexicographic_optimal and not resumed.optimization_passes
    return {'model_sha256': result['model_sha256'], 'parameters_sha256': capture['parameters_sha256'],
            'archived_run_snapshot': ARCHIVED_SNAPSHOT,
            'result_sha256': digest(result_path), 'receipt_sha256': digest(RELIABILITY / 'receipts' / (receipt['id'] + '.json')),
            'workers': solver.parameters.num_search_workers, 'charged_for_native_failures_seconds': delta,
            'count_of_native_errors': len(rows), 'checkpoint_score': result['warm_score']}


def check_nonmatching_errors(instance, incumbent):
    errors = (IndexError('unrecognized'), IndexError(SIGNATURE + ' '),
              IndexError(SIGNATURE, 'extra'), RuntimeError(SIGNATURE))
    for error in errors:
        with patch.object(portfolio.parallel, 'solve', side_effect=lambda *a, **kw: solve_stub(error=error)):
            with raises_original(error):
                portfolio.solve(instance, root=ROOT, max_seconds=2)

    def emit_checkpoint(*args, on_incumbent, **kwargs):
        on_incumbent(incumbent)
        raise AssertionError('expected propagation through solver delegate')

    with patch.object(portfolio.parallel, 'solve', side_effect=emit_checkpoint):
        for callback in ('progress', 'on_incumbent'):
            callback_error = IndexError(SIGNATURE)

            def fail_callback(_):
                raise callback_error

            with raises_original(callback_error):
                portfolio.solve(instance, root=ROOT, max_seconds=2, **{callback: fail_callback})
        replay_error = IndexError(SIGNATURE)
        with patch.object(parallel, 'verify_bundle', side_effect=replay_error), raises_original(replay_error):
            portfolio.solve(instance, root=ROOT, max_seconds=2)

    tampered = incumbent.model_dump(mode='json')
    tampered['instance_hash'] = '0' * 64
    with patch.object(portfolio.parallel, 'solve') as delegate:
        try:
            portfolio.solve(instance, root=ROOT, max_seconds=2, warm_start=tampered)
        except ValueError as exc:
            assert 'exact instance' in str(exc)
        else:
            raise AssertionError('wrong-instance checkpoint accepted')
        assert not delegate.called

    tampered = incumbent.model_dump(mode='json')
    tampered['trajectories'][0]['start_position'] = [-1, -1]
    assert not verify_bundle(instance, tampered)['report']['executable']
    try:
        portfolio.solve(instance, root=ROOT, max_seconds=2, warm_start=tampered)
    except ValueError as exc:
        assert 'failed independent replay' in str(exc)
    else:
        raise AssertionError('checkpoint with broken trajectory accepted')

    for accounting_step in ('managed_paths', 'reserve', 'settle'):
        accounting_error = IndexError(SIGNATURE)
        with patch.object(solver_budget, accounting_step, side_effect=accounting_error), patch.object(
            portfolio.parallel, 'solve', side_effect=lambda *a, **kw: solve_stub(),
        ), raises_original(accounting_error):
            portfolio.solve(instance, root=ROOT, max_seconds=2)
    return {'unrecognized_native_errors': len(errors), 'replay_errors': 1, 'callback_errors': 2,
            'invalid_checkpoints': 2, 'ledger_errors': 3}


def check_continuation(instance, incumbent):
    stages = []
    checkpoints = []

    def rescue(*args, on_incumbent, **kwargs):
        stages.append('missions')
        on_incumbent(incumbent)
        fail_native()

    def local(*args, max_shift, **kwargs):
        stages.append(f'anchored_{max_shift}')
        if max_shift == 3:
            fail_native()
        return None, {'solver_seconds': 0.0, 'build_seconds': 0.0, 'status': 'UNKNOWN'}

    with patch.object(portfolio.parallel, 'solve', side_effect=fail_native), patch.object(
        parallel_missions, 'solve', side_effect=rescue,
    ), patch.object(portfolio.parallel_events, 'repair_mission_pattern', side_effect=local):
        recovered = portfolio.solve(instance, root=ROOT, max_iterations=1, max_seconds=3,
                                    policy='fixed_timing', on_incumbent=checkpoints.append)
    assert stages == ['missions', 'anchored_3', 'anchored_10']
    assert [pair for pair in ((row['stage'], row['incumbent_available']) for row in failures(recovered))] == [
        ('legacy_parallel', False), ('legacy_missions', True), ('anchored_event_repair', True),
    ]
    assert len(checkpoints) == 1 and verify_bundle(instance, recovered)['report']['executable']
    assert recovered.actions == incumbent.actions and recovered.trajectories == incumbent.trajectories
    assert recovered.objective == incumbent.objective and recovered.movement_objective == incumbent.movement_objective
    assert recovered.status == 'FEASIBLE' and not recovered.lexicographic_optimal and not recovered.optimization_passes
    resume_path = OUTPUT / 'checkpoint.json'
    resume_path.write_text(checkpoints[0].model_dump_json(indent=2))
    resumed = portfolio.solve(instance, root=ROOT, max_seconds=0, warm_start=document(resume_path))
    assert resumed.actions == recovered.actions and resumed.trajectories == recovered.trajectories
    assert verify_bundle(instance, resumed)['report']['executable']

    with patch.object(portfolio.parallel, 'solve', side_effect=fail_native), patch.object(
        parallel_missions, 'solve', side_effect=fail_native,
    ):
        code, stdout, stderr, out = run_cli('spatial-portfolio', 'cold_unknown', '--routing-seconds', '2')
    assert code == 4 and not stderr
    summary = json.loads(stdout)
    cold = SpatialSolution.model_validate(document(out / 'plan.json'))
    assert cold.status == summary['status'] == 'UNKNOWN' and not summary['executable']
    assert cold.diagnostics == [summary['stop_reason']] == ['SOLVER_FAILURE']
    assert cold.objective is None and cold.movement_objective is None and cold.best_bound is None
    assert not cold.actions and not cold.trajectories and not cold.assignments
    assert not (out / 'spatial_bundle.json').exists() and not (out / 'incumbent.json').exists()
    assert not document(out / 'makespan_certificate.json')['gap']
    return {'warm_stages_after_initial_error': stages, 'resumed_replayed': True, 'cold_status': cold.status,
            'cold_cli_exit': code}


def check_cli_bound():
    checkpoint = str(OUTPUT / 'checkpoint.json')
    options = ('--routing-seconds', '0', '--warm-start', checkpoint)

    def native_error(solver, _model):
        assert solver.parameters.num_search_workers == 1
        raise IndexError(SIGNATURE)

    for profile in ('spatial-parallel', 'spatial-missions'):
        with patch.object(cp_model.CpSolver, 'solve', autospec=True, side_effect=native_error):
            for suffix, mode in (('search', ('--routing-seconds', '2')),
                                 ('bound', ('--routing-seconds', '0', '--bound-seconds', '0.2'))):
                try:
                    run_cli(profile, f'{profile}_{suffix}', *mode)
                except IndexError as exc:
                    assert exc.args == (SIGNATURE,)
                else:
                    raise AssertionError(f'{profile} absorbed its {suffix} exception')

    with patch.object(cp_model.CpSolver, 'solve', autospec=True, side_effect=native_error):
        code, stdout, stderr, out = run_cli('spatial-portfolio', 'bound_failure', *options,
                                           '--bound-seconds', '0.2')
    assert code == 0 and not stderr
    result = json.loads(stdout)
    assert result['status'] == 'FEASIBLE' and result['executable']
    certificate = document(out / 'makespan_certificate.json')
    failure, = result['solver_failures']
    assert certificate['solver_failure'] == failure
    assert failure['stage'] == 'makespan_relaxation' and failure['detail'] == SIGNATURE
    assert certificate['lower_bound'] is None and certificate['gap'] is None
    accepted = reproduce_executable_bundle(document(out / 'spatial_bundle.json'))
    assert accepted['report']['plan_hash'] == certificate['plan_hash']

    accounting_error = ValueError('independent test of bound ledger failure')
    with patch.object(solver_budget, 'reserve', side_effect=accounting_error):
        code, stdout, stderr, out = run_cli('spatial-portfolio', 'bound_ledger_failure', *options,
                                            '--bound-seconds', '0.2')
    assert code == 2 and not stdout
    assert json.loads(stderr) == {'error': 'ValueError', 'detail': str(accounting_error)}
    assert not (out / 'makespan_certificate.json').exists()
    assert reproduce_executable_bundle(document(out / 'spatial_bundle.json'))['report']['executable']

    unrelated_index_error = IndexError(SIGNATURE)
    with patch.object(parallel_bounds, 'analytic_bound', side_effect=unrelated_index_error):
        with raises_original(unrelated_index_error):
            run_cli('spatial-portfolio', 'bound_analytic_failure', *options)

    code, stdout, stderr, out = run_cli('spatial-portfolio', 'bound_normal', *options,
                                       '--bound-seconds', '0.2')
    assert code == 0 and not stderr and 'solver_failures' not in json.loads(stdout)
    ordinary = document(out / 'makespan_certificate.json')
    assert ordinary['lower_bound']['status'] == 'BOUND' and ordinary['gap']['gap'] >= 0
    assert 'solver_failure' not in ordinary and ordinary['lower_bound']['solver']['invoked']
    return {'legacy_profiles': ['spatial-parallel', 'spatial-missions'], 'optional_failure_stays_executable': True,
            'optional_bound_ledger_error_cli_exit': 2, 'analytic_error_propagated': True,
            'ordinary_bound_gap': ordinary['gap']['gap']}


def check_scope_ownership():
    def get_error(*, expected_scope):
        try:
            fail_native()
        except solver_budget.RecoverableSolverError as error:
            assert error.scope is expected_scope
            assert type(error.__cause__) is IndexError and error.__cause__.args == (SIGNATURE,)
            return error

    with solver_budget.recoverable_solver_errors() as outer_scope:
        with solver_budget.recoverable_solver_errors() as inner_scope:
            assert inner_scope is not outer_scope and inner_scope is not None
            foreign_error = get_error(expected_scope=inner_scope)
        expected = IndexError(SIGNATURE)
        with solver_budget.recoverable_solver_errors(enabled=False) as disabled_scope:
            assert disabled_scope is None
            with raises_original(expected):
                solve_stub(error=expected)
        assert get_error(expected_scope=outer_scope) is not foreign_error

    def nested_relaxation(*args, **kwargs):
        with solver_budget.recoverable_solver_errors():
            fail_native()

    with patch.object(parallel_bounds, 'relaxation_bound', side_effect=nested_relaxation):
        code, stdout, stderr, out = run_cli('spatial-portfolio', 'bound_foreign_failure',
                                            '--routing-seconds', '0', '--warm-start', str(OUTPUT / 'checkpoint.json'),
                                            '--bound-seconds', '0.2')
    assert code == 2 and not stdout
    assert json.loads(stderr) == {'error': 'RecoverableSolverError', 'detail': SIGNATURE}
    assert not (out / 'makespan_certificate.json').exists()
    assert reproduce_executable_bundle(document(out / 'spatial_bundle.json'))['report']['executable']
    return {'scope_identity_is_unique': True, 'outer_scope_restored': True, 'nested_bound_error_cli_exit': 2}


def main():
    seed = document(SOURCE)
    assert reproduce_executable_bundle(seed)['report']['executable']
    OUTPUT.mkdir(exist_ok=True)
    INSTANCE.write_text(json.dumps(seed['instance'], indent=2) + '\n')
    instance = load_instance(INSTANCE)
    checked_in = load_instance(ROOT / 'instances/tiny/parallel_static_blocker.json')
    compiled = checked_in.model_dump(mode='json')
    compiled['solver_config']['max_time_seconds'] = instance.solver_config.max_time_seconds
    assert Instance.model_validate(compiled).content_hash() == instance.content_hash()
    assert instance.solver_config.workers == 1
    incumbent = SpatialSolution.model_validate(seed['plan'])
    results = {'reviewed_commit': REVIEWED[ROOT.name][0], 'reviewed_snapshot': REVIEWED[ROOT.name][1],
               'archive': authenticate_archive(instance, incumbent),
               'propagation': check_nonmatching_errors(instance, incumbent),
               'continuation': check_continuation(instance, incumbent),
               'cli_and_bound': check_cli_bound()}
    if ROOT.name == 'final_v1':
        from check_callback_boundary import main as check_callback

        results['scope_ownership'] = check_scope_ownership()
        results['callback_scope'] = {'default': check_callback([]), 'own_scope': check_callback(['--explicit'])}
    print(json.dumps(results, indent=2))
    (OUTPUT / 'verification_results.json').write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
