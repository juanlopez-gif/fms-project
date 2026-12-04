from common import *
from fms.domain.schemas import load_instance
from fms.layout.candidates import apply_candidate,invariant_data
from fms.layout.evaluator import evaluate
from metrics import measure
base=load_instance(BASE/'configs/parallel_v1.json');out=BASE/'experiments/e5_parallel_layout_v2';out.mkdir(parents=True,exist_ok=False);rows=[]
for label,x in [('left',2.5),('center',3.),('right',3.5)]:
 c=dict(id=label,machine_positions={'M1':[x,7.]},arm_positions={'R1':[x,6.3]},parking_positions={});i=apply_candidate(base,c);assert invariant_data(i)==invariant_data(base);dump(out/(label+'_instance.json'),i.model_dump())
 for profile in ['spatial-reference','spatial-decomposed']:
  # Both get <=270s planned search/build envelope. Reference:30build+2*120CP;
  # decomposition:270 total seed+routing, seedCP<=120. The original algorithm may return sooner.
  budget=dict(profile=profile,solver_seconds=120.,routing_seconds=30. if profile=='spatial-reference' else 270.,max_iterations=3,workers=1,seed=0)
  r=evaluate(i,budget,ROOT,out/'cache',code_snapshot=SNAPSHOT);r.update(candidate_id=label,planned_total_search_envelope_seconds=270);rows.append(r)
  if r['status']=='FEASIBLE':
   b=read(r['evidence']['bundle']['path']);dump(out/(label+'_'+profile+'_concurrency.json'),measure(b['plan'],b['trace']))
  dump(out/'results.json',rows);print(label,profile,r['status'],r['objective'],r.get('best_bound'),flush=True)
