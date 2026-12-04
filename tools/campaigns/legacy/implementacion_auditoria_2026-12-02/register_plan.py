from pathlib import Path
import json
from fms.orchestration.schemas import TaskSpec, Decision, Budget
from fms.orchestration.supervisor import Supervisor
from fms.orchestration.state import atomic_json
p=Path(__file__).resolve().parent
sup=Supervisor(p/'planned_base',Budget(max_wall_time=172800,max_agent_calls=100,max_solver_seconds=0))
sup.initialize()
specs=[TaskSpec.model_validate_json(f.read_bytes()) for f in sorted((p/'planificacion/tasks').glob('*.json'))]
choices={d['task_id']:Decision.model_validate(d) for d in json.loads((p/'decisiones_plan.json').read_bytes())['decisiones']}
completed=set()
while specs:
    task=next(t for t in specs if set(t.dependencies)<=completed)
    if sup.submit_task(task)['status']=='pending':sup.decide(choices[task.task_id])
    completed.add(task.task_id);specs.remove(task)
state=sup.status()
atomic_json(p/'evidence'/'task_registry.json',dict(schema_version=1,scope='execution plan registration, prior phase acceptance evaluated separately',
           tasks={k:{'status':v['status'],'decision':v['decision']['decision_id'],'planned_snapshot':v['spec']['snapshot_base']}
                  for k,v in state['tasks'].items()}))
print(len(state['tasks']),'TaskSpec + Decision')
