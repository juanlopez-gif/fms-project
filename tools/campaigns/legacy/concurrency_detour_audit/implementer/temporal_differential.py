"""Supplementary differential-drive abstraction, with explicit turn durations; no hardware calibration claim."""
from common import *
import copy,math
from fms.domain.schemas import Instance,load_instance
from fms.routing.graph import build_graph
from fms.routing.reservations import route,ReservationTable,stationary
from fms.validation.spatial import verify
raw=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump();raw['instance_id']='audit_temporal_differential';raw['horizon']=40;raw['vehicles'][0]['profile'].update(motion='differential',turn_seconds=1.)
v=copy.deepcopy(raw['vehicles'][0]);v.update(id='crossing',initial_position=[3.,.4],initial_yaw=math.pi/2,initial_location_ref=None,compatible_load_classes=['unused']);raw['vehicles'].append(v);i=Instance.model_validate(raw);moving,cross=i.vehicles;g=build_graph(i,moving)
def seg(s,e,a,b):return dict(vehicle_id=cross.id,type='EMPTY_MOVE',start=s,end=e,start_position=a,end_position=b,start_yaw=math.pi/2,end_yaw=math.pi/2,loaded=False,action_id=None,job_id=None)
out=BASE/'experiments/e3_differential';out.mkdir(parents=True,exist_ok=False);dump(out/'instance.json',i.model_dump());dump(out/'graph.json',g)
for mode in ['short_crossing','long_occupancy']:
 if mode=='short_crossing':fixed=[stationary(cross.id,[3.,.4],math.pi/2,0,1),seg(1,3,[3.,.4],[3.,1.6]),stationary(cross.id,[3.,1.6],math.pi/2,3,i.horizon)]
 else:fixed=[seg(0,1,[3.,.4],[3.,1.]),stationary(cross.id,[3.,1.],math.pi/2,1,20),seg(20,21,[3.,1.],[3.,1.6]),stationary(cross.id,[3.,1.6],math.pi/2,21,i.horizon)]
 results={}
 for alternative in ['free','direct_wait_only','detour_only']:
  graph=copy.deepcopy(g);a=graph['endpoints']['dock:source_dock'];b=graph['endpoints']['dock:sink_dock']
  if alternative=='direct_wait_only':graph['edges']={n:([b] if n==a else [a] if n==b else []) for n in graph['nodes']}
  elif alternative=='detour_only':graph['edges']={n:[q for q in edges if not (abs(graph['nodes'][n]['position'][1]-1)<1e-10 and abs(graph['nodes'][q]['position'][1]-1)<1e-10)] for n,edges in graph['edges'].items()}
  begin=time.monotonic();r=route(i,moving,'dock:source_dock','dock:sink_dock',reservations=ReservationTable(i,fixed),graph=graph,start_time=0,hold_until=i.horizon,max_seconds=30);r['wall_seconds']=time.monotonic()-begin
  if r['status']=='FOUND':
   tr=dict(instance_hash=i.content_hash(),code_snapshot=SNAPSHOT,horizon=i.horizon,segments=r['segments']+[stationary(moving.id,[5.,1.],r['end_yaw'],r['duration'],i.horizon)]+fixed)
   report=verify(i,tr);assert report['valid'],report;r.update(full_trajectories=tr,validation=report,turn_ticks=sum(s['end']-s['start'] for s in r['segments'] if s['type']=='TURN'),translation_ticks=sum(s['end']-s['start'] for s in r['segments'] if s['type']=='EMPTY_MOVE'),wait_ticks=sum(s['end']-s['start'] for s in r['segments'] if s['type']=='WAIT'))
  results[alternative]=r
 dump(out/(mode+'.json'),dict(scope='differential simulated profile, original route with fixed other trajectory; no joint two-free-vehicle optimality claim, no exhaustive differential certificate',fixed_segments=fixed,alternatives=results));print(mode,{k:(r['status'],r['duration'],r.get('turn_ticks')) for k,r in results.items()},flush=True)
