import json,sys
from pathlib import Path
from fms.orchestration.supervisor import Supervisor
from fms.orchestration.schemas import ReviewReport
from fms.orchestration.snapshot import snapshot
phase=Path(__file__).resolve().parent;root=phase/'control';s=Supervisor(root)
for scope,inv,review in [('seals','seals_final_control','simulation_verifier'),('structured','parser_final_control','math_verifier')]:
    task='audit-component-'+scope
    if s._read()['tasks'][task]['status']=='changes_requested':continue
    file=Path('artifacts/runtime/invocations')/inv/'result.json'
    result=json.loads((root/file).read_bytes())
    cmd=s.run_check([sys.executable,'-B',str(Path('artifacts')/scope/'check_extra3.py')],result['session_id'])
    assert result['verdict']=='changes' and cmd['exit_code']!=0
    s.submit_review(ReviewReport(task_id=task,reviewer_session_id=result['session_id'],role=review,snapshot=snapshot(root),
       verdict=result['verdict'],checks_executed=[cmd['id']],findings=[dict(f,status='open') for f in result['report']['findings']],
       evidence_paths=[str(file),cmd['artifact']],backend_kind='codex'),1)
    feedback=phase/'evidence/dev-fixes'/(scope+'-third-review.txt')
    feedback.write_text(json.dumps(result['report']['findings'],indent=2)+'\nApply precise edits to the current one file in scope. No edits to tests. Use verdict executed on valid edits. Validate all supplied tests, including check_extra3.py. Preserve earlier behavior.')
