from common import *
from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.routing.spacetime_model import solve as joint
from fms.routing.decomposed import solve as decomp
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.spatial import html
from fms.visualization.gantt import gantt
from metrics import measure
assert snapshot(ROOT)==SNAPSHOT
config=Path(sys.argv[1]);method=sys.argv[2];out=Path(sys.argv[3]);out.mkdir(parents=True,exist_ok=False)
i=load_instance(config);dump(out/'instance.json',i.model_dump());started=time.monotonic()
kwargs=dict(root=ROOT,code_snapshot=SNAPSHOT)
p=joint(i,max_build_seconds=float(sys.argv[4]),**kwargs) if method=='reference' else decomp(i,max_seconds=float(sys.argv[4]),max_iterations=3,**kwargs)
dump(out/'plan.json',p.model_dump());dump(out/'timing.json',dict(wall_seconds=time.monotonic()-started,method=method,input_sha=sha(config),instance_hash=i.content_hash(),budget=i.solver_config.model_dump(),build_or_route_limit=float(sys.argv[4])))
if p.status in {'OPTIMAL','FEASIBLE'}:
 b=verify_bundle(i,p,code_snapshot=SNAPSHOT);b['instance']=i.model_dump();dump(out/'bundle.json',b);dump(out/'trace.json',b['trace']);dump(out/'report.json',b['report']);assert b['report']['executable'],b['report']['diagnostics']
 dump(out/'concurrency.json',measure(b['plan'],b['trace']));(out/'animation.html').write_text(html(i,b['trajectories'],b['trace'],b['report']));(out/'gantt.svg').write_text(gantt(b['trace']))
print(json.dumps(dict(status=p.status,objective=p.objective,movement=p.movement_objective,diagnostics=p.diagnostics)),flush=True)
