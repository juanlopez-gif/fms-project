"""Explicit waiting choice: both PROCESS [17,37), U [37,38), C [38,39).
This is a hand-specified feasible witness, not output of a modified scheduler.
"""
from common import *
import copy
from fms.domain.schemas import load_instance
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.spatial import html
from fms.visualization.gantt import gantt
from metrics import measure
i=load_instance(BASE/'configs/parallel_v1.json');orig=read(BASE/'experiments/e1_manual_shift_35/plan.json');out=BASE/'experiments/e1_manual_parallel_all_v2';out.mkdir(parents=True,exist_ok=False)
actions=copy.deepcopy(orig['actions']);timeline=copy.deepcopy(orig['vehicle_timeline']);trajectories=copy.deepcopy(orig['trajectories'])
for a in actions:
 if a['job_id']=='J0' and a['start']>=5:a['start']+=12;a['end']+=12
for rows in [timeline,trajectories]:
 for a in rows:
  if a['vehicle_id']!='AMR0':continue
  if a['start']>=26:a['start']+=12
  if 26<=a['end']<i.horizon:a['end']+=12
# Resolve the explicitly observed return-path collision without changing production code.
from fms.routing.reservations import route,ReservationTable,stationary
v=i.vehicles[0];reservations=[s for s in trajectories if s['vehicle_id']=='AMR1']
ret=next(t for t in timeline if t['vehicle_id']=='AMR0' and t['type']=='EMPTY_MOVE' and t['start']>=42)
r=route(i,v,'dock:sink_dock','parking:park0',start_time=42,start_yaw=0.,reservations=ReservationTable(i,reservations),hold_until=i.horizon,action_id='timeline/'+ret['id'],max_seconds=30)
assert r['status']=='FOUND',r
dump(out/'calculated_return_route.json',r)
trajectories=[s for s in trajectories if s['vehicle_id']!='AMR0' or s['end']<=42]+r['segments']+[stationary('AMR0',[1.,7.],r['end_yaw'],42+r['duration'],i.horizon)]
ret['end']=42+r['duration']
for t in timeline:
 if t['vehicle_id']=='AMR0' and t['type']=='WAIT' and t['end']==i.horizon:t['start']=ret['end']
cm=max(a['end'] for a in actions if a['type']=='D_sink')
p=assemble(i,actions=actions,assignments=orig['assignments'],vehicle_sequences=orig['vehicle_sequences'],vehicle_timeline=timeline,trajectories=trajectories,code_snapshot=SNAPSHOT,solver_version=orig['solver_version'],method='reservation_decomposition',metadata={'bound_kind':'trivial_nonnegative','audit_origin':'MANUAL_SYNCHRONIZED_PROCESS_AND_ARMS_NOT_PRODUCTION_SCHEDULER','reasoning':'Job0 machine waits after L until17; both process17..37, U37..38, C38..39. J0 reaches sink41, unload41..42;J1 sink44,unload44..45. Full path/parking validated.'},status='FEASIBLE',objective=cm,best_bound=0.,gap=1.,runtime=0.,build_runtime=0.,solver_invoked=False,diagnostics=['Hand-specified parallel witness, not original scheduler; no optimality claim.'])
b=verify_bundle(i,p,code_snapshot=SNAPSHOT);b['instance']=i.model_dump();dump(out/'bundle.json',b);dump(out/'plan.json',p.model_dump());dump(out/'instance.json',i.model_dump());dump(out/'report.json',b['report'])
if b['report']['executable']:
 dump(out/'concurrency.json',measure(b['plan'],b['trace']));(out/'animation.html').write_text(html(i,b['trajectories'],b['trace'],b['report']));(out/'gantt.svg').write_text(gantt(b['trace']))
print(json.dumps({'objective':cm,'executable':b['report']['executable'],'diagnostics':b['report']['diagnostics']}))
