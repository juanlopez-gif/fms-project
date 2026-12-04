"""Audit metric instrument: endpoint sweep, positive half-open intersections, identity sets."""
from itertools import combinations
import math
CATEGORIES=['translation','translation_loaded','translation_empty','turn','physical_motion','vehicle_service','processing','handling','active_jobs','machine_occupation']
def intervals(plan):
 rows=[]
 def add(c,s,e,r,j,ident,source):
  if e>s and r is not None:rows.append(dict(category=c,start=s,end=e,resource=r,job=j,id=ident,source=source))
 for a in plan['actions']:
  k=a['type'];s=a['start'];e=a['end'];j=a['job_id'];ident=a['id']
  if k=='PROCESS':add('processing',s,e,a['machine_id'],j,ident,'action');add('active_jobs',s,e,j,j,ident,'action')
  if k in {'C_source','C','D','D_sink','L','U'}:
   arm=a.get('arm_id') or next((r['id'] for r in a['resources'] if r['kind']=='arm'),None)
   add('handling',s,e,arm,j,ident,'action');add('active_jobs',s,e,j,j,ident,'action')
   if k in {'C_source','C','D','D_sink'}:add('vehicle_service',s,e,a.get('vehicle_id'),j,ident,'action')
 for n,a in enumerate(plan['trajectories']):
  k=a['type'];s=a['start'];e=a['end'];v=a['vehicle_id'];j=a.get('job_id');ident=a.get('action_id') or f'trajectory:{n}'
  moving=k in {'MOVE','EMPTY_MOVE'} and math.dist(a['start_position'],a['end_position'])>1e-10
  if moving:
   for c in ['translation','physical_motion','translation_loaded' if a['loaded'] else 'translation_empty']:add(c,s,e,v,j,ident,'trajectory:'+str(n))
  if k=='TURN':add('turn',s,e,v,j,ident,'trajectory:'+str(n));add('physical_motion',s,e,v,j,ident,'trajectory:'+str(n))
  if (moving or k=='TURN') and a['loaded'] and j:add('active_jobs',s,e,j,j,ident,'trajectory:'+str(n))
 for a in plan.get('resource_reservations',[]):
  if a['kind']=='machine':add('machine_occupation',a['start'],a['end'],a['resource_id'],a['job_id'],a['operation_id'],'reservation')
 return rows

def sweep(rows,lo,hi):
 points=sorted({lo,hi}|{max(lo,min(hi,r[x])) for r in rows for x in ['start','end']})
 totals={c:dict(max_count=0,resource_ticks=0,duration_ge2=0,duration_active=0,witnesses=[],timeline=[]) for c in CATEGORIES}
 cross={a+'__'+b:dict(duration=0,duration_distinct_jobs=0,witnesses=[]) for a,b in [('processing','translation'),('processing','handling'),('translation','handling')]}
 for s,e in zip(points,points[1:]):
  if e<=s:continue
  active={c:[r for r in rows if r['category']==c and r['start']<e and r['end']>s] for c in CATEGORIES}
  for c,rr in active.items():
   ids=sorted({r['resource'] for r in rr});n=len(ids);t=totals[c];t['max_count']=max(t['max_count'],n);t['resource_ticks']+=n*(e-s);t['duration_ge2']+=(e-s)*(n>=2);t['duration_active']+=(e-s)*(n>0)
   if n:t['timeline'].append(dict(start=s,end=e,count=n,resources=ids))
   if n>=2:t['witnesses'].append(dict(start=s,end=e,resources=ids,jobs=sorted({r['job'] for r in rr if r['job']}),events=rr))
  for key,t in cross.items():
   a,b=key.split('__');aa,bb=active[a],active[b]
   if aa and bb:
    t['duration']+=e-s;distinct=any(x['job'] and y['job'] and x['job']!=y['job'] for x in aa for y in bb)
    t['duration_distinct_jobs']+=(e-s)*distinct;t['witnesses'].append(dict(start=s,end=e,distinct_jobs=distinct,left=aa,right=bb))
 for t in totals.values():t['percent_ge2']=100*t['duration_ge2']/(hi-lo) if hi>lo else 0
 for t in cross.values():t['percent_distinct_jobs']=100*t['duration_distinct_jobs']/(hi-lo) if hi>lo else 0
 return dict(window=[lo,hi],denominator=hi-lo,categories=totals,cross_categories=cross)

def measure(plan,trace=None):
 rows=intervals(plan);cm=max(a['end'] for a in plan['actions'] if a['type']=='D_sink');start=min((r['start'] for r in rows if r['category']!='machine_occupation'),default=0);h=plan['horizon']
 waits={}
 for lo,hi,name in [(0,cm,'productive'),(cm,h,'tail')]:
  for loaded in [False,True]:waits[name+('_loaded' if loaded else '_empty')]=sum(max(0,min(hi,s['end'])-max(lo,s['start'])) for s in plan['trajectories'] if s['type']=='WAIT' and s['loaded']==loaded)
 ends={e['action']['id']:e['action'] for e in trace.get('events',[]) if e['type']=='END'} if trace else None
 link=all(ends.get(a['id'])==a for a in plan['actions']) if ends is not None else None
 return dict(makespan=cm,reported_objective=plan['objective'],reported_movement=plan['movement_objective'],computed_movement=sum(s['end']-s['start'] for s in plan['trajectories'] if s['type'] in {'MOVE','EMPTY_MOVE','TURN'}),wait_ticks=waits,replay_action_identity=link,intervals=rows,productive=sweep(rows,0,cm),active_window=sweep(rows,start,cm),full_horizon=sweep(rows,0,h))

def selftest():
 def r(s,e,res,j='J'):return dict(category='translation',start=s,end=e,resource=res,job=j,id=res,source='synthetic')
 assert sweep([r(0,1,'v0'),r(1,2,'v1')],0,2)['categories']['translation']['duration_ge2']==0
 assert sweep([r(0,2,'v0'),r(1,3,'v1')],0,3)['categories']['translation']['duration_ge2']==1
 assert sweep([r(0,2,'v0'),r(1,3,'v0')],0,3)['categories']['translation']['max_count']==1
 p=dict(actions=[dict(id='a',type='C',start=0,end=2,job_id='J',vehicle_id='v',resources=[dict(kind='arm',id='R'),dict(kind='vehicle',id='v')])],trajectories=[dict(type='WAIT',vehicle_id='parked',start=0,end=5,start_position=[1,1],end_position=[1,1],loaded=False),dict(type='EMPTY_MOVE',vehicle_id='v2',start=2,end=3,start_position=[0,0],end_position=[1,0],loaded=False)])
 rows=intervals(p);m=sweep(rows,0,5);assert m['categories']['active_jobs']['max_count']==1 and m['categories']['translation']['duration_active']==1
 p['actions'].append(dict(id='long',type='MOVE',start=0,end=8,job_id='K',resources=[]));assert sweep(intervals(p),0,8)['categories']['active_jobs']['duration_active']==2
 return {'passed':True,'cases':['half-open boundaries','positive overlap','resource union','transfer dedup','parked ignored','empty trajectory only','MOVE envelope with wait not active']}
if __name__=='__main__':print(selftest())
