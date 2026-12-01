"""Real subprocess CP-SAT budget enforcement plus isolated accounting regressions."""
import json
import os
from pathlib import Path
import sys
import pytest
from fms.orchestration.schemas import Budget
from fms.orchestration.supervisor import Supervisor,GateError
from fms.orchestration.solver_budget import initialize_ledger,reserve,settle,summary

ROOT=Path(__file__).resolve().parents[2]

def solve_script(profile):
    name='p2_single' if profile=='handling_model' else 'p1_competing'
    return f"from fms.domain.schemas import load_instance; from fms.scheduling.{profile} import solve; p=solve(load_instance({str(ROOT/f'instances/tiny/{name}.yaml')!r}),'0'*64); import json; print(json.dumps({{'status':p.status,'runtime':p.runtime,'invoked':p.solver_invoked,'diagnostics':p.diagnostics}}))"


def invoke(s,code,timeout=10):
    receipt=s.run_check([sys.executable,'-c',code],session_id='budget-test',timeout=timeout)
    return receipt,(s.root/receipt['artifact']).read_text()


@pytest.mark.parametrize('profile',['model_builder','handling_model'])
def test_zero_budget_blocks_real_solver_but_not_other_checks(tmp_path,profile):
    s=Supervisor(tmp_path,Budget(max_solver_seconds=0.0));s.initialize()
    receipt,text=invoke(s,solve_script(profile));data=json.loads(text)
    assert receipt['exit_code']==0 and data['status']=='UNKNOWN'
    assert not data['invoked'] and data['runtime']==0.0
    assert any('SOLVER_BUDGET_EXHAUSTED' in d for d in data['diagnostics'])
    assert s.status()['resources']['solver_seconds']==0.0
    assert receipt['solver_usage']['denied_calls']==1
    receipt,text=invoke(s,"print('non-solver check still runs')")
    assert receipt['exit_code']==0 and 'still runs' in text
    assert not s.acceptance()['completed']


def test_real_solver_time_is_measured_and_persisted(tmp_path):
    s=Supervisor(tmp_path,Budget(max_solver_seconds=5.0));s.initialize()
    receipt,text=invoke(s,solve_script('handling_model'));data=json.loads(text)
    assert data['invoked'] and data['status']=='OPTIMAL' and data['runtime']>0
    resources=Supervisor(tmp_path).status()['resources']
    assert resources['solver_seconds_measured']==pytest.approx(data['runtime'])
    assert resources['solver_seconds']==pytest.approx(data['runtime'])
    assert resources['solver_seconds_reserved']==0
    assert receipt['solver_usage']['measured_seconds']==pytest.approx(data['runtime'])


def test_nested_supervisor_cannot_override_zero_parent_allowance(tmp_path):
    parent=Supervisor(tmp_path/'parent',Budget(max_solver_seconds=0.0));parent.initialize()
    inner=tmp_path/'child'
    code=f"from pathlib import Path; from fms.orchestration.supervisor import Supervisor; from fms.orchestration.schemas import Budget; import sys; s=Supervisor(Path({str(inner)!r}),Budget(max_solver_seconds=20.0)); s.initialize(); r=s.run_check([sys.executable,'-c',{solve_script('handling_model')!r}],session_id='inner'); print((s.root/r['artifact']).read_text())"
    receipt,text=invoke(parent,code)
    assert receipt['exit_code']==0 and not json.loads(text)['invoked']
    assert parent.status()['resources']['solver_seconds']==0.0
    assert Supervisor(inner).status()['resources']['solver_seconds']==0.0


def test_synthetic_leases_enforce_minimum_and_exact_exhaustion(tmp_path):
    # Accounting unit test only; values are explicitly synthetic, no claim of a
    # real solver measurement. Actual measurement is tested above in subprocess.
    a=Supervisor(tmp_path/'a',Budget(max_solver_seconds=3.0));sa=a.initialize()
    b=Supervisor(tmp_path/'b',Budget(max_solver_seconds=2.0));sb=b.initialize()
    paths=[initialize_ledger(a.root,sa),initialize_ledger(b.root,sb)]
    first=reserve(paths,5.0);assert first.seconds==2.0
    assert reserve(paths,1.0) is None
    settle(first,1.0)
    second=reserve(paths,5.0);assert second.seconds==1.0
    settle(second,1.0)
    assert summary(paths[1])['charged_seconds']==2.0
    assert reserve(paths,1.0) is None
    with pytest.raises(ValueError,match='settled'):settle(second,1.0)


@pytest.mark.parametrize('termination',['kill','timeout'])
def test_crash_and_timeout_do_not_refund_pending_lease(tmp_path,termination):
    s=Supervisor(tmp_path,Budget(max_solver_seconds=0.05));s.initialize()
    ending="import signal; os.kill(os.getpid(),signal.SIGKILL)" if termination=='kill' else 'time.sleep(10)'
    code="import os,time; from fms.orchestration.solver_budget import reserve,inherited_paths; r=reserve(inherited_paths(),0.05); assert r is not None; "+ending
    receipt,_=invoke(s,code,timeout=1.0)
    assert receipt['exit_code'] in {-9,124}
    resumed=Supervisor(tmp_path).resume()
    assert resumed['resources']['solver_seconds_reserved']==0.05
    assert resumed['resources']['solver_seconds']==0.05
    _,text=invoke(s,solve_script('model_builder'))
    assert not json.loads(text)['invoked']


def test_revision_updates_limit_without_erasing_usage_or_lease(tmp_path):
    s=Supervisor(tmp_path,Budget(max_solver_seconds=1.0));state=s.initialize()
    path=initialize_ledger(tmp_path,state);lease=reserve([path],1.0)
    assert lease is not None
    with pytest.raises(GateError):s.revise_budget(Budget(max_solver_seconds=0.5),decision_id='d',reason='cannot erase reserved work')
    s.revise_budget(Budget(max_solver_seconds=2.0),decision_id='d',reason='finite test allowance')
    assert summary(path)['limit_seconds']==2.0 and summary(path)['reserved_seconds']==1.0
    assert reserve([path],2.0).seconds==1.0


def test_migration_separates_conservative_charge_from_measured_time(tmp_path):
    # Simulated pre-metering state, not production accounting or an approval.
    old={'budget':Budget(max_solver_seconds=20.0).model_dump(),'resources':{'solver_seconds':0.0},'commands':{'old':{'id':'old','status':'finished','runtime':3.5}}}
    ledger=initialize_ledger(tmp_path,old);usage=summary(ledger)
    assert usage['legacy_charge_seconds']==3.5 and usage['measured_seconds']==0.0
    assert usage['charged_seconds']==3.5
    data=json.loads(ledger.read_text());assert 'not measured historically' in data['migration']['untracked_development_calls']


def test_corrupted_negative_lease_is_rejected_without_new_allowance(tmp_path):
    s=Supervisor(tmp_path);state=s.initialize();path=initialize_ledger(tmp_path,state)
    lease=reserve([path],1.0);data=json.loads(path.read_text());data['leases'][lease.lease_id]['reserved_seconds']=-100.0
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='lease quantity'):reserve([path],1.0)


def test_actual_search_limit_is_capped_to_remaining_budget(tmp_path):
    s=Supervisor(tmp_path,Budget(max_solver_seconds=0.1));s.initialize()
    script=solve_script('model_builder').replace("'diagnostics':p.diagnostics","'diagnostics':p.diagnostics,'effective':p.effective_solver_time_limit")
    receipt,text=invoke(s,script);data=json.loads(text)
    assert receipt['exit_code']==0 and data['invoked']
    assert 0<data['effective']<=0.1
    assert s.status()['resources']['solver_seconds_measured']==pytest.approx(data['runtime'])
