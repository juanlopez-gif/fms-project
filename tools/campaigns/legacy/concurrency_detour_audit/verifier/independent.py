"""Independent audit: raw JSON only, no fms or implementer imports.
Measures via interior-point query, geometry via quadratic relative separation.
"""
import json,math,hashlib,time,sys,itertools
from pathlib import Path
ROOT=Path('/home/isecapstone/fms_project'); OUT=ROOT/'artifacts/concurrency_detour_audit/verifier'; IMP=ROOT/'artifacts/concurrency_detour_audit/implementer'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canonical(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def emit(name,x): (OUT/name).write_text(json.dumps(x,indent=2,ensure_ascii=False))
def pos(s,t):
 u=(t-s['start'])/(s['end']-s['start']);return [a+(b-a)*u for a,b in zip(s['start_position'],s['end_position'])]
def closest(a,b,l,h):
 # Interpolate endpoints, minimize quadratic on normalized overlap u in [0,1].
 r=[x-y for x,y in zip(pos(a,l),pos(b,l))];q=[x-y-r[k] for k,(x,y) in enumerate(zip(pos(a,h),pos(b,h)))];den=sum(x*x for x in q);u=max(0,min(1,-sum(x*y for x,y in zip(r,q))/den)) if den else 0
 return math.sqrt(sum((x+u*y)**2 for x,y in zip(r,q))),l+u*(h-l)
def pointdist(p,a,b):
 d=[y-x for x,y in zip(a,b)];den=sum(x*x for x in d);u=max(0,min(1,sum((p[k]-a[k])*d[k] for k in range(2))/den)) if den else 0
 return math.dist(p,[a[k]+u*d[k] for k in range(2)])
def boxdist(a,b,lo,hi):
 # convex piecewise quadratic distance to rectangle, split at coordinate crossings.
 d=[b[k]-a[k] for k in range(2)];cuts={0.,1.}
 for k in range(2):
  if d[k]:cuts.update((v-a[k])/d[k] for v in (lo[k],hi[k]) if 0<(v-a[k])/d[k]<1)
 cuts=sorted(cuts);cand=list(cuts)
 for l,h in zip(cuts,cuts[1:]):
  u=(l+h)/2;terms=[]
  for k in range(2):
   z=a[k]+u*d[k]
   if z<lo[k]:terms.append((a[k]-lo[k],d[k]))
   elif z>hi[k]:terms.append((a[k]-hi[k],d[k]))
  den=sum(y*y for x,y in terms)
  if den:cand.append(max(l,min(h,-sum(x*y for x,y in terms)/den)))
 return min(math.sqrt(sum(max(lo[k]-a[k]-u*d[k],0,a[k]+u*d[k]-hi[k])**2 for k in range(2))) for u in cand)
def angle(x):return (x+math.pi)%(2*math.pi)-math.pi

def records(p):
 out=[]
 def add(c,s,e,r,j,aid):
  if e>s:out.append((c,s,e,r,j,aid))
 for a in p['actions']:
  if not a.get('presence',True):continue
  s,e,j,aid=a['start'],a['end'],a.get('job_id'),a['id']
  if a['type']=='PROCESS':add('processing',s,e,a['machine_id'],j,aid);add('active_jobs',s,e,j,j,aid)
  if a['type'] in {'C_source','D','L','U','C','D_sink'}:
   for r in a['resources']:
    if r['kind']=='arm':add('handling',s,e,r['id'],j,aid)
   if a['type'] in {'C_source','D','C','D_sink'}:add('vehicle_service',s,e,a['vehicle_id'],j,aid)
   add('active_jobs',s,e,j,j,aid)
 for s in p['trajectories']:
  j=s.get('job_id');typ=s['type'];a,b=s['start'],s['end'];v=s['vehicle_id'];aid=s.get('action_id')
  trans=typ in {'MOVE','EMPTY_MOVE'} and math.dist(s['start_position'],s['end_position'])>1e-9
  if trans or typ=='TURN':
   add('physical_motion',a,b,v,j,aid);add('translation' if trans else 'turning',a,b,v,j,aid)
   add(('translation_' if trans else 'turning_')+('loaded' if s['loaded'] else 'empty'),a,b,v,j,aid)
   if s['loaded'] and j:add('active_jobs',a,b,j,j,aid)
 for r in p['resource_reservations']:
  if r['kind']=='machine':add('machine_occupancy',r['start'],r['end'],r['resource_id'],r.get('job_id'),r.get('operation_id'))
 return out

def count(rows,lo,hi):
 # Query original intervals at each open cell midpoint; resources are sets.
 cats=sorted(set(x[0] for x in rows));bounds=sorted({lo,hi}|{max(lo,min(hi,x[k])) for x in rows for k in (1,2)});ans={c:dict(max_count=0,resource_ticks=0,duration_ge2=0,timeline=[],max_witness=None) for c in cats};pairs={a+'__'+b:dict(duration=0,different_jobs_duration=0,witness=None) for a,b in [('processing','translation'),('processing','handling'),('translation','handling')]}
 for s,e in zip(bounds,bounds[1:]):
  t=(s+e)/2;active={c:[x for x in rows if x[0]==c and x[1]<=t<x[2]] for c in cats}
  for c,xs in active.items():
   ids=sorted({x[3] for x in xs});n=len(ids);v=ans[c];v['resource_ticks']+=(e-s)*n;v['duration_ge2']+=(e-s)*(n>=2)
   if n>v['max_count']:v['max_count']=n;v['max_witness']={'start':s,'end':e,'resources':ids,'records':xs}
   if v['timeline'] and v['timeline'][-1][2]==n:v['timeline'][-1][1]=e
   else:v['timeline'].append([s,e,n])
  for key,v in pairs.items():
   a,b=key.split('__');xs,ys=active.get(a,[]),active.get(b,[])
   if xs and ys:v['duration']+=e-s
   different=[(x,y) for x in xs for y in ys if x[4] is not None and y[4] is not None and x[4]!=y[4]]
   if different:
    v['different_jobs_duration']+=e-s
    if v['witness'] is None:v['witness']={'start':s,'end':e,'records':different[0]}
 for v in ans.values():v['percentage_ge2']=100*v['duration_ge2']/(hi-lo) if hi>lo else 0
 return {'window':[lo,hi],'categories':ans,'cross':pairs}

def geometry(i,p):
 segs=p['trajectories'];vs={x['id']:x for x in i['vehicles']};H=p['horizon'];dt=i['time_unit']['seconds_per_tick'];bad=[];minimum={'clearance':1e100};solids=[x for typ in ('machines','arms','buffers') for x in i[typ]]
 def fail(kind,**data):bad.append(dict(kind=kind,**data))
 groups={v:sorted([s for s in segs if s['vehicle_id']==v],key=lambda s:s['start']) for v in vs}
 for vid,ss in groups.items():
  v=vs[vid];pr=v['profile'];rad=pr['radius']+pr['margin'];tol=max(1e-8,i.get('spatial_config',{}).get('tolerance',1e-8))
  if not ss:fail('missing_vehicle',v=vid);continue
  if ss[0]['start']!=0 or ss[-1]['end']!=H:fail('coverage',v=vid)
  if math.dist(ss[0]['start_position'],v['initial_position'])>1e-8:fail('initial_position',v=vid)
  for a,b in zip(ss,ss[1:]):
   if a['end']!=b['start'] or math.dist(a['end_position'],b['start_position'])>1e-8 or abs(angle(a['end_yaw']-b['start_yaw']))>1e-8:fail('continuity',v=vid,t=b['start'])
  for s in ss:
   a,b=s['start_position'],s['end_position'];dur=s['end']-s['start'];length=math.dist(a,b)
   if dur<=0:fail('nonpositive',v=vid);continue
   if length>pr['speed']*dt*dur+1e-8:fail('speed',v=vid,t=s['start'])
   if s['type'] not in ('MOVE','EMPTY_MOVE') and length>1e-8:fail('stationary',v=vid,t=s['start'])
   if pr['motion']=='differential':
    if length>1e-8 and (abs(angle(math.atan2(b[1]-a[1],b[0]-a[0])-s['start_yaw']))>1e-8 or abs(angle(s['start_yaw']-s['end_yaw']))>1e-8):fail('heading',v=vid,t=s['start'])
    if abs(angle(s['end_yaw']-s['start_yaw']))>1e-8 and (s['type']!='TURN' or dur*dt+1e-8<pr['turn_seconds']):fail('turn',v=vid,t=s['start'])
   if min(*a,*b,i['layout']['width']-a[0],i['layout']['width']-b[0],i['layout']['height']-a[1],i['layout']['height']-b[1])<=rad+tol:fail('wall',v=vid,t=s['start'])
   for solid in solids:
    if pointdist(solid['position'],a,b)<=rad+solid['radius']+tol:fail('solid',v=vid,t=s['start'],solid=solid['id'])
   for obs in i['obstacles']:
    if boxdist(a,b,obs['minimum'],obs['maximum'])<=rad+tol:fail('obstacle',v=vid,t=s['start'],solid=obs['id'])
  if v.get('terminal_parking_id'):
   park=next(x for x in i['parking_slots'] if x['id']==v['terminal_parking_id'])
   if math.dist(ss[-1]['end_position'],park['position'])>1e-8:fail('terminal',v=vid)
 for va,vb in itertools.combinations(vs,2):
  required=sum(vs[v]['profile']['radius']+vs[v]['profile']['margin'] for v in (va,vb))+max(1e-8,i.get('spatial_config',{}).get('tolerance',1e-8))
  for a in groups[va]:
   for b in groups[vb]:
    l,h=max(a['start'],b['start']),min(a['end'],b['end'])
    if l>h:continue
    d,t=closest(a,b,l,h)
    if d-required<minimum['clearance']:minimum=dict(clearance=d-required,distance=d,time=t,vehicles=[va,vb],segments=[a,b])
    if d<=required:fail('collision',v=[va,vb],t=t,distance=d,required=required)
 return dict(violations=bad,minimum_pair_clearance=minimum if len(vs)>1 else None,segments=len(segs),full_horizon=H)

def semantic(i,b):
 p=b['plan'];aa=[a for a in p['actions'] if a.get('presence',True)];segs=p['trajectories'];bad=[]
 def fail(kind,**kw):bad.append(dict(kind=kind,**kw))
 ends={e['action']['id']:e for e in b['trace']['events'] if e['type']=='END'}
 for a in aa:
  if a['id'] not in ends or ends[a['id']]['timestamp']!=a['end'] or ends[a['id']]['action']!=a:fail('replay_action',action=a['id'])
 # Resource exclusions independently derived from actions; buffers/machines from chain endpoints.
 res={}; expected=[]
 def reserve(k,r,s,e,j):
  if e>s:res.setdefault((k,r),[]).append((s,e,j));expected.append((k,r,s,e,j))
 for a in aa:
  if a['type'] not in ('MOVE','PROCESS'):
   for r in a['resources']:
    if r['kind'] in ('arm','dock','vehicle'):reserve(r['kind'],r['id'],a['start'],a['end'],a.get('job_id'))
 for job in i['jobs']:
  ja=sorted([a for a in aa if a.get('job_id')==job['id']],key=lambda a:(a['start'],a['end'])); previous=None;cargo={v['id']:None for v in i['vehicles']};state=('source','source')
  for a in ja:
   if previous and a['start']<previous['end']:fail('job_overlap',job=job['id'],action=a['id'])
   if a['type']=='MOVE':
    if state!=('vehicle',a['vehicle_id']):fail('move_custody',action=a['id'],state=state)
   elif a['type']=='PROCESS':
    if state!=('machine',a['machine_id']):fail('process_custody',action=a['id'])
   else:
    origin=a['origin'];dest=a['destination']
    if state!=(origin['kind'],origin['id']):fail('transfer_custody',action=a['id'],state=state,origin=origin)
    state=(dest['kind'],dest['id'])
   previous=a
  if state!=('sink','sink'):fail('not_delivered',job=job['id'],state=state)
  if ja and ja[0]['start']<math.ceil(job.get('release',0)/i['time_unit']['seconds_per_tick']):fail('release',job=job['id'])
  for op in job['operations']:
   ops={a['type']:a for a in ja if a.get('operation_id')==op['id']}
   if not all(k in ops for k in ('D','L','PROCESS','U','C')):fail('chain_missing',job=job['id'],op=op['id']);continue
   m=next(m for m in i['machines'] if m['id']==ops['PROCESS']['machine_id'])
   reserve('machine',m['id'],ops['L']['start'],ops['U']['end'],job['id']);reserve('buffer',m['in_buffer'],ops['D']['start'],ops['L']['end'],job['id']);reserve('buffer',m['out_buffer'],ops['U']['start'],ops['C']['end'],job['id'])
 for (kind,r),ints in res.items():
  cap=next((x['capacity'] for x in i['buffers'] if x['id']==r),1) if kind=='buffer' else 1
  for t in {x[k] for x in ints for k in (0,1)}:
   if sum(s<=t<e for s,e,j in ints)>cap:fail('resource_capacity',resource=r,time=t)
 # Check segment custody from last load/unload action before midpoint and service coverage.
 for s in segs:
  t=(s['start']+s['end'])/2;v=s['vehicle_id'];moves=[a for a in aa if a['type']=='MOVE' and a.get('vehicle_id')==v and a['start']<=t<a['end']]
  if s['type'] in ('MOVE','TURN') and s['loaded'] and (len(moves)!=1 or moves[0]['job_id']!=s.get('job_id')):fail('loaded_segment_link',v=v,t=t)
 for a in aa:
  if a['type'] in ('C_source','D','C','D_sink'):
   covered=sum(max(0,min(a['end'],s['end'])-max(a['start'],s['start'])) for s in segs if s['type']=='SERVICE' and s.get('action_id')==a['id'] and s['vehicle_id']==a['vehicle_id'])
   if abs(covered-(a['end']-a['start']))>1e-8:fail('service_coverage',action=a['id'])
 stored={(r['kind'],r['resource_id'],r['start'],r['end'],r.get('job_id')) for r in p['resource_reservations']}
 for r in expected:
  if r[0] in ('machine','buffer') and r not in stored:fail('missing_reservation',reservation=r)
 return dict(violations=bad,actions=len(aa),replay_end_count=len(ends),resource_intervals=len(expected))

def audit(path):
 b=read(path);p=b['plan'];i=b['instance'];rows=records(p);C=max(a['end'] for a in p['actions'] if a['type']=='D_sink');start=min(r[1] for r in rows);wait={}
 for l,h,n in [(0,C,'productive'),(C,p['horizon'],'tail')]:
  for loaded in (False,True):wait[n+('_loaded' if loaded else '_empty')]=sum(max(0,min(h,s['end'])-max(l,s['start'])) for s in p['trajectories'] if s['type']=='WAIT' and s['loaded']==loaded)
 return dict(path=str(path.relative_to(ROOT)),sha256=sha(path),instance=i['instance_id'],method=p.get('method'),status=p['status'],Cmax=C,H=p['horizon'],reported_movement=p.get('movement_objective'),movement=sum(s['end']-s['start'] for s in p['trajectories'] if s['type'] in ('MOVE','EMPTY_MOVE','TURN')),wait=wait,windows=[count(rows,0,C),count(rows,start,C),count(rows,0,p['horizon'])],geometry=geometry(i,p),semantic=semantic(i,b))

def main():
 manifest=read(IMP/'manifest.json');protection=read(ROOT/'artifacts/concurrency_detour_audit/checkpoint.json')['protected_files'];hashbad=[]
 for name,v in manifest['files'].items():
  if sha(IMP/name)!=v['sha256']:hashbad.append(name)
 emit('integrity.json',dict(manifest_sha256=sha(IMP/'manifest.json'),files=len(manifest['files']),mismatches=hashbad,protected={k:dict(expected=v,actual=sha(ROOT/k),ok=sha(ROOT/k)==v) for k,v in protection.items()}))
 paths=[ROOT/x['bundle_path'] for x in read(IMP/'inventory/catalog.json')]+list((IMP/'experiments').rglob('bundle.json'))
 paths=list(dict.fromkeys(paths));results=[]
 for n,path in enumerate(paths):
  try:r=audit(path);results.append(r)
  except Exception as e:results.append(dict(path=str(path),error=repr(e)))
  print(n,path, 'ERROR' if 'error' in results[-1] else (len(r['geometry']['violations']),len(r['semantic']['violations'])),flush=True)
 emit('independent_results.json',results)
 emit('run_receipt.json',dict(session='/root/audit_verificador1',command='env -u PYTHONPATH FMS_SOLVER_LEDGERS=\'["/home/isecapstone/fms_project/artifacts/concurrency_detour_audit/solver_budget.json"]\' /home/isecapstone/fms_project/.venv-p10-final3/bin/python artifacts/concurrency_detour_audit/verifier/independent.py',python=sys.executable,script_sha256=sha(__file__),finish=time.time(),bundles=len(paths),solver_calls=0))
if __name__=='__main__':main()
