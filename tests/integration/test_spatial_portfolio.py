"""Portfolio resume semantics, route evidence and certificate boundaries."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.domain.spatial_solution import PORTFOLIO_SEARCH_METHOD, SpatialSolution
from fms.cli import main as cli
from fms.layout.evaluator import evaluate
from fms.orchestration.solver_budget import (
    ENV, RecoverableSolverError, budgeted_solve, recoverable_solver_errors, summary,
)
from fms.routing import parallel_bounds, portfolio
from fms.simulation.spacetime_replay import verify_bundle


ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances/tiny/parallel_static_blocker_d05.json'
NATIVE_ERROR = 'absl::container_internal::raw_hash_map<>::at'


def native_failure(*args, detail=NATIVE_ERROR, **kwargs):
    def fail(model):
        raise IndexError(detail)

    solver = SimpleNamespace(parameters=SimpleNamespace(max_time_in_seconds=0.01), solve=fail)
    return budgeted_solve(solver, None)


@pytest.fixture(scope='module')
def blocked_problem():
    instance = load_instance(INSTANCE)
    plan = portfolio.solve(instance, root=ROOT, max_seconds=8, max_iterations=3)
    assert plan.status == 'FEASIBLE'
    assert verify_bundle(instance, plan)['report']['executable']
    return instance, plan


def test_static_blocker_stays_occupied_and_route_detours(blocked_problem):
    instance, plan = blocked_problem
    assert plan.method == PORTFOLIO_SEARCH_METHOD
    assert (plan.objective, plan.movement_objective) == (14, 6)
    move = next(a for a in plan.actions if a.type == 'MOVE')
    data = [s for s in plan.trajectories if s.action_id == move.id]
    assert len(data) > 1
    idle = next(v for v in instance.vehicles if v.id != move.vehicle_id)
    keepout = [s for s in plan.trajectories if s.vehicle_id == idle.id]
    assert len(keepout) == 1 and keepout[0].start == 0 and keepout[0].end == instance.horizon
    assert list(keepout[0].start_position) == list(keepout[0].end_position) == list(idle.initial_position)
    assert not plan.lexicographic_optimal and plan.best_bound == 0


def test_zero_improvement_budget_retains_authenticated_checkpoint(blocked_problem):
    instance, saved = blocked_problem
    progress = []
    resumed = portfolio.solve(instance, root=ROOT, max_seconds=0, warm_start=saved, progress=progress.append)
    assert (resumed.objective, resumed.movement_objective) == (saved.objective, saved.movement_objective)
    assert progress[0]['stage'] == 'explicit_warm_start'
    assert verify_bundle(instance, resumed)['report']['executable']
    changed = Instance.model_validate({**instance.model_dump(), 'horizon': instance.horizon+1})
    with pytest.raises(ValueError, match='exact instance'):
        portfolio.solve(changed, root=ROOT, max_seconds=0, warm_start=saved)
    with pytest.raises(ValueError, match='cannot inherit optimization certificates'):
        SpatialSolution.model_validate({**resumed.model_dump(), 'status': 'OPTIMAL',
                                        'best_bound': resumed.objective, 'gap': 0})


def test_native_solver_boundary_preserves_legacy_exception_and_charges_lease(tmp_path, monkeypatch):
    ledger = tmp_path / 'solver.json'
    ledger.write_text(json.dumps(dict(schema_version='1', leases={}, limit_seconds=1.0,
                                      legacy_charge_seconds=0.0, measured_seconds=0.0)))
    monkeypatch.setenv(ENV, json.dumps([str(ledger)]))
    with pytest.raises(RecoverableSolverError) as failure, recoverable_solver_errors():
        native_failure()
    assert type(failure.value.__cause__) is IndexError
    assert failure.value.lease_id in json.loads(ledger.read_text())['leases']
    assert summary(ledger)['reserved_seconds'] == pytest.approx(0.01)
    assert summary(ledger)['measured_seconds'] == 0
    with pytest.raises(IndexError) as legacy:
        native_failure()
    assert type(legacy.value) is IndexError
    with pytest.raises(IndexError, match='unrecognized error'), recoverable_solver_errors():
        native_failure(detail='unrecognized error')


def test_delegated_solver_failure_returns_and_resumes_last_validated_plan(blocked_problem, monkeypatch):
    instance, saved = blocked_problem
    def delegate(*args, on_incumbent, **kwargs):
        on_incumbent(saved)
        native_failure()

    monkeypatch.setattr(portfolio.parallel, 'solve', delegate)
    monkeypatch.setattr(portfolio.parallel_events, 'repair_mission_pattern', native_failure)
    checkpoints = []
    plan = portfolio.solve(instance, max_seconds=2, max_iterations=1, policy='fixed_timing',
                           on_incumbent=checkpoints.append)
    failures = [row for row in plan.metadata['search_attempts'] if row.get('status') == 'SOLVER_FAILURE']
    assert {row['stage'] for row in failures} == {'legacy_parallel', 'anchored_event_repair'}
    assert all(row['incumbent_available'] for row in failures)
    assert verify_bundle(instance, plan)['report']['executable']
    resumed = portfolio.solve(instance, max_seconds=0, warm_start=checkpoints[-1])
    assert (resumed.actions, resumed.trajectories) == (plan.actions, plan.trajectories)


def test_mode_selection_reports_native_solver_failure(monkeypatch):
    operation = SimpleNamespace(id='operation', alternatives=[SimpleNamespace(machine_id='B')])
    job = SimpleNamespace(id='job', operations=[operation])
    plan = SimpleNamespace(assignments=[SimpleNamespace(operation_id='operation', machine_id='A')],
                           actions=[SimpleNamespace(type='D_sink', job_id='job', end=3)])
    search = SimpleNamespace(instance=SimpleNamespace(jobs=[job]), incumbent=plan, root=None,
                             attempts=[], neighborhood_keys=set())
    monkeypatch.setattr(portfolio.decomposed, 'production_seed', native_failure)
    portfolio._mode_choices(search, None, None, None, 0, 1.0)
    assert search.attempts[0]['stage'] == 'joint_mode_seed'
    assert search.attempts[0]['status'] == 'SOLVER_FAILURE'
    assert search.attempts[0]['mode'] == ('operation', 'B')


def test_cli_without_incumbent_reports_native_solver_failure(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(portfolio.parallel, 'solve', native_failure)
    monkeypatch.setattr(portfolio.parallel_missions, 'solve', native_failure)
    assert cli(['solve', '--profile', 'spatial-portfolio', '--instance', str(INSTANCE),
                '--routing-seconds', '2', '--out', str(tmp_path)]) == 4
    result = json.loads(capsys.readouterr().out)
    # P12-T05: without an incumbent there is no plan.json; the planner output is unvalidated_plan.json.
    assert not (tmp_path / 'plan.json').exists()
    plan = json.loads((tmp_path / 'unvalidated_plan.json').read_text())
    assert result['plan'] == str(tmp_path / 'unvalidated_plan.json')
    assert result['status'] == 'UNKNOWN' and result['stop_reason'] == 'SOLVER_FAILURE'
    assert plan['diagnostics'] == ['SOLVER_FAILURE'] and not plan['actions']
    assert {row['stage'] for row in result['solver_failures']} == {'legacy_parallel', 'legacy_missions'}


def test_layout_bound_failure_retains_replay_and_analytic_bound(tmp_path, monkeypatch):
    instance = load_instance(INSTANCE)
    config = dict(profile='spatial-portfolio', routing_seconds=8, bound_seconds=1)

    def fail_after_save(*args, **kwargs):
        [saved] = (tmp_path / 'evidence').glob('*/plan.json')
        assert json.loads(saved.read_text())['status'] == 'FEASIBLE'
        native_failure()

    monkeypatch.setattr(parallel_bounds, 'relaxation_bound', fail_after_save)
    result = evaluate(instance, config, ROOT, tmp_path)
    assert (result['status'], result['objective'], result['movement']) == ('FEASIBLE', 14, 6)
    assert result['solver_failures'][0]['stage'] == 'makespan_relaxation'
    assert 'additional_relaxation' not in result and 'additional_relaxation_gap' not in result
    assert result['makespan_certificate']['lower_bound_ticks'] <= result['objective']
    bundle = json.loads(Path(result['evidence']['bundle']['path']).read_text())
    assert verify_bundle(Instance.model_validate(bundle['instance']), bundle['plan'])['report']['executable']
    cached = evaluate(instance, config, ROOT, tmp_path)
    assert cached['cache_hit'] and cached['objective'] == result['objective']
    assert 'solver_failures' not in cached
    assert cached['original_execution']['solver_failures'] == result['solver_failures']


def test_layout_records_no_validated_incumbent_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(portfolio.parallel, 'solve', native_failure)
    monkeypatch.setattr(portfolio.parallel_missions, 'solve', native_failure)
    result = evaluate(load_instance(INSTANCE), dict(profile='spatial-portfolio', routing_seconds=2),
                      ROOT, tmp_path)
    assert result['status'] == 'UNKNOWN' and result['stop_reason'] == 'SOLVER_FAILURE'
    assert result['objective'] is None
    assert {row['stage'] for row in result['solver_failures']} == {'legacy_parallel', 'legacy_missions'}
    assert set(result['evidence']) == {'plan'}


@pytest.mark.parametrize('callback_failure', ['application', 'inherited_solver', 'explicit_solver'])
def test_exact_signature_outside_solver_is_not_recovered(blocked_problem, monkeypatch, callback_failure):
    instance, saved = blocked_problem
    def delegate(*args, on_incumbent, **kwargs):
        on_incumbent(saved)

    def fail_checkpoint(plan):
        if callback_failure == 'inherited_solver':
            native_failure()
        if callback_failure == 'explicit_solver':
            with recoverable_solver_errors():
                native_failure()
        raise IndexError(NATIVE_ERROR)

    monkeypatch.setattr(portfolio.parallel, 'solve', delegate)
    error = RecoverableSolverError if callback_failure == 'explicit_solver' else IndexError
    with pytest.raises(error, match='raw_hash_map'):
        portfolio.solve(instance, max_seconds=2, on_incumbent=fail_checkpoint)


def test_optional_cli_bound_failure_preserves_valid_plan(blocked_problem, tmp_path, monkeypatch, capsys):
    _, saved = blocked_problem
    warm = tmp_path / 'warm.json'
    warm.write_text(saved.model_dump_json())
    monkeypatch.setattr(parallel_bounds, 'relaxation_bound', native_failure)
    assert cli(['solve', '--profile', 'spatial-portfolio', '--instance', str(INSTANCE),
                '--routing-seconds', '0', '--bound-seconds', '1', '--warm-start', str(warm),
                '--out', str(tmp_path / 'out')]) == 0
    result = json.loads(capsys.readouterr().out)
    certificate = json.loads((tmp_path / 'out/makespan_certificate.json').read_text())
    assert result['executable'] and result['status'] == 'FEASIBLE'
    assert result['solver_failures'][0]['stage'] == 'makespan_relaxation'
    assert certificate['lower_bound'] is None and certificate['gap'] is None
    assert certificate['solver_failure']['status'] == 'SOLVER_FAILURE'


def test_arm_conflict_selects_only_occupants_at_half_open_boundary():
    arm = {'kind': 'arm', 'id': 'shared'}
    actions = [
        dict(id='finished', start=3, end=6, resources=[arm]),
        dict(id='first', start=4, end=7, resources=[arm]),
        dict(id='second', start=6, end=8, resources=[arm]),
        dict(id='other', start=4, end=7, resources=[{'kind': 'arm', 'id': 'other'}]),
    ]
    issue = dict(code='ARM_CAPACITY', resource_id='shared', timestamp=6)
    assert portfolio._arm_conflict(actions, [issue]) == ('shared', 6, actions[1:3])
    assert portfolio._arm_conflict(actions, [{**issue, 'timestamp': 7}]) is None
