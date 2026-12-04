from common import *
import copy,math,collections
from fms.domain.schemas import Instance,load_instance
from fms.routing.graph import build_graph
from fms.routing.reservations import route,ReservationTable,stationary
from fms.validation.spatial import verify
raw=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump();raw['instance_id']='audit_temporal_routes';v=copy.deepcopy(raw['vehicles'][0]);v.update(id='crossing',initial_position=[3.,.4],initial_location_ref=None,compatible_load_classes=['unused']);raw['vehicles'].append(v);i=Instance.model_validate(raw);moving=i.vehicles[0];cross=i.vehicles[1];g=build_graph(i,moving)
def segment(s,e,a,b):return dict(vehicle_id=cross.id,type='EMPTY_MOVE',start=s,end=e,start_position=a,end_position=b,start_yaw=0.,end_yaw=0.,loaded=False,action_id=None,job_id=None)
def separate(a,b):
 lo=max(a['start'],b['start']);hi=min(a['end'],b['end'])
 if lo>hi:return True
 def pv(x,t):
  dt=x['end']-x['start'];vel=[(x['end_position'][k]-x['start_position'][k])/dt if dt else 0 for k in [0,1]]
  return [x['start_position'][k]+vel[k]*(t-x['start']) for k in [0,1]],vel
 pa,va=pv(a,lo);pb,vb=pv(b,lo);r=[pa[k]-pb[k] for k in [0,1]];vel=[va[k]-vb[k] for k in [0,1]];den=sum(x*x for x in vel);t=max(0,min(hi-lo,-sum(r[k]*vel[k] for k in [0,1])/den)) if den else 0
 return sum((r[k]+t*vel[k])**2 for k in [0,1])>(moving.profile.radius+moving.profile.margin+cross.profile.radius+cross.profile.margin+1e-8)**2

def exhaustive(graph,reserved):
 # Breadth over all finite node/time states, independent relative-line collision formula.
 start=graph['endpoints']['dock:source_dock'];goal=graph['endpoints']['dock:sink_dock'];states={(start,0)};parents={};best=None
 for t in range(i.horizon+1):
  for node,when in sorted(states.copy()):
   if when!=t:continue
   p=graph['nodes'][node]['position']
   if node==goal:
    hold=stationary(moving.id,p,0,t,i.horizon)
    if all(separate(hold,r) for r in reserved):best=(node,t);break
   for nxt in [node]+graph['edges'][node]:
    q=graph['nodes'][nxt]['position'];dt=1 if node==nxt else math.ceil(math.dist(p,q)/(moving.profile.speed*i.time_unit.seconds_per_tick))
    if t+dt>i.horizon or node==nxt and not graph['nodes'][node]['can_wait']:continue
    seg=dict(vehicle_id=moving.id,type='WAIT' if node==nxt else 'EMPTY_MOVE',start=t,end=t+dt,start_position=p,end_position=q,start_yaw=0.,end_yaw=0.,loaded=False,action_id=None,job_id=None)
    if all(separate(seg,r) for r in reserved) and (nxt,t+dt) not in states:states.add((nxt,t+dt));parents[nxt,t+dt]=((node,t),seg)
  if best:break
 path=[];s=best
 while s and s!=(start,0):s,seg=parents[s];path.append(seg)
 return dict(exhaustive=True,arrival=best[1] if best else None,states=len(states),segments=list(reversed(path)),scope='generated finite graph, holonomic fixed reservation; not jointly free both vehicles')

out=BASE/'experiments/e3_temporal_v2';out.mkdir(parents=True,exist_ok=False);dump(out/'instance.json',i.model_dump());dump(out/'graph.json',g)
for mode in ['short_crossing','long_occupancy']:
 if mode=='short_crossing':fixed=[stationary(cross.id,[3.,.4],0,0,1),segment(1,3,[3.,.4],[3.,1.6]),stationary(cross.id,[3.,1.6],0,3,i.horizon)]
 else:fixed=[segment(0,1,[3.,.4],[3.,1.]),stationary(cross.id,[3.,1.],0,1,10),segment(10,11,[3.,1.],[3.,1.6]),stationary(cross.id,[3.,1.6],0,11,i.horizon)]
 results={}
 for alternative in ['free','direct_wait_only','detour_only']:
  graph=copy.deepcopy(g);a=graph['endpoints']['dock:source_dock'];b=graph['endpoints']['dock:sink_dock']
  if alternative=='direct_wait_only':graph['edges']={n:([b] if n==a else [a] if n==b else []) for n in graph['nodes']}
  elif alternative=='detour_only':
   # Geometric detour requires leaving the direct y=1 corridor: remove ALL collinear corridor edges.
   graph['edges']={n:[q for q in edges if not (abs(graph['nodes'][n]['position'][1]-1)<1e-10 and abs(graph['nodes'][q]['position'][1]-1)<1e-10)] for n,edges in graph['edges'].items()}
  begin=time.monotonic();r=route(i,moving,'dock:source_dock','dock:sink_dock',reservations=ReservationTable(i,fixed),graph=graph,start_time=0,hold_until=i.horizon,max_seconds=30);r['wall_seconds']=time.monotonic()-begin
  oracle=exhaustive(graph,fixed);r['oracle']=oracle
  if r['status']=='FOUND':
   arrival=r['duration'];segments=r['segments']+[stationary(moving.id,[5.,1.],r['end_yaw'],arrival,i.horizon)]+fixed
   export=dict(instance_hash=i.content_hash(),code_snapshot=SNAPSHOT,horizon=i.horizon,segments=segments);report=verify(i,export);assert report['valid'],report
   assert arrival==oracle['arrival'];r['validation']=report;r['full_trajectories']=export;r['translation_ticks']=sum(s['end']-s['start'] for s in r['segments'] if s['type']=='EMPTY_MOVE');r['wait_ticks']=sum(s['end']-s['start'] for s in r['segments'] if s['type']=='WAIT')
  results[alternative]=r
 # uncoordinated straight trajectory must be rejected; all other vehicle remains present.
 direct=dict(vehicle_id=moving.id,type='EMPTY_MOVE',start=0,end=4,start_position=[1.,1.],end_position=[5.,1.],start_yaw=0.,end_yaw=0.,loaded=False,action_id=None,job_id=None)
 invalid=dict(instance_hash=i.content_hash(),code_snapshot=SNAPSHOT,horizon=i.horizon,segments=[direct,stationary(moving.id,[5.,1.],0,4,i.horizon)]+fixed)
 bad=verify(i,invalid);assert not bad['valid'];dump(out/(mode+'.json'),dict(fixed_segments=fixed,alternatives=results,uncoordinated_rejection=bad))
 print(mode,{k:(v['status'],v['duration']) for k,v in results.items()},flush=True)
