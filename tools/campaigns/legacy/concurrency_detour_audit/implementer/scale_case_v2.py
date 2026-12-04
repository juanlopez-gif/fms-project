from common import *
import resource,traceback
from fms.domain.schemas import load_instance,Instance
from fms.routing.graph import build_graph
from fms.routing.spacetime_model import solve
from fms.simulation.spacetime_replay import verify_bundle
from metrics import measure
name=sys.argv[1];out=BASE/f'experiments/e4_{name}_reference_v2';out.mkdir(parents=True,exist_ok=False)
original=load_instance(ROOT/f'instances/demo/{name}.yaml');raw=original.model_dump();raw['solver_config'].update(max_time_seconds=180.,workers=1,random_seed=0);i=Instance.model_validate(raw)
dump(out/'instance.json',i.model_dump());dump(out/'configuration.json',dict(original_instance_hash=original.content_hash(),original_file_sha=sha(ROOT/f'instances/demo/{name}.yaml'),only_changes=['solver_config max_time_seconds=180,workers=1,random_seed=0'],build_limit_seconds=10,solver_per_pass_seconds=180,address_space_limit_bytes=2*1024**3,wall_limit_seconds=510))
resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))
started=time.monotonic()
try:
 graphs={v.id:build_graph(i,v,use_cache=False) for v in i.vehicles}
 dump(out/'graph_statistics.json',{vid:dict(status=g['status'],nodes=len(g['nodes']),directed_edges=sum(map(len,g['edges'].values())),endpoints=len(g['endpoints']),cache_key=g['cache_key']) for vid,g in graphs.items()})
 plan=solve(i,root=ROOT,code_snapshot=SNAPSHOT,graphs=graphs,max_build_seconds=10);dump(out/'plan.json',plan.model_dump())
 result=dict(status=plan.status,objective=plan.objective,solver_invoked=plan.solver_invoked,diagnostics=plan.diagnostics)
 if plan.status in {'FEASIBLE','OPTIMAL'}:
  b=verify_bundle(i,plan,code_snapshot=SNAPSHOT);b['instance']=i.model_dump();dump(out/'bundle.json',b);dump(out/'concurrency.json',measure(b['plan'],b['trace']));assert b['report']['executable']
except (MemoryError,Exception) as exc:
 result=dict(status='FAILED_RESOURCE_OR_BUILD',exception_type=type(exc).__name__,detail=str(exc),traceback=traceback.format_exc(),objective=None,not_infeasibility=True)
result.update(wall_seconds=time.monotonic()-started,max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss);dump(out/'result.json',result);print(json.dumps(result),flush=True)
