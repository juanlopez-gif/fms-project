"""P12-T05: coherent labels across plan.json, spatial_report.json, metrics.json, certificate and CLI."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fms.cli import main as cli
from fms.domain.schemas import load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.solver_budget import budgeted_solve
from fms.routing import parallel, parallel_bounds, portfolio
from fms.simulation import spacetime_replay
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import plan_digest
from fms.visualization.metrics import bundle_metrics, metrics

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances/tiny/parallel_static_blocker_d05.json'
UNATTESTED = {'valid': None, 'executable': False, 'scope': 'FLEET_SPATIAL', 'violations': [], 'piece_states': []}


@pytest.fixture(scope='module')
def solved():
    instance = load_instance(INSTANCE)
    plan = portfolio.solve(instance, root=ROOT, max_seconds=8, max_iterations=3)
    assert plan.status == 'FEASIBLE'
    assert verify_bundle(instance, plan)['report']['executable']
    return instance, plan


def _attested(plan):
    data = plan.model_dump(mode='json')
    data['execution_profile'] = 'SPATIOTEMPORAL_VALIDATED'
    data['validation_report'] = dict(data['validation_report'], valid=True, executable=True,
                                     scope='FLEET_SPATIAL', violations=[])
    return data


def _forged(plan):
    forged = _attested(plan)
    sinks = [i for i, a in enumerate(forged['actions']) if a['type'] == 'D_sink']
    del forged['actions'][sinks[-1]]
    return forged


def _solve_cli(solved, tmp_path, *extra):
    warm = tmp_path / 'warm.json'
    warm.write_text(solved[1].model_dump_json())
    out = tmp_path / 'out'
    code = cli(['solve', '--profile', 'spatial-portfolio', '--instance', str(INSTANCE), '--routing-seconds', '0',
                '--warm-start', str(warm), '--out', str(out), *extra])
    return code, out


# (a) domain rules for the attestation
def test_domain_accepts_consistent_attestation(solved):
    plan = SpatialSolution.model_validate(_attested(solved[1]))
    assert plan.execution_profile == 'SPATIOTEMPORAL_VALIDATED' and plan.validation_report.executable is True
    default = SpatialSolution.model_validate(solved[1].model_dump(mode='json'))
    assert default.execution_profile == 'TEMPORAL_RELAXATION' and default.validation_report.executable is False


@pytest.mark.parametrize('case', ['profile_without_executable', 'executable_without_valid',
                                  'executable_with_relaxation_profile', 'executable_with_violations',
                                  'executable_with_valid_false'])
def test_domain_refuses_contradictory_attestation(solved, case):
    bad = _attested(solved[1])
    if case == 'profile_without_executable':
        bad['validation_report']['executable'] = False
    elif case == 'executable_without_valid':
        bad['validation_report']['valid'] = None
    elif case == 'executable_with_relaxation_profile':
        bad['execution_profile'] = 'TEMPORAL_RELAXATION'
    elif case == 'executable_with_violations':
        bad['validation_report']['violations'] = [{'code': 'X'}]
    else:
        bad['validation_report']['valid'] = False
    with pytest.raises(ValueError):
        SpatialSolution.model_validate(bad)


def test_domain_keeps_heuristic_rules_with_attestation(solved):
    bad = _attested(solved[1])
    bad['solver_invoked'] = True
    with pytest.raises(ValueError, match='heuristic cannot inherit optimization certificates'):
        SpatialSolution.model_validate(bad)


# (b) identity excludes the attestation only
def test_plan_digest_ignores_attestation_but_not_logic(solved):
    plan = solved[1].model_dump(mode='json')
    attested = _attested(solved[1])
    bare = dict(deepcopy(attested), execution_profile='TEMPORAL_RELAXATION', validation_report=UNATTESTED)
    assert plan_digest(plan) == plan_digest(attested) == plan_digest(bare)
    assert plan_digest(_forged(solved[1])) != plan_digest(plan)
    shifted = deepcopy(attested)
    shifted['objective'] += 1
    assert plan_digest(shifted) != plan_digest(attested)


# (c) the attestation is never trusted
def test_forged_attestation_is_rejected_by_verify_bundle_and_cli(solved, tmp_path):
    instance, plan = solved
    forged = _forged(plan)
    try:
        rejected = verify_bundle(instance, forged)['report']['executable'] is False
    except ValueError:
        rejected = True
    assert rejected
    path = tmp_path / 'forged.json'
    path.write_text(json.dumps(forged))
    assert cli(['verify', '--instance', str(INSTANCE), '--plan', str(path)]) != 0


def test_attested_plan_validates_like_the_bare_plan(solved):
    instance, plan = solved
    attested = verify_bundle(instance, _attested(plan))['report']
    bare = verify_bundle(instance, plan)['report']
    assert attested['executable'] is bare['executable'] is True
    assert attested['plan_hash'] == bare['plan_hash'] and attested['trace_hash'] == bare['trace_hash']


# (d) CLI promotion: executable vs not executable
def test_cli_promotes_validated_plan_with_coherent_labels(solved, tmp_path, capsys):
    code, out = _solve_cli(solved, tmp_path, '--bound-seconds', '1')
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result['plan'] == str(out / 'plan.json') and not (out / 'unvalidated_plan.json').exists()
    plan = json.loads((out / 'plan.json').read_text())
    report = json.loads((out / 'spatial_report.json').read_text())
    met = json.loads((out / 'metrics.json').read_text())
    cert = json.loads((out / 'makespan_certificate.json').read_text())
    assert report['executable'] is True
    assert plan['execution_profile'] == report['execution_profile'] == 'SPATIOTEMPORAL_VALIDATED'
    assert plan['validation_report']['valid'] is True and plan['validation_report']['executable'] is True
    assert plan_digest(plan) == report['plan_hash'] == cert['plan_hash']
    SpatialSolution.model_validate(plan)
    assert met['geometry_validated'] is True and met['makespan'] == plan['objective'] == result['objective']
    assert result['best_bound'] == cert['lower_bound']['lower_bound_ticks']
    assert result['best_bound'] is not None and result['best_bound'] > 0
    assert result['gap'] == cert['gap']['gap'] and result['bound_source'] == 'makespan_certificate.json'
    assert result['bound_method'] == cert['lower_bound']['method']
    assert result['winning_stage'] == plan['metadata']['winning_stage'] == plan['metadata']['incumbent_history'][-1]['stage']
    assert result['cp_sat_invoked'] is plan['metadata']['cp_sat_invoked']
    assert result['solver_invoked'] is plan['solver_invoked'] is False


def test_cli_non_executable_plan_writes_only_unvalidated_plan(solved, tmp_path, monkeypatch, capsys):
    real = spacetime_replay.verify_bundle

    def refuse(instance, plan, *args, **kwargs):
        bundle = real(instance, plan, *args, **kwargs)
        bundle['report'].update(executable=False, status='SPATIAL_INVALID', geometry_validated=False,
                                execution_profile='TEMPORAL_RELAXATION')
        return bundle

    monkeypatch.setattr(spacetime_replay, 'verify_bundle', refuse)
    code, out = _solve_cli(solved, tmp_path)
    assert code == 4
    result = json.loads(capsys.readouterr().out)
    assert not (out / 'plan.json').exists()
    unvalidated = json.loads((out / 'unvalidated_plan.json').read_text())
    assert result['plan'] == str(out / 'unvalidated_plan.json') and result['executable'] is False
    assert unvalidated['execution_profile'] == 'TEMPORAL_RELAXATION'
    assert unvalidated['validation_report']['executable'] is False
    cert = json.loads((out / 'makespan_certificate.json').read_text())
    assert cert['plan_hash'] is None and cert['gap'] is None
    assert result['best_bound'] == cert['lower_bound']['lower_bound_ticks'] and result['gap'] is None


def _native_failure(*args, **kwargs):
    def fail(model):
        raise IndexError('absl::container_internal::raw_hash_map<>::at')
    return budgeted_solve(SimpleNamespace(parameters=SimpleNamespace(max_time_in_seconds=0.01), solve=fail), None)


def test_cli_bound_failure_prints_no_padding_bound(solved, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(parallel_bounds, 'relaxation_bound', _native_failure)
    code, out = _solve_cli(solved, tmp_path, '--bound-seconds', '1')
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    cert = json.loads((out / 'makespan_certificate.json').read_text())
    assert cert['lower_bound'] is None and result['executable'] is True
    assert result['best_bound'] is None and result['gap'] is None
    assert result['bound_source'] == 'makespan_certificate.json'


# (e) winning_stage and cp_sat_invoked in Search.finish
def test_search_finish_labels(solved):
    instance, plan = solved
    empty = parallel._Search(instance, plan.code_snapshot, 1.0, None)
    finished = empty.finish('NO_PLAN')
    assert finished.metadata['winning_stage'] is None and finished.metadata['cp_sat_invoked'] is False
    search = parallel._Search(instance, plan.code_snapshot, 1.0, None)
    assert search.evaluate(plan, 'synthetic_stage', {})
    finished = search.finish('DONE')
    assert finished.metadata['winning_stage'] == 'synthetic_stage'
    assert finished.metadata['cp_sat_invoked'] is False and finished.solver_invoked is False
    search.solver_seconds += 0.25
    assert search.finish('DONE').metadata['cp_sat_invoked'] is True
    fresh = parallel._Search(instance, plan.code_snapshot, 1.0, None)
    assert fresh.evaluate(SpatialSolution.model_validate(_attested(plan)), 'attested_warm_start', {})
    assert fresh.finish('DONE').execution_profile == 'TEMPORAL_RELAXATION'  # attestation never inherited


@pytest.mark.parametrize('profile', ['spatial-portfolio', 'spatial-missions'])
def test_promoted_plan_json_is_a_valid_warm_start(solved, tmp_path, profile):
    code, out = _solve_cli(solved, tmp_path)
    assert code == 0 and json.loads((out / 'plan.json').read_text())['validation_report']['executable'] is True
    assert cli(['solve', '--profile', profile, '--instance', str(INSTANCE), '--routing-seconds', '2',
                '--warm-start', str(out / 'plan.json'), '--out', str(tmp_path / 'warm_out')]) == 0


# (f) metrics follow the validator
def test_bundle_metrics_copies_geometry_validated(solved):
    instance, plan = solved
    bundle = verify_bundle(instance, plan)
    assert bundle_metrics(bundle)['geometry_validated'] is bundle['report']['geometry_validated'] is True
    assert metrics(bundle['trace'], bundle['trajectories'])['geometry_validated'] is False
