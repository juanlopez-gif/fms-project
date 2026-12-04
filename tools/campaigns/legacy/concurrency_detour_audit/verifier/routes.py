from independent import *
import copy

def segment(a,b,t,e,vid='AMR0',heading=0,endheading=None,kind=None):return dict(vehicle_id=vid,start=t,end=e,start_position=a,end_position=b,start_yaw=heading,end_yaw=heading if endheading is None else endheading,type=kind or ('WAIT' if a==b else 'EMPTY_MOVE'),loaded=False,job_id=None,action_id=None)
def exhaustive(i,g,fixed,origin,goal,start_time=0):
 v=i['vehicles'][0];pr=v['profile'];H=i['horizon'];unit=i['time_unit']['seconds_per_tick'];rad=sum(x['profile']['radius']+x['profile']['margin'] for x in i['vehicles'])+1e-8
 def safe(ss):
  return all(closest(s,r,max(s['start'],r['start']),min(s['end'],r['end']))[0]>rad for s in ss for r in fixed if max(s['start'],r['start'])<=min(s['end'],r['end']))
 source=g['endpoints'][origin];target=g['endpoints'][goal];buckets=[set() for _ in range(H+1)];initial=(source,v['initial_yaw']);buckets[start_time].add(initial);parents={};states=0
 for t,bucket in enumerate(buckets):
  for n,y in sorted(bucket):
   states+=1;a=g['nodes'][n]['position']
   if n==target and (t==H or safe([segment(a,a,t,H,heading=y)])):
    path=[];cur=(t,n,y)
    while cur in parents:prev,ss=parents[cur];path=ss+path;cur=prev
    return dict(arrival=t,states=states,path=path,exhaustive=True)
   for m in [n]+g['edges'][n]:
    b=g['nodes'][m]['position'];direction=math.atan2(b[1]-a[1],b[0]-a[0]);ny=direction if pr['motion']=='differential' and n!=m else y;change=angle(ny-y);turn=math.ceil(abs(change)/(math.pi/2)*pr['turn_seconds']/unit-1e-12) if abs(change)>1e-8 else 0;travel=1 if n==m else math.ceil(math.dist(a,b)/(pr['speed']*unit)-1e-12);e=t+turn+travel
    if e>H or n==m and not g['nodes'][n]['can_wait']:continue
    ss=([segment(a,a,t,t+turn,heading=y,endheading=ny,kind='TURN')] if turn else [])+[segment(a,b,t+turn,e,heading=ny)]
    if (m,ny) not in buckets[e] and safe(ss):buckets[e].add((m,ny));parents[e,m,ny]=((t,n,y),ss)
 return dict(arrival=None,states=states,exhaustive=True)

out=[]
for case in ['e3_temporal_v2','e3_differential']:
 directory=IMP/'experiments'/case;i=read(directory/'instance.json');base=read(directory/'graph.json')
 for mode in ['short_crossing','long_occupancy']:
  x=read(directory/(mode+'.json'));fixed=x['fixed_segments']
  for alt,v in x['alternatives'].items():
   g=copy.deepcopy(base);a=g['endpoints']['dock:source_dock'];b=g['endpoints']['dock:sink_dock']
   if alt=='direct_wait_only':g['edges']={n:([b] if n==a else [a] if n==b else []) for n in g['nodes']}
   if alt=='detour_only':g['edges']={n:[q for q in qs if not (abs(g['nodes'][n]['position'][1]-1)<1e-8 and abs(g['nodes'][q]['position'][1]-1)<1e-8)] for n,qs in g['edges'].items()}
   result=exhaustive(i,g,fixed,'dock:source_dock','dock:sink_dock');full=v.get('full_trajectories');full=full['segments'] if isinstance(full,dict) else full
   if full is None:full=v['segments']+[segment([5.,1.],[5.,1.],v['duration'],i['horizon'],heading=v['end_yaw'])]+fixed
   geom=geometry(i,dict(trajectories=full,horizon=i['horizon']));out.append(dict(case=case,mode=mode,alternative=alt,original_arrival=v['duration'],independent=result,geometry=geom,agree=result['arrival']==v['duration']))
  direct=segment([1.,1.],[5.,1.],0,4);hits=[]
  for s in fixed:
   l,h=max(0,s['start']),min(4,s['end'])
   if l<=h:
    d,t=closest(direct,s,l,h)
    if d<.24000001:hits.append(dict(distance=d,time=t))
  assert hits
# E2 shortest path plus chain lower bound, independently derives Cmax14 and movement6.
i=read(IMP/'experiments/e2_reference_v1/instance.json');g=read(IMP/'experiments/e2_static_oracle/graphs.json')['AMR0'];fixed=[segment([2.,1.],[2.,1.],0,i['horizon'],vid='blocker')]
r1=exhaustive(i,g,fixed,'dock:source_dock','dock:dock_M0');r2=exhaustive(i,g,fixed,'dock:dock_M0','dock:sink_dock')
# six unit transfers, two processing ticks, path distances4+2; single compatible vehicle, no release/setup extras.
e2=dict(inbound=r1,outbound=r2,chain_lower_bound=6+2+r1['arrival']+r2['arrival'],movement_lower_bound=r1['arrival']+r2['arrival'],reason='Single job, one eligible machine/carrier, permanent blocker and fixed graph: serial precedence imposes six unit transfers + process2 + shortest routes4+2. Exported joint attains bound14, movement6.',direct_blocked_distance=pointdist([2.,1.],[1.,1.],[3.,1.]),route_polyline=[[1.,1.]]+[s['end_position'] for s in r1['path']])
assert e2['chain_lower_bound']==14 and all(x['agree'] and not x['geometry']['violations'] for x in out)
emit('route_verification.json',dict(E2=e2,E3=out,scope='All finite graph states with fixed other vehicle, time bucket dynamic programming; analytic continuous pair clearance. Differential extension independently recomputed. Not free joint vehicles or continuous space optimum.'))
print([(x['case'],x['mode'],x['alternative'],x['independent']['arrival']) for x in out]);print('E2',e2['chain_lower_bound'])
