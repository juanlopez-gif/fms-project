from common import *
import yaml
from fms.domain.schemas import load_instance
checks={
 'src/fms/cli.py':['--profile','default_solver_profile','solve_reference(instance','solve_decomposed(instance'],
 'src/fms/routing/decomposed.py':['stop_after_first_solution','clock=0','for ji,job in enumerate(job_order)','wait(v,max(clock','production=[get','clock+=duration','last_use=','_serial_refinement(instance,seed','return result'],
 'src/fms/routing/reservations.py':['A*','alternatives=[]',"segment('WAIT'",'for neighbour','if node==goal','heapq.heappush','hold_until'],
 'src/fms/routing/graph.py':['lattice','Exact endpoints','Local connectors'],
 'src/fms/routing/spacetime_model.py':['for t in range(H)','conflict(a,b','built.makespan==','built.model.minimize','max_build_seconds'],
 'src/fms/layout/search.py':['score=[','best=min','better=min'],
 'src/fms/layout/evaluator.py':["config.profile=='spatial-reference'",'plan=solve','verify_bundle'],
 'docs/decisions/0010-joint-spacetime.md':['serial','fallback','refin','optimal'],
 'README.md':['spatial-reference','spatial-decomposed','serial','refinement']}
rows=[]
for path,terms in checks.items():
 lines=(ROOT/path).read_text().splitlines();rows.append(dict(path=path,sha256=sha(ROOT/path),matches=[dict(line=n,text=line) for n,line in enumerate(lines,1) if any(t.lower() in line.lower() for t in terms)]))
configs={p:dict(sha256=sha(ROOT/p),configuration=yaml.safe_load((ROOT/p).read_text())) for p in ['experiments/layout.yaml','experiments/comparison.yaml','experiments/comparison_demo.yaml']}
instances={p:dict(sha256=sha(ROOT/p),default_profile=load_instance(ROOT/p).default_solver_profile,content_hash=load_instance(ROOT/p).content_hash()) for p in ['instances/demo/cell.yaml','instances/demo/expanded.yaml','instances/tiny/p6_joint.json']}
dump(BASE/'inventory/code_inventory.json',dict(snapshot=SNAPSHOT,source_findings=rows,configurations=configs,instances=instances,claim='code inspected; behavior requires measurements, these excerpts are not a causal proof alone'))
print('Code selection/provenance inventory saved')
