"""Record the coordinator's latest corrections after two independent provider findings."""
from pathlib import Path
from hashlib import sha256
import json,sys
from fms.orchestration.supervisor import Supervisor
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.orchestration.schemas import ExecutionReport
from fms.orchestration.product_tasks import apply_pending
p=Path(__file__).resolve().parent;root=p/'control';s=Supervisor(root)
for area,module,source,previous in [('seals','seals.py','orchestration/seals.py','seals_final_control'),('structured','structured_input.py','domain/structured_input.py','parser_final_control')]:
    task='audit-component-'+area;base=Path('artifacts')/area;target=root/base/module
    rec=s._read()['tasks'][task]
    if rec['status']=='review' and rec['execution']['executor_session_id']=='/root':continue
    if rec['status']!='running':s.begin(task)
    outcome=p/'candidate/src/fms'/source
    before=target.read_bytes();after=outcome.read_bytes()
    tx=root/'artifacts/host-corrections'/area
    tx.mkdir(parents=True,exist_ok=True)
    recordpath=tx/'proposal-v2.json'
    if not recordpath.exists():atomic_json(recordpath,dict(status='authorized',author='/root',source_snapshot=snapshot(p/'candidate'),review=previous,
        edits={module:dict(mode=target.stat().st_mode & 0o777, before=sha256(before).hexdigest(),after=sha256(after).hexdigest(),text=after.decode())}))
    record=json.loads(recordpath.read_bytes())
    if sha256(after).hexdigest()!=record['edits'][module]['after']:raise RuntimeError('changed correction source')
    apply_pending(root/base,record,tx)
    receipts=[]
    for script in ('check_product.py','check_extra2.py','check_extra3.py'):
        cmd=s.run_check([sys.executable,'-B',str(base/script)],'/root')
        if cmd['exit_code']:raise RuntimeError(str(cmd['artifact']))
        receipts.append(cmd)
    for f in rec['findings']:
        if f['status']=='open':s.resolve_finding(task,f['finding_id'],str(recordpath.relative_to(root)))
    paths=[str(recordpath.relative_to(root)),str(base/module)]+[str(base/x) for x in ('check_product.py','check_extra2.py','check_extra3.py')]
    s.record_execution(ExecutionReport(task_id=task,executor_session_id='/root',snapshot=snapshot(root),changed_files=[str(base/module)],
        commands=[r['id'] for r in receipts],exit_codes=[r['exit_code'] for r in receipts],artifacts=paths,unresolved_items=[]))
    print(task,[r['id'] for r in receipts],flush=True)
