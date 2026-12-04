"""Bind authentic scoped proposals and tests to the supervisor's execution contract."""
import json,sys,os
from pathlib import Path
from fms.orchestration.supervisor import Supervisor
from fms.orchestration.schemas import ExecutionReport
from fms.orchestration.snapshot import snapshot
from hashlib import sha256
root=Path(__file__).resolve().parent/'control'
s=Supervisor(root)
for name, filename, inv in [('seals','seals.py','seals_interruption_retry'),('structured','structured_input.py','yaml_merge_fix')]:
    task='audit-component-'+name
    status=s._read()['tasks'][task]['status']
    if status=='review':continue
    if status!='running':s.begin(task)
    area=Path('artifacts')/name
    invocation=Path('artifacts/runtime/invocations')/inv
    result=json.loads((root/invocation/'result.json').read_bytes())
    assert result['verdict']=='executed' and result['snapshot']==snapshot(root/area)
    for check in result['checks']:
        assert check['owner']=='supervisor' and check['exit_code']==0 and sha256((root/invocation/check['file']).read_bytes()).hexdigest()==check['sha256']
    for finding in s._read()['tasks'][task]['findings']:
        if finding['status']=='open':s.resolve_finding(task,finding['finding_id'],str(invocation/'result.json'))
    extra=s.run_check([sys.executable,'-B',str(area/'check_extra2.py')],result['session_id'])
    assert extra['exit_code']==0
    command=s.run_check([sys.executable,'-B',str(area/'check_product.py')],result['session_id'])
    if command['exit_code']!=0:raise ValueError(command)
    s.record_execution(ExecutionReport(task_id=task,executor_session_id=result['session_id'],snapshot=snapshot(root),
         changed_files=[str(area/filename)],commands=[command['id'],extra['id']],exit_codes=[0,0],
         artifacts=[str(invocation/i) for i in ('result.json','proposal.json','check-0.log','check-1.log')]+[str(area/filename),str(area/'check_product.py'),str(area/'check_extra2.py')],unresolved_items=[]))
    print(task,command['id'],flush=True)
