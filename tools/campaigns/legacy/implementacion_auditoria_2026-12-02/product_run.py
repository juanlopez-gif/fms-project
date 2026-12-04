"""Run an operator-approved task with a real scoped backend and durable call counting."""
import argparse, json, os, sys
from pathlib import Path
from datetime import datetime, timezone
from fms.orchestration.solver_budget import _locks, _read
from fms.orchestration.state import atomic_json
from fms.orchestration.supervisor import Supervisor
from fms.orchestration.schemas import Budget,TaskSpec,Decision
from fms.orchestration.snapshot import snapshot
from fms.orchestration.product_tasks import ProductBackend,ProductPolicy,Check
P=Path(__file__).resolve().parent
def record(key, role):
    path=P/'ledger.json'
    with _locks([path]):
        data=_read(path)
        if any(row.get('invocation_key')==key for row in data['agent_calls']):
            raise ValueError('provider call already launched')
        if len(data['agent_calls'])>=data['max_agent_calls'] or datetime.now(timezone.utc)>=datetime.fromisoformat(data['deadline_at']):
            raise ValueError('phase budget exhausted')
        data['agent_calls'].append(dict(call=len(data['agent_calls'])+1,role=role,scope='scoped_product',invocation_key=key,at=datetime.now(timezone.utc).isoformat()))
        atomic_json(path,data)
if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('area',choices=['structured','seals']);parser.add_argument('role',choices=['executor','math_verifier','simulation_verifier'])
    parser.add_argument('id');parser.add_argument('--feedback-file', type=Path);args=parser.parse_args()
    root=P/'control';area=root/'artifacts'/args.area
    name, req, prompt = {
        'seals':('seals.py','ACCEPT-106','Create the small production module for immutable report storage. API seal(path,store,expected=None)->hex SHA-256 and read_sealed(store,identity)->bytes. Use standard library, content-addressed files named the lowercase digest, never overwrite an existing object, handle concurrent publishing via atomic link of a fsynced temporary file then fsync directory, reject corrupt objects and mismatched expected identity, symlinks, protect private originals. Keep code simple and readable.'),
        'structured':('structured_input.py','ACCEPT-032','Implement reusable strict safe JSON/YAML loader load_mapping_document(text,fmt) for FMS data. Return the original data (callers perform schema checks); reject repeated keys in nested maps using informative ValueError carrying field context and line/column if available. Preserve safe YAML and normal data including standard merges where unambiguous, handle JSON strict syntax, reject nonfinite constants and overflow exponents. PyYAML allowed. Avoid silently coercing user data.'),
    }[args.area]
    task_id='audit-component-'+args.area
    sup=Supervisor(root,Budget(max_wall_time=172800,max_agent_calls=100,max_solver_seconds=0))
    sup.initialize()
    t=TaskSpec(task_id=task_id,phase_id='P0',requirement_ids=[req],dependencies=[],scope=prompt,acceptance_checks=['scoped check_product.py'],snapshot_base=snapshot(root),planner_session_id='/root/plan_fase',idempotency_key=task_id)
    record_t=sup.submit_task(t)
    if record_t['status']=='pending':
        sup.decide(Decision(task_id=task_id,decision_id=task_id+'-dec',decider_session_id='/root',selected_alternative='scoped',alternatives=['scoped','defer'],rationale='Product subtask performed in isolated area with supervisor-owned positive and negative controls.',assumptions=[]))
    policy=ProductPolicy(task_id=task_id,work_area='artifacts/'+args.area,reads=['check_product.py']+([name] if (area/name).is_file() else []),writes=[name],checks=[Check(name='product-contract',argv=[sys.executable,'-B','check_product.py'],seconds=25)])
    if args.role!='executor':
        prompt='Independently review the product module for the specified contract, including concurrency and correctness. Report genuine findings or pass. '+prompt
    if args.feedback_file is not None:
        prompt+='\nOperator review feedback: '+args.feedback_file.read_text()
    if (area/'check_extra2.py').exists():
        policy.reads.append('check_extra2.py')
        policy.checks.append(Check(name='review-regressions',argv=[sys.executable,'-B','check_extra2.py'],seconds=25))
    backend=ProductBackend(policy,on_launch=record)
    result=sup.invoke(backend,args.role,task_id,dict(invocation_key=args.id,source_snapshot=snapshot(area),timeout=300,prompt=prompt))
    print(json.dumps({k:result[k] for k in ['session_id','role','checks','snapshot','verdict','report']},indent=2))
