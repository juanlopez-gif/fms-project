from independent import *
import copy,os
results=read(OUT/'independent_results.json');out=[]
for r in results:
 b=read(ROOT/r['path']);i=b['instance'];p=b['plan'];aa=p['actions'];unit=i['time_unit']['seconds_per_tick'];bad=[]
 def fail(kind,**kw):bad.append(dict(kind=kind,**kw))
 # Validate hashes from raw data, keeping project normalization explicit.
 data=copy.deepcopy(i)
 if data['default_solver_profile']=='processing':data.pop('default_solver_profile')
 defaults=dict(schema_version='1',resolution=.5,connectivity=8,tolerance=1e-8,max_nodes=100000,max_search_seconds=5.,allow_wait=True)
 if data['spatial_config']==defaults:data.pop('spatial_config')
 for v in data['vehicles']:
  if v['initial_yaw']==0.:v.pop('initial_yaw')
 for loc in data['docks']+data['parking_slots']:
  if loc['yaw'] is None:loc.pop('yaw')
  if loc['yaw_tolerance']==1e-8:loc.pop('yaw_tolerance')
 if canonical(data)!=p['instance_hash']:fail('instance_hash',computed=canonical(data),reported=p['instance_hash'])
 for target,k,actual in [(b['trace'],'plan_hash',canonical(p)),(b['trajectories'],'plan_hash',canonical(p)),(b['trajectories'],'trace_hash',canonical(b['trace']))]:
  if target.get(k)!=actual:fail('hash',field=k,computed=actual,reported=target.get(k))
 if b['trajectories']['segments']!=p['trajectories']:fail('trajectory_equivalence')
 for a in aa:
  if a['type']=='PROCESS':
   j=next(x for x in i['jobs'] if x['id']==a['job_id']);op=next(x for x in j['operations'] if x['id']==a['operation_id']);alt=next(x for x in op['alternatives'] if x['machine_id']==a['machine_id']);expected=math.ceil(alt['duration']/unit-1e-12)
   if a['end']-a['start']!=expected:fail('processing_duration',id=a['id'])
  if a['type'] in ('C_source','C','D','L','U','D_sink'):
   arms=[x['id'] for x in a['resources'] if x['kind']=='arm'];assert len(arms)==1;arm=next(x for x in i['arms'] if x['id']==arms[0]);expected=math.ceil(arm['service_duration']/unit-1e-12)
   if a['end']-a['start']<expected:fail('handling_duration',id=a['id'])
   if a.get('machine_id') and a['machine_id'] not in arm['compatible_machines']:fail('arm_compatibility',id=a['id'])
 # Check arm endpoint reach and machine calendars from raw equipment data.
 for a in aa:
  if a['type'] not in ('C_source','C','D','L','U','D_sink'):continue
  arm=next(x for x in i['arms'] if any(r['kind']=='arm' and r['id']==x['id'] for r in a['resources']))
  for ref in (a['origin'],a['destination']):
   if ref['kind'] in ('source','sink'):point=i['layout'][ref['kind']]
   elif ref['kind']=='vehicle':
    dock=i['layout']['source_dock_id'] if a['type']=='C_source' else i['layout']['sink_dock_id'] if a['type']=='D_sink' else next(m['dock'] for m in i['machines'] if m['id']==a['machine_id']);point=next(d['position'] for d in i['docks'] if d['id']==dock)
   else:point=next(x['position'] for x in i['machines']+i['buffers'] if x['id']==ref['id'])
   if math.dist(point,arm['position'])>arm['reach']+1e-8:fail('arm_reach',action=a['id'])
 for res in p['resource_reservations']:
  if res['kind']=='machine':
   machine=next(m for m in i['machines'] if m['id']==res['resource_id'])
   for w in machine['calendar']:
    if max(res['start'],math.ceil(w['start']/unit))<min(res['end'],math.ceil(w['end']/unit)):fail('machine_calendar',machine=machine['id'])
 # Mission occupancy no overlap; compare loaded flag/job at non-service midpoint with completed transfer transitions.
 for v in i['vehicles']:
  ss=sorted([s for s in p['trajectories'] if s['vehicle_id']==v['id']],key=lambda s:s['start'])
  if abs(angle(ss[0]['start_yaw']-v['initial_yaw']))>1e-8:fail('initial_yaw',v=v['id'])
  va=[a for a in aa if a.get('vehicle_id')==v['id'] and a['type'] in ('C_source','C','D','D_sink')];missions={}
  for a in va:missions.setdefault(a['mission_id'],[]).append(a)
  intervals=[]
  for m,acts in missions.items():
   loads=[a for a in acts if a['type'] in ('C','C_source')];unloads=[a for a in acts if a['type'] in ('D','D_sink')]
   if len(loads)!=1 or len(unloads)!=1:fail('mission_pairs',mission=m);continue
   a,z=loads[0],unloads[0];intervals.append((a['start'],z['end'],a['job_id'],a['end'],z['start']))
  for a,z in itertools.combinations(intervals,2):
   if max(a[0],z[0])<min(a[1],z[1]):fail('cargo_capacity',v=v['id'])
  for s in p['trajectories']:
   if s['vehicle_id']!=v['id']:continue
   t=(s['start']+s['end'])/2;carried=[x for x in intervals if x[3]<=t<x[4]]
   if s['type']!='SERVICE' and (bool(carried)!=s['loaded'] or carried and s.get('job_id')!=carried[0][2]):fail('cargo_segment',v=v['id'],time=t)
   rot=abs(angle(s['end_yaw']-s['start_yaw']))
   if rot*v['profile']['turn_seconds']/(math.pi/2)>(s['end']-s['start'])*unit+1e-8:fail('angular_speed',v=v['id'],time=t)
   if s['start']*unit<v['availability']-1e-8 and s['type']!='WAIT':fail('availability',v=v['id'],time=t)
   if s['type']=='SERVICE':
    a=next(x for x in aa if x['id']==s['action_id']);dock=i['layout']['source_dock_id'] if a['type']=='C_source' else i['layout']['sink_dock_id'] if a['type']=='D_sink' else next(m['dock'] for m in i['machines'] if m['id']==a['machine_id']);d=next(x for x in i['docks'] if x['id']==dock)
    if math.dist(s['start_position'],d['position'])>1e-8:fail('service_dock',action=a['id'])
    if d['yaw'] is not None and abs(angle(s['start_yaw']-d['yaw']))>d['yaw_tolerance']:fail('service_yaw',action=a['id'])
 # Replay physical states at each stored timestamp cannot invent/delete IDs and agrees with planned completed jobs.
 for snap in b['trace']['snapshots']:
  t=snap['timestamp']
  if set(snap['pieces'])!={j['id'] for j in i['jobs']}:fail('piece_set',time=t)
  for j,state in snap['pieces'].items():
   active=[a for a in aa if a.get('job_id')==j and a['start']<=t<a['end']];prior=sorted([a for a in aa if a.get('job_id')==j and a['end']<=t],key=lambda x:x['end'])
   if active:
    a=active[0];expect=('machine',a['machine_id']) if a['type']=='PROCESS' else ('vehicle',a['vehicle_id']) if a['type']=='MOVE' else ('transfer',a['id'])
   elif prior:
    a=prior[-1];expect=('machine',a['machine_id']) if a['type']=='PROCESS' else ('vehicle',a['vehicle_id']) if a['type']=='MOVE' else (a['destination']['kind'],a['destination']['id'])
   else:expect=('source','source')
   actual=(state['location']['kind'],state['location']['id'])
   if expect!=actual:fail('snapshot_custody',job=j,time=t,expected=expect,actual=actual)
 out.append(dict(path=r['path'],violations=bad))
# Independently reconstruct source freeze without importing supervisor.
excluded={'.git','.agents','.codex','.aws','state','artifacts','__pycache__','.pytest_cache','.ruff_cache','build','dist','.coverage'}
def exclude(n):return n in excluded or n.startswith('.venv') or n.endswith('.egg-info')
files=[]
for directory,dirs,names in os.walk(ROOT,followlinks=False):
 dirs[:]=[d for d in dirs if not exclude(d)];files += [Path(directory)/n for n in names if not exclude(n)]
h=hashlib.sha256()
for path in sorted(files):h.update(str(path.relative_to(ROOT)).encode()+b'\0');h.update(hashlib.sha256(path.read_bytes()).digest())
emit('supplement.json',dict(snapshot=h.hexdigest(),source_files=len(files),checks=out))
print('snapshot',h.hexdigest(),'violations',sum(len(x['violations']) for x in out))
for x in out:
 if x['violations']:print(x['path'],x['violations'][:2])
