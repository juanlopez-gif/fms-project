"""Bounded audit-only family of retimings of the last job; unchanged demo resources/geometry/routes.
Not an implemented production improvement. Full independent event/spatial replay judges each candidate.
"""
from common import *
import copy
from fms.domain.schemas import Instance
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import verify_bundle
from metrics import measure
name=sys.argv[1];original_path=ROOT/f'artifacts/p10/final3/{name}/spatial_bundle.json';b0=read(original_path);i=Instance.model_validate(b0['instance']);orig=b0['plan'];out=BASE/f'experiments/e4_{name}_retiming';out.mkdir(parents=True,exist_ok=False)
last=max((a for a in orig['actions'] if a['type']=='D_sink'),key=lambda a:a['end']);job=last['job_id'];load=next(a for a in orig['actions'] if a['job_id']==job and a['type']=='C_source');vid=load['vehicle_id']
empty=max((r for r in orig['vehicle_timeline'] if r['vehicle_id']==vid and r['type']=='EMPTY_MOVE' and r['end']<=load['start']),key=lambda r:r['end']);t0=empty['start'];prior=next(r for r in orig['vehicle_timeline'] if r['vehicle_id']==vid and r['type']=='WAIT' and r['end']==t0);max_shift=min(120,t0-prior['start']);shifts=sorted({1,*range(5,int(max_shift)+1,5),int(max_shift)})
config=dict(instance_hash=i.content_hash(),original_bundle=str(original_path.relative_to(ROOT)),original_bundle_sha=sha(original_path),job=job,vehicle=vid,initial_empty_start=t0,previous_idle_interval=[prior['start'],prior['end']],offsets=shifts,scope='derived audit reference family, fixed paths, not production scheduler, no optimality claim');dump(out/'configuration.json',config);dump(out/'instance.json',i.model_dump())
results=[];best=None;started=time.monotonic()
for shift in shifts:
 if time.monotonic()-started>600:results.append(dict(status='family_wall_budget_exhausted',remaining_offsets=[x for x in shifts if x>=shift]));break
 folder=out/f'shift_{shift:03d}';folder.mkdir();actions=copy.deepcopy(orig['actions']);timeline=copy.deepcopy(orig['vehicle_timeline']);trajectories=copy.deepcopy(orig['trajectories'])
 for a in actions:
  if a['job_id']==job:a['start']-=shift;a['end']-=shift
 for rows in [timeline,trajectories]:
  for a in rows:
   if a['vehicle_id']!=vid:continue
   if a['start']>=t0:
    a['start']-=shift
    if a['end']<i.horizon:a['end']-=shift
   elif a['end']==t0:a['end']-=shift
  rows[:]=[a for a in rows if a['end']>a['start']]
 cm=max(a['end'] for a in actions if a['type']=='D_sink')
 p=assemble(i,actions=actions,assignments=orig['assignments'],vehicle_sequences=orig['vehicle_sequences'],vehicle_timeline=timeline,trajectories=trajectories,code_snapshot=SNAPSHOT,solver_version=orig['solver_version'],method='reservation_decomposition',metadata={'bound_kind':'trivial_nonnegative','audit_origin':'DERIVED_LAST_JOB_RETIMING_NOT_PRODUCTION_SCHEDULER','derived':True,'instrumentation_sha256':sha(__file__),'instrumentation_path':str(Path(__file__).relative_to(ROOT)),'original_bundle_sha':sha(original_path),'job':job,'vehicle':vid,'shift_ticks':shift},status='FEASIBLE',objective=cm,best_bound=0.,gap=1.,runtime=0.,build_runtime=0.,solver_invoked=False,diagnostics=['Audit-only fixed-route retiming reference, not output of production scheduler or optimality certificate.'])
 dump(folder/'plan.json',p.model_dump());t=time.monotonic();b=verify_bundle(i,p,code_snapshot=SNAPSHOT);b['instance']=i.model_dump();dump(folder/'report.json',b['report']);r=dict(shift=shift,objective=cm,executable=b['report']['executable'],verification_seconds=time.monotonic()-t,diagnostics=b['report']['diagnostics'],plan_path=str((folder/'plan.json').relative_to(ROOT)))
 if b['report']['executable']:
  m=measure(b['plan'],b['trace']);dump(folder/'bundle.json',b);dump(folder/'concurrency.json',m);r['maxima']={k:v['max_count'] for k,v in m['productive']['categories'].items()};r['concurrent_ticks']={k:v['duration_ge2'] for k,v in m['productive']['categories'].items()};r['bundle']=str((folder/'bundle.json').relative_to(ROOT))
  # Select for physical concurrence proof; explicitly not optimizing an arbitrary production space.
  score=(r['maxima']['processing']+r['maxima']['handling']+r['maxima']['active_jobs'],r['concurrent_ticks']['processing']+r['concurrent_ticks']['handling'],-cm)
  if best is None or score>best[0]:best=(score,r)
 results.append(r);dump(out/'attempts.json',results);print(name,shift,cm,r['executable'],r.get('maxima'),flush=True)
dump(out/'selection.json',dict(configuration=config,attempts=len(results),selected=best[1] if best else None,selection_scope='best measured concurrency witness within this bounded shift family, NOT optimal production scheduling',wall_seconds=time.monotonic()-started))
