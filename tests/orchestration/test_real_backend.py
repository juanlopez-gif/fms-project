"""Synthetic transport tests do not claim real provider execution."""
import json
from pathlib import Path
import sys
import pytest
from fms.orchestration.codex_backend import CodexBackend
from fms.orchestration.backend import BackendUnavailable, ReplayBackend
from fms.orchestration.supervisor import Supervisor,GateError
from fms.orchestration.schemas import Budget,TaskSpec
from fms.orchestration.snapshot import snapshot


def events(exit_code=0):
    return '\n'.join(json.dumps(e) for e in [
        {'type':'thread.started','thread_id':'actual-event-thread'},
        {'type':'item.completed','item':{'id':'item0','type':'command_execution','command':'python3 -B check.py','exit_code':exit_code,'aggregated_output':'check'}},
        {'type':'turn.completed','usage':{'input_tokens':12,'output_tokens':4}}])


def test_provider_event_provenance_and_invalid_json():
    session,usage,checks=CodexBackend.parse_events(events())
    assert session=='actual-event-thread' and checks[0]['session_id']==session and usage['output_tokens']==4
    for raw in ['{}',events()+'\n'+json.dumps({'type':'thread.started','thread_id':'reused'}),events().replace('command_execution','agent_message')]:
        with pytest.raises(BackendUnavailable):CodexBackend.parse_events(raw)


def setup_supervisor(tmp_path):
    s=Supervisor(tmp_path,Budget(max_agent_calls=10));s.initialize()
    s.submit_task(TaskSpec(task_id='t',phase_id='P0',requirement_ids=['x'],dependencies=[],scope='fixture',acceptance_checks=['x'],snapshot_base=snapshot(tmp_path),planner_session_id='p',idempotency_key='t'))
    return s


def test_invocation_idempotency_and_host_accounting(tmp_path):
    s=setup_supervisor(tmp_path)
    ledger=tmp_path/'state/host_session_usage.json'
    ledger.write_text(json.dumps({'agent_turns_total':3,'sessions_and_turns':{'p':2,'e':1}}))
    backend=ReplayBackend([{'value':42}])
    result=s.invoke(backend,'executor','t',{'invocation_key':'once'})
    assert s.invoke(backend,'executor','t',{'invocation_key':'once'})==result
    assert s.status()['resources']['agent_calls']==4
    ledger.write_text(json.dumps({'agent_turns_total':4,'sessions_and_turns':{'p':2,'e':2}}))
    assert s.status()['resources']['agent_calls']==5
    assert s.status()['resources']['agent_calls']==5
    with pytest.raises(GateError,match='different request'):s.invoke(backend,'executor','t',{'invocation_key':'once','different':True})
    ledger.write_text(json.dumps({'agent_turns_total':3,'sessions_and_turns':{'p':2,'e':1}}))
    with pytest.raises(GateError,match='decreased'):s.status()


def test_invocation_recovery_reconciles_durable_result(tmp_path):
    s=setup_supervisor(tmp_path)
    class Interrupted:
        kind='test'
        def run(self,role,task,context,budget):
            from fms.orchestration.state import atomic_json
            atomic_json(Path(context['result_path']),{'invocation_id':context['invocation_id'],'request_hash':context['request_hash'],'value':'durable'})
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):s.invoke(Interrupted(),'executor','t',{'invocation_key':'interrupted'})
    result=s.invoke(Interrupted(),'executor','t',{'invocation_key':'interrupted'})
    assert result['value']=='durable' and s.status()['resources']['agent_calls']==1


def test_uncertain_provider_is_not_repeated(tmp_path):
    s=setup_supervisor(tmp_path)
    class Interrupted:
        kind='test'
        def run(self,*args):raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):s.invoke(Interrupted(),'executor','t',{'invocation_key':'interrupted'})
    with pytest.raises(GateError,match='uncertain'):s.invoke(Interrupted(),'executor','t',{'invocation_key':'interrupted'})
    assert s.status()['resources']['agent_calls']==1


def test_remaining_wall_is_passed_to_backend(tmp_path):
    import time
    s=setup_supervisor(tmp_path)
    class Capture:
        kind='test'
        def run(self,role,task,context,budget):
            assert 0 < budget.max_wall_time <= 0.5
            return {'bounded':True}
    s.invoke(Capture(),'executor','t',{'timeout':0.5})


def test_nested_status_check_does_not_deadlock(tmp_path):
    s=setup_supervisor(tmp_path)
    script='from pathlib import Path; from fms.orchestration.supervisor import Supervisor; s=Supervisor(Path.cwd()); s.resume(); print(s.status()["status"])'
    receipt=s.run_check([sys.executable,'-c',script],'nested',timeout=5)
    assert receipt['status']=='finished' and receipt['exit_code']==0


def test_nested_second_check_is_blocked(tmp_path):
    s=setup_supervisor(tmp_path)
    script='from pathlib import Path; from fms.orchestration.supervisor import Supervisor; import sys; Supervisor(Path.cwd()).run_check([sys.executable,"-c","print(1)"],"nested")'
    receipt=s.run_check([sys.executable,'-c',script],'outer',timeout=5)
    assert receipt['exit_code']!=0 and 'another command lease' in (tmp_path/receipt['artifact']).read_text()


def test_runtime_replay_or_boolean_cannot_qualify(tmp_path):
    from fms.orchestration.runtime_cycle import validate_cycle
    s=setup_supervisor(tmp_path)
    with pytest.raises(ValueError):validate_cycle(s,s.status(),{'status':'REAL_CYCLE_VERIFIED','stage':4,'snapshot':snapshot(tmp_path),'results':[],'invocation_keys':[]},snapshot(tmp_path))


def test_semantic_command_cannot_be_echo_or_shell_claim():
    from fms.orchestration.codex_backend import semantic_command,ProviderReport
    from pydantic import ValidationError
    assert semantic_command("python3 -B check.py")
    assert semantic_command("/bin/bash -lc 'python3 -B check.py'")
    for command in ["echo check.py", "echo 'python3 -B check.py'", "python3 -B check.py; true", "python3 -c 'print(\"check.py\")'"]:
        assert not semantic_command(command)
    with pytest.raises(ValidationError):ProviderReport.model_validate({'verdict':'pass','summary':'claimed','findings':['not a finding'],'changed_files':[]})
    with pytest.raises(ValidationError):ProviderReport.model_validate({'verdict':'changes','summary':'claimed','findings':[{'finding_id':'x','severity':'fantastic','requirement_id':'r','reproduction':'x','observed':'x','expected':'x'}],'changed_files':[]})


def test_check_records_junit_output_hash_at_execution_end(tmp_path):
    s=setup_supervisor(tmp_path)
    script='from pathlib import Path; Path("artifacts/junit.xml").write_text("actual output")'
    receipt=s.run_check([sys.executable,'-c',script,'--junitxml=artifacts/junit.xml'],'executor')
    import hashlib
    assert receipt['exit_code']==0
    assert receipt['output_artifacts']['artifacts/junit.xml']==hashlib.sha256(b'actual output').hexdigest()


def test_provider_workspace_includes_ignored_hidden_files(tmp_path):
    from fms.orchestration.codex_backend import workspace_files
    hidden=tmp_path/'.git';hidden.mkdir();(hidden/'extra').write_text('mutation')
    assert '.git/extra' in workspace_files(tmp_path)
    (tmp_path/'link').symlink_to(hidden/'extra')
    with pytest.raises(BackendUnavailable,match='symlink'):workspace_files(tmp_path)


@pytest.mark.parametrize('mutation,role',[('hidden','executor'),('helper','math_verifier')])
def test_codex_transport_rejects_out_of_scope_writes(tmp_path,mutation,role):
    # An explicitly fake executable tests transport enforcement; never real proof.
    from fms.orchestration.schemas import TaskSpec
    root=tmp_path;work=root/'artifacts/work';work.mkdir(parents=True)
    for name in ['SPEC.txt','helper.py','check.py']:(work/name).write_text('original')
    fake=root/'artifacts/fake_cli';code='''import sys,json,pathlib,os
assert 'OPENAI_API_KEY' not in os.environ
assert '--ignore-rules' not in sys.argv
out=pathlib.Path(sys.argv[sys.argv.index('--output-last-message')+1])
out.write_text(json.dumps({'verdict':'executed','summary':'synthetic transport','findings':[],'changed_files':[]}))
'''
    code+= "pathlib.Path('.git').mkdir();pathlib.Path('.git/extra').write_text('mutation')\n" if mutation=='hidden' else "pathlib.Path('helper.py').write_text('mutation')\n"
    code+='print('+repr(events())+')\n'
    fake.write_text('#!'+sys.executable+'\n'+code);fake.chmod(0o700)
    task=TaskSpec(task_id='t',phase_id='P0',requirement_ids=['x'],dependencies=[],scope='transport',acceptance_checks=['x'],snapshot_base=snapshot(root),planner_session_id='p',idempotency_key='t')
    context={'workspace':str(work),'project_root':str(root),'result_path':str(root/'artifacts/result/result.json'),'prompt':'synthetic','invocation_id':'test','request_hash':'0'*64}
    with pytest.raises(BackendUnavailable,match='provider wrote|protected'):
        CodexBackend(str(fake)).run(role,task,context,Budget(max_wall_time=3))


def test_killed_check_owner_leaves_blocker_until_explicit_orphan_reconciliation(tmp_path):
    import os,signal,subprocess,time
    root=tmp_path/'isolated';root.mkdir()
    code='''from pathlib import Path
import sys
from fms.orchestration.supervisor import Supervisor
s=Supervisor(Path.cwd());s.initialize()
s.run_check([sys.executable,'-c','import time; time.sleep(20)'],'orphan-test',timeout=30)
'''
    owner=subprocess.Popen([sys.executable,'-c',code],cwd=root)
    try:
        deadline=time.monotonic()+5;receipt=None
        while time.monotonic()<deadline:
            try:
                state=json.loads((root/'state/project_state.json').read_text())
                receipt=next((r for r in state['commands'].values() if r.get('child_pid')),None)
                if receipt:break
            except (OSError,ValueError):pass
            time.sleep(.02)
        assert receipt is not None
        os.kill(owner.pid,signal.SIGKILL);owner.wait(timeout=3)
        s=Supervisor(root);state=s.resume()
        assert state['commands'][receipt['id']]['status']=='uncertain'
        with pytest.raises(GateError,match='uncertain'):s.run_check([sys.executable,'-c','print(1)'],'duplicate')
        assert not s.acceptance()['completed']
        s.abandon_uncertain_command(receipt['id'],'test inspected isolated sleep side effects; terminate orphan')
        assert s.run_check([sys.executable,'-c','print(1)'],'new-check')['exit_code']==0
    finally:
        if owner.poll() is None:owner.kill();owner.wait()
        if receipt:
            try:os.killpg(receipt['child_pid'],signal.SIGKILL)
            except ProcessLookupError:pass


@pytest.mark.parametrize('context',[{'invocation_key':'../../escape'},{'timeout':float('nan')},{'timeout':0}])
def test_invalid_invocation_boundary_does_not_charge_or_launch(tmp_path,context):
    s=setup_supervisor(tmp_path)
    with pytest.raises((GateError,ValueError)):s.invoke(ReplayBackend([]),'executor','t',context)
    assert s.status()['resources']['agent_calls']==0


def test_mutable_artifact_script_is_bound_to_actual_check(tmp_path):
    s=setup_supervisor(tmp_path)
    script=tmp_path/'artifacts/script.py';script.parent.mkdir();script.write_text('print("actual")')
    receipt=s.run_check([sys.executable,str(script)],'executor')
    s._check_receipts(s.status(),[receipt['id']],snapshot(tmp_path),'executor')
    script.write_text('print("changed after execution")')
    with pytest.raises(GateError,match='changed'):
        s._check_receipts(s.status(),[receipt['id']],snapshot(tmp_path),'executor')
