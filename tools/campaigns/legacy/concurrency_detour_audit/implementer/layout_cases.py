from common import *
import yaml
from fms.domain.schemas import load_instance
from fms.layout.candidates import apply_candidate
from fms.layout.evaluator import evaluate
from metrics import measure
cfg=yaml.safe_load((ROOT/'experiments/layout.yaml').read_text());base=load_instance(ROOT/cfg['scenarios'][0]['instance']);out=BASE/'experiments/e5_layout';out.mkdir(parents=True,exist_ok=False);rows=[]
for c in cfg['candidates']:
 i=apply_candidate(base,c);dump(out/(c['id']+'_instance.json'),i.model_dump())
 for profile in ['spatial-reference','spatial-decomposed']:
  budget=dict(profile=profile,solver_seconds=30.,routing_seconds=30.,max_iterations=3,workers=1,seed=0)
  r=evaluate(i,budget,ROOT,out/'cache',code_snapshot=SNAPSHOT);r.update(candidate_id=c['id']);rows.append(r)
  if r['status']=='FEASIBLE':
   b=read(r['evidence']['bundle']['path']);dump(out/(c['id']+'_'+profile+'_concurrency.json'),measure(b['plan'],b['trace']))
  dump(out/'results.json',rows);print(c['id'],profile,r['status'],r['objective'],flush=True)
