"""Run the bounded, real P10 interruption and resume on dedicated phase state."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from fms.orchestration.codex_backend import CodexBackend
from fms.orchestration.runtime_cycle import run_cycle
from fms.orchestration.schemas import Budget, Decision, TaskSpec
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import _locks,_read
from fms.orchestration.state import atomic_json
from fms.orchestration.supervisor import Supervisor

phase=Path(__file__).resolve().parent
def charge(key,role):
    path=phase/'ledger.json'
    with _locks([path]):
        data=_read(path)
        if any(row.get('invocation_key')==key for row in data['agent_calls']):
            raise ValueError('repeated invocation requested')
        now=datetime.now(timezone.utc)
        if len(data['agent_calls'])>=data['max_agent_calls'] or now>=datetime.fromisoformat(data['deadline_at']):
            raise ValueError('phase allowance exhausted')
        data['agent_calls'].append(dict(call=len(data['agent_calls'])+1,invocation_key=key,role=role,scope='P10_fixture',at=now.isoformat()))
        atomic_json(path,data)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--scope',default='cycle_lab')
    args=parser.parse_args()
    os.umask(0o077)
    root=phase/args.scope
    root.mkdir(exist_ok=True)
    sup=Supervisor(root,Budget(max_wall_time=172800,max_agent_calls=12,max_solver_seconds=0))
    sup.initialize()
    ident='audit-cycle'
    t=TaskSpec(task_id=ident,phase_id='P0',requirement_ids=['ACCEPT-104'],dependencies=[],scope='Isolated supervised coordinator interruption experiment',
        acceptance_checks=['fresh actual provider sessions','durable interruption and independent correction'],snapshot_base=snapshot(root),planner_session_id='/root/plan_fase',idempotency_key='audit-cycle')
    if sup.submit_task(t)['status']=='pending':
        sup.decide(Decision(task_id=ident,decision_id='cycle-approved',decider_session_id='/root',selected_alternative='run',
                            alternatives=['run','hold'],rationale='Bounded test in isolated work area.',assumptions=[]))
    result=run_cycle(sup,ident,root/'artifacts'/'cycle',resume=args.resume,interrupt_after_review=not args.resume,timeout=300,
                     backend_factory=lambda:CodexBackend(on_launch=charge))
    print(json.dumps(dict(status=result['status'],stages=result['stage'],interruption=bool(result.get('interruption')),recovery=bool(result.get('recovery')))))
    if result['status']!='REAL_CYCLE_VERIFIED':
        raise SystemExit(4)
