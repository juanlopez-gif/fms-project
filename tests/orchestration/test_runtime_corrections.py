"""Synthetic transport observations test bounded retry control, not real proof."""
import json
from pathlib import Path
import subprocess
import sys
import pytest
from fms.orchestration import runtime_cycle as cycle
from fms.orchestration.snapshot import snapshot


def observation(stage,verdict=None,*,extra_failure=False):
    verdict=verdict or ('executed' if stage%2==0 else 'changes' if stage==1 else 'pass')
    checks=[{'command':'python3 -B check.py','exit_code':1 if stage==1 else 0,'session_id':f's{stage}'}]
    if extra_failure:checks.append({'command':"/bin/bash -lc \"python3 -B - <<'PY'\nraise TypeError('unhashable status')\nPY\"",'exit_code':1,'session_id':f's{stage}'})
    finding={'finding_id':f'finding-{stage}','severity':'low','requirement_id':'ACCEPT-104','reproduction':'python3 -B check.py','observed':'TypeError','expected':'ValueError'}
    return {'backend_kind':'codex','role':cycle.stage_role(stage),'session_id':f's{stage}',
            'checks':checks,'report':{'verdict':verdict,'summary':'synthetic observation','findings':[finding] if verdict=='changes' else [],'changed_files':[]}}


def test_extra_genuine_review_finding_becomes_correction_not_forced_pass():
    result=observation(3,'changes',extra_failure=True)
    assert cycle.transition(result,3)=='correct'
    result['checks'].pop()
    with pytest.raises(ValueError,match='failed Python'):cycle.transition(result,3)
    result['checks'].append({'command':'echo python3 check.py','exit_code':1})
    with pytest.raises(ValueError,match='failed Python'):cycle.transition(result,3)


def test_final_review_cannot_hide_failed_adversarial_check_or_wrong_role():
    with pytest.raises(ValueError,match='contradicts'):cycle.transition(observation(5,'pass',extra_failure=True),5)
    result=observation(5);result['role']='executor'
    with pytest.raises(ValueError,match='role'):cycle.transition(result,5)
    result=observation(5);result['report']['findings']=observation(3,'changes')['report']['findings']
    with pytest.raises(ValueError,match='contradicts'):cycle.transition(result,5)


def test_fixed_check_reproduces_unhashable_status_regression(tmp_path):
    (tmp_path/'check.py').write_text(cycle.CHECK)
    # Former provider correction: physical endpoint fixed, undeclared list/dict
    # still raise the wrong exception. This actual subprocess must fail.
    old=cycle.FAULT.replace('a["start"]','a["end"]').replace('("UNKNOWN","INFEASIBLE","MODEL_INVALID")','{"UNKNOWN","INFEASIBLE","MODEL_INVALID"}').replace('("FEASIBLE","OPTIMAL")','{"FEASIBLE","OPTIMAL"}')
    (tmp_path/'helper.py').write_text(old)
    result=subprocess.run([sys.executable,'-B','check.py'],cwd=tmp_path,capture_output=True,text=True)
    assert result.returncode!=0 and 'TypeError' in result.stderr
    corrected='def completion(status, actions):\n    if not isinstance(status,str):raise ValueError("invalid status")\n'+ '\n'.join(old.splitlines()[1:])+'\n'
    (tmp_path/'helper.py').write_text(corrected)
    assert subprocess.run([sys.executable,'-B','check.py'],cwd=tmp_path,capture_output=True).returncode==0


class FakeSupervisor:
    """A synthetic unit-test boundary; cannot produce validate_cycle provenance."""
    def __init__(self,root,verdicts):self.root=root;self.verdicts=verdicts;self.prompts=[];self.calls=0
    def prepare_runtime_task(self,task):
        assert task == "t"
    def invoke(self,backend,role,task,context):
        stage=self.calls;self.calls+=1;self.prompts.append(context['prompt'])
        workspace=Path(context['workspace'])
        if stage%2==0:(workspace/'helper.py').write_text('synthetic corrected stage '+str(stage))
        result=observation(stage,self.verdicts[stage],extra_failure=stage>1 and self.verdicts[stage]=='changes')
        result.update(workspace=str(workspace.relative_to(self.root)),fixture_after=snapshot(workspace))
        return result


def test_multiple_pairs_preserve_every_finding_and_resume_without_new_call(tmp_path):
    supervisor=FakeSupervisor(tmp_path,['executed','changes','executed','changes','executed','pass'])
    out=tmp_path/'artifacts/cycle'
    with pytest.raises(ValueError,match='interruption/recovery remains'):
        cycle.run_cycle(supervisor,'t',out)
    saved=json.loads((out/'cycle.json').read_text())
    assert saved['stage']==6 and len(saved['results'])==6 and supervisor.calls==6
    assert 'finding-1' in supervisor.prompts[4] and 'finding-3' in supervisor.prompts[4]
    assert saved['results'][3]['report']['verdict']=='changes'
    with pytest.raises(ValueError,match='interruption/recovery remains'):
        cycle.run_cycle(supervisor,'t',out,resume=True)
    assert supervisor.calls==6  # Persisted real result is not requested again.


def test_finite_exhaustion_is_not_verified(tmp_path):
    supervisor=FakeSupervisor(tmp_path,['executed','changes']*4)
    result=cycle.run_cycle(supervisor,'t',tmp_path/'artifacts/cycle')
    assert supervisor.calls==8 and result['stage']==8
    assert result['status']=='ATTEMPTS_EXHAUSTED'
    with pytest.raises(ValueError,match='incomplete'):
        cycle.validate_cycle(supervisor,{},result,snapshot(tmp_path))


def test_blocked_provider_is_durable_noncompletion(tmp_path):
    supervisor=FakeSupervisor(tmp_path,['blocked'])
    result=cycle.run_cycle(supervisor,'t',tmp_path/'artifacts/cycle')
    assert result['status']=='BLOCKED_PROVIDER' and result['stage']==1
    assert cycle.run_cycle(supervisor,'t',tmp_path/'artifacts/cycle',resume=True)['status']=='BLOCKED_PROVIDER'
    assert supervisor.calls==1
