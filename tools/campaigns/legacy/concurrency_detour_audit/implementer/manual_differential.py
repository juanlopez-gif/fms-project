"""Construct a declared feasible counterexample by manually translating job J1, not a scheduler replacement."""
from common import *
import copy
from fms.domain.schemas import load_instance
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.spatial import html
from fms.visualization.gantt import gantt
from metrics import measure
i=load_instance(BASE/'configs/parallel_differential_v1.json');original=read(BASE/'experiments/e1_diff_decomp_v1/plan.json');shift=int(sys.argv[1]);out=BASE/f'experiments/e1_diff_manual_shift_{shift}';out.mkdir(parents=True,exist_ok=False)
# Routes and action grammar are retained, while one complete job gets an explicit new schedule.
# These are evidence-derived paths, not copied CP-optimal answers. This result is labelled MANUAL.
vid='AMR1';actions=copy.deepcopy(original['actions']);timeline=copy.deepcopy(original['vehicle_timeline']);trajectories=copy.deepcopy(original['trajectories'])
for a in actions:
 if a['job_id']=='J1':a['start']-=shift;a['end']-=shift
for rows in [timeline,trajectories]:
 for a in rows:
  if a['vehicle_id']==vid:
   a['start']=max(0,a['start']-shift);a['end']=i.horizon if a['end']==i.horizon else a['end']-shift
 rows[:]=[a for a in rows if a['end']>a['start']]
cm=max(a['end'] for a in actions if a['type']=='D_sink')
p=assemble(i,actions=actions,assignments=original['assignments'],vehicle_sequences=original['vehicle_sequences'],vehicle_timeline=timeline,trajectories=trajectories,code_snapshot=SNAPSHOT,solver_version=original['solver_version'],method='reservation_decomposition',metadata={'bound_kind':'trivial_nonnegative','audit_origin':'MANUAL_TEMPORAL_TRANSLATION_NOT_PRODUCTION_SCHEDULER','manual_shift_ticks':shift,'template_plan_sha':sha(BASE/'experiments/e1_diff_decomp_v1/plan.json')},status='FEASIBLE',objective=cm,best_bound=0.,gap=1.,runtime=0.,build_runtime=0.,solver_invoked=False,diagnostics=['Manual feasible-reference candidate; existing schema heuristic tag only, not output of original scheduler; no optimality claim.'])
b=verify_bundle(i,p,code_snapshot=SNAPSHOT);b['instance']=i.model_dump();dump(out/'bundle.json',b);dump(out/'plan.json',p.model_dump());dump(out/'report.json',b['report']);dump(out/'instance.json',i.model_dump())
if b['report']['executable']:
 dump(out/'concurrency.json',measure(b['plan'],b['trace']));(out/'animation.html').write_text(html(i,b['trajectories'],b['trace'],b['report']));(out/'gantt.svg').write_text(gantt(b['trace']))
print(json.dumps({'manual_shift':shift,'objective':cm,'executable':b['report']['executable'],'diagnostics':b['report']['diagnostics']}))
