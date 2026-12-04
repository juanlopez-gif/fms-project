import json
from pathlib import Path
import sys
import pytest
from pydantic import ValidationError
from fms.orchestration.schemas import Budget, Decision, ExecutionReport, ReviewReport, TaskSpec
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import locked
from fms.orchestration.supervisor import GateError, Supervisor


@pytest.fixture
def setup(tmp_path):
    (tmp_path / "code.py").write_text("x = 1\n")
    supervisor = Supervisor(tmp_path)
    supervisor.initialize()
    task = TaskSpec(task_id="t", phase_id="P0", requirement_ids=["P0"], dependencies=[], scope="test supervisor",
                    acceptance_checks=["test"], snapshot_base=snapshot(tmp_path), planner_session_id="planner", idempotency_key="t")
    supervisor.submit_task(task)
    supervisor.decide(Decision(task_id="t", decision_id="d", decider_session_id="decisor", selected_alternative="a",
                               alternatives=["a"], rationale="bounded", assumptions=[]))
    supervisor.begin("t")
    return supervisor, task


def receipt(s, session, success=True):
    return s.run_check([sys.executable, "-c", "print('check executed')" if success else "raise SystemExit(1)"], session)


def execution(s):
    c = receipt(s, "executor")
    report = ExecutionReport(task_id="t", executor_session_id="executor", snapshot=snapshot(s.root),
                             changed_files=["code.py"], commands=[c["id"]], exit_codes=[0], artifacts=[c["artifact"]], unresolved_items=[])
    s.record_execution(report)
    return report


def review(s, role, number, verdict="pass"):
    session = f"{role}-{number}"
    c = receipt(s, session)
    report = ReviewReport(task_id="t", reviewer_session_id=session, role=role, snapshot=snapshot(s.root), verdict=verdict,
                          checks_executed=[c["id"]], findings=[], evidence_paths=[c["artifact"]], backend_kind="host")
    s.submit_review(report, number)
    return report


def clean_rounds(s):
    for number in (1, 2):
        for role in ("math_verifier", "simulation_verifier"):
            review(s, role, number)


def test_two_rounds_and_global_fail_closed(setup):
    s, _ = setup
    execution(s)
    with pytest.raises(GateError):
        s.accept("t")
    clean_rounds(s)
    s.accept("t")
    assert s.status()["phases"]["P0"] == "accepted"
    assert s.acceptance()["completed"] is False


def test_idempotency(setup):
    s, task = setup
    assert s.submit_task(task)["attempts"] == 1
    altered = task.model_copy(update={"scope": "changed"})
    with pytest.raises(GateError, match="idempotency"):
        s.submit_task(altered)


def test_crash_resume_preserves_task_without_rerun(setup):
    s, _ = setup
    resumed = Supervisor(s.root).resume()
    assert resumed["tasks"]["t"]["status"] == "failed_infrastructure"
    assert resumed["tasks"]["t"]["attempts"] == 1
    s.begin("t")
    assert s.status()["tasks"]["t"]["attempts"] == 2


def test_stale_review_and_changed_acceptance(setup):
    s, _ = setup
    execution(s)
    old = review(s, "math_verifier", 1)
    (s.root / "code.py").write_text("x = 2\n")
    with pytest.raises(GateError, match="stale"):
        s.submit_review(old, 1)
    s.resume()
    assert s.status()["tasks"]["t"]["status"] == "changes_requested"
    assert not s.acceptance()["completed"]


def test_missing_artifact_and_failed_test(setup):
    s, _ = setup
    c = receipt(s, "executor", False)
    report = ExecutionReport(task_id="t", executor_session_id="executor", snapshot=snapshot(s.root), changed_files=[],
                             commands=[c["id"]], exit_codes=[0], artifacts=[c["artifact"]], unresolved_items=[])
    with pytest.raises(GateError, match="successfully"):
        s.record_execution(report)
    c = receipt(s, "executor")
    report = report.model_copy(update={"commands": [c["id"]], "artifacts": ["absent"]})
    with pytest.raises(GateError, match="missing"):
        s.record_execution(report)


def test_review_conflict_prevents_acceptance(setup):
    s, _ = setup
    execution(s)
    review(s, "math_verifier", 1)
    review(s, "simulation_verifier", 1, "changes")
    with pytest.raises(GateError):
        s.accept("t")
    assert s.status()["tasks"]["t"]["status"] == "changes_requested"


def test_text_approval_and_invalid_json_rejected():
    with pytest.raises(ValidationError):
        ReviewReport.model_validate_json('{"verdict":"pass"}')
    with pytest.raises(ValidationError):
        ReviewReport.model_validate_json('not JSON')


def test_reused_session_rejected(setup):
    s, _ = setup
    execution(s)
    report = review(s, "math_verifier", 1)
    with pytest.raises(GateError, match="new session"):
        s.submit_review(report.model_copy(update={"role": "simulation_verifier"}), 1)


def test_budget_exhaustion(tmp_path):
    s = Supervisor(tmp_path, Budget(max_agent_calls=0))
    s.initialize()
    with pytest.raises(GateError, match="budget"):
        s.run_check([sys.executable, "-c", "print('no')"], "x")
    assert not s.acceptance()["completed"]


def test_lock(tmp_path):
    with locked(tmp_path / "state"):
        with pytest.raises(RuntimeError, match="lock"):
            Supervisor(tmp_path).initialize()


def test_evidence_tamper(setup):
    s, _ = setup
    e = execution(s)
    clean_rounds(s)
    (s.root / e.artifacts[0]).write_text("fabricated")
    with pytest.raises(GateError, match="changed"):
        s.accept("t")


def test_snapshot_excludes_env_state_but_not_sources(tmp_path):
    (tmp_path / "source.py").write_text("hello")
    before = snapshot(tmp_path)
    env = tmp_path / ".venv-clean"
    env.mkdir()
    (env / "python").symlink_to(sys.executable)
    assert snapshot(tmp_path) == before
    (tmp_path / "source.py").write_text("changed")
    assert snapshot(tmp_path) != before


def test_begin_invalidates_stale_prerequisite_without_resume(setup):
    # A1-002 / B1-STALE-DEPENDENCY: caller need not remember resume().
    s, _ = setup
    execution(s)
    clean_rounds(s)
    s.accept('t')
    (s.root / 'code.py').write_text('x = 2\n')
    next_task = TaskSpec(task_id='next', phase_id='P1', requirement_ids=['P1'], dependencies=['t'],
                         scope='next phase', acceptance_checks=['test'], snapshot_base=snapshot(s.root),
                         planner_session_id='planner-next', idempotency_key='next')
    s.submit_task(next_task)
    s.decide(Decision(task_id='next', decision_id='d-next', decider_session_id='decisor-next',
                      selected_alternative='a', alternatives=['a'], rationale='bounded', assumptions=[]))
    with pytest.raises(GateError, match='earlier phases'):
        s.begin('next')
    # Invalidation must survive the rejected transition and process reconstruction.
    state = Supervisor(s.root).status()
    assert state['tasks']['t']['status'] == 'changes_requested'
    assert state['phases']['P0'] == 'changes_requested'
    assert state['tasks']['next']['status'] == 'ready'
    assert state['tasks']['next']['attempts'] == 0
    assert not s.acceptance()['completed']


def test_begin_allows_valid_unchanged_prerequisite(setup):
    s, _ = setup
    execution(s)
    clean_rounds(s)
    s.accept('t')
    next_task = TaskSpec(task_id='next', phase_id='P1', requirement_ids=['P1'], dependencies=['t'],
                         scope='next phase', acceptance_checks=['test'], snapshot_base=snapshot(s.root),
                         planner_session_id='planner-next', idempotency_key='next')
    s.submit_task(next_task)
    s.decide(Decision(task_id='next', decision_id='d-next', decider_session_id='decisor-next',
                      selected_alternative='a', alternatives=['a'], rationale='bounded', assumptions=[]))
    s.begin('next')
    assert s.status()['tasks']['next']['status'] == 'running'


def register_task(s, task_id, phase='P1', dependencies=None):
    task = TaskSpec(task_id=task_id, phase_id=phase, requirement_ids=[phase], dependencies=dependencies or [],
                    scope='regression work', acceptance_checks=['test'], snapshot_base=snapshot(s.root),
                    planner_session_id='planner-'+task_id, idempotency_key=task_id)
    s.submit_task(task)
    return task


def decide_task(s, task_id):
    s.decide(Decision(task_id=task_id, decision_id='d-'+task_id, decider_session_id='decisor-'+task_id,
                      selected_alternative='a', alternatives=['a'], rationale='bounded', assumptions=[]))


def test_new_pending_task_reopens_accepted_phase(setup):
    # P0-A2-001: phase gate derives from every task, never a cached label.
    s, _ = setup
    execution(s)
    clean_rounds(s)
    s.accept('t')
    register_task(s, 'unfinished', phase='P0')
    assert s.status()['phases']['P0'] == 'pending'
    register_task(s, 'next', dependencies=['t'])
    decide_task(s, 'next')
    with pytest.raises(GateError, match='earlier phases'):
        s.begin('next')
    assert s.status()['tasks']['next']['attempts'] == 0


@pytest.mark.parametrize('kind', ['execution', 'review'])
@pytest.mark.parametrize('mutation', ['delete', 'modify'])
@pytest.mark.parametrize('transition', ['accept', 'begin_dependent'])
def test_all_required_artifacts_rechecked_at_every_gate(setup, kind, mutation, transition):
    # B2-MISSING-EXECUTION-EVIDENCE and symmetric review integrity checks.
    s, _ = setup
    artifact = s.root / 'artifacts' / 'deliverable.txt'
    artifact.parent.mkdir(exist_ok=True)
    artifact.write_text('required evidence')
    if kind == 'execution':
        c = receipt(s, 'executor')
        report = ExecutionReport(task_id='t', executor_session_id='executor', snapshot=snapshot(s.root),
                                 changed_files=['code.py'], commands=[c['id']], exit_codes=[0],
                                 artifacts=[c['artifact'], 'artifacts/deliverable.txt'], unresolved_items=[])
        s.record_execution(report)
        clean_rounds(s)
    else:
        execution(s)
        for number in (1, 2):
            for role in ('math_verifier', 'simulation_verifier'):
                sid = f'{role}-{number}'
                c = receipt(s, sid)
                s.submit_review(ReviewReport(task_id='t', reviewer_session_id=sid, role=role,
                    snapshot=snapshot(s.root), verdict='pass', checks_executed=[c['id']], findings=[],
                    evidence_paths=[c['artifact'], 'artifacts/deliverable.txt'], backend_kind='host'), number)
    if transition == 'begin_dependent':
        s.accept('t')
        register_task(s, 'next', dependencies=['t'])
        decide_task(s, 'next')
    if mutation == 'delete':
        artifact.unlink()
    else:
        artifact.write_text('changed evidence')
    if transition == 'accept':
        with pytest.raises(GateError, match='evidence'):
            s.accept('t')
    else:
        with pytest.raises(GateError, match='earlier phases'):
            s.begin('next')
    assert s.status()['tasks']['t']['status'] != 'accepted'
    assert s.status()['phases']['P0'] != 'accepted'


def test_nonpassing_review_can_record_failed_check(setup):
    s, _ = setup
    execution(s)
    c = receipt(s, 'negative-reviewer', success=False)
    report = ReviewReport(task_id='t', reviewer_session_id='negative-reviewer', role='math_verifier',
                           snapshot=snapshot(s.root), verdict='changes', checks_executed=[c['id']],
                           findings=[], evidence_paths=[c['artifact']], backend_kind='host')
    s.submit_review(report, 1)
    assert s.status()['tasks']['t']['status'] == 'changes_requested'
    with pytest.raises(GateError):
        s.accept('t')


def test_pass_cannot_hide_failed_review_check(setup):
    s, _ = setup
    execution(s)
    c = receipt(s, 'negative-reviewer', success=False)
    report = ReviewReport(task_id='t', reviewer_session_id='negative-reviewer', role='math_verifier',
                           snapshot=snapshot(s.root), verdict='pass', checks_executed=[c['id']],
                           findings=[], evidence_paths=[c['artifact']], backend_kind='host')
    with pytest.raises(GateError, match='successfully'):
        s.submit_review(report, 1)


def complete_synthetic_task(s, task_id):
    """Test-fixture receipts exercise gates, not real project agent evidence."""
    sid = 'executor-' + task_id
    c = receipt(s, sid)
    s.record_execution(ExecutionReport(task_id=task_id, executor_session_id=sid, snapshot=snapshot(s.root),
        changed_files=['code.py'], commands=[c['id']], exit_codes=[0], artifacts=[c['artifact']], unresolved_items=[]))
    for number in (1, 2):
        for role in ('math_verifier', 'simulation_verifier'):
            reviewer = f'{task_id}-{role}-{number}'
            c = receipt(s, reviewer)
            s.submit_review(ReviewReport(task_id=task_id, reviewer_session_id=reviewer, role=role,
                snapshot=snapshot(s.root), verdict='pass', checks_executed=[c['id']], findings=[],
                evidence_paths=[c['artifact']], backend_kind='host'), number)
    s.accept(task_id)


def test_reopened_prior_phase_invalidates_accepted_descendant(setup):
    s, _ = setup
    complete_synthetic_task(s, 't')
    register_task(s, 'next', dependencies=['t'])
    decide_task(s, 'next')
    s.begin('next')
    complete_synthetic_task(s, 'next')
    assert s.status()['phases']['P1'] == 'accepted'
    register_task(s, 'unfinished', phase='P0')
    state = s.status()
    assert state['phases']['P0'] == 'pending'
    assert state['tasks']['next']['status'] == 'changes_requested'
    assert state['phases']['P1'] == 'changes_requested'


def test_same_phase_explicit_pending_dependency_blocks_begin(setup):
    s, _ = setup
    complete_synthetic_task(s, 't')
    register_task(s, 'unfinished', phase='P0')
    register_task(s, 'dependent', phase='P0', dependencies=['unfinished'])
    decide_task(s, 'dependent')
    with pytest.raises(GateError, match='dependency'):
        s.begin('dependent')
    assert s.status()['tasks']['dependent']['attempts'] == 0


@pytest.mark.parametrize('value', [True, False, 1.0, '1'])
def test_budget_unit_concurrency_requires_actual_integer(value):
    with pytest.raises(ValidationError):
        Budget(concurrency=value)
    assert Budget(concurrency=1).concurrency == 1


def test_real_invocation_revalidates_accepted_predecessor_on_every_new_key(setup):
    from fms.orchestration.backend import CommandBackend
    s, _ = setup
    execution(s)
    clean_rounds(s)
    s.accept("t")
    backend = CommandBackend([sys.executable, "-c", "print('{}')"])
    with pytest.raises(GateError, match="not eligible"):
        s.invoke(backend, "executor", "t", {})
    child = TaskSpec(task_id="dependent", phase_id="P1", requirement_ids=["P1"], dependencies=["t"],
                     scope="test live dependency", acceptance_checks=["local"], snapshot_base=snapshot(s.root),
                     planner_session_id="planner-next", idempotency_key="dependent")
    s.submit_task(child)
    s.decide(Decision(task_id="dependent", decision_id="d2", decider_session_id="decisor-next", selected_alternative="a",
                      alternatives=["a"], rationale="bounded", assumptions=[]))
    first = s.invoke(backend, "executor", "dependent", {"invocation_key":"one"})
    (s.root/"code.py").write_text("changed = True\n")
    with pytest.raises(GateError, match="earlier phases|dependency"):
        s.invoke(backend, "executor", "dependent", {"invocation_key":"two"})
    assert s.invoke(backend, "executor", "dependent", {"invocation_key":"one"}) == first
    assert s.status()["resources"]["provider_agent_calls"] == 1
    assert s.status()["phases"]["P0"] == "changes_requested"
