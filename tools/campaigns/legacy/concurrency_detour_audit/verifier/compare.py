from independent import *
rr=read(OUT/'independent_results.json');catalog=read(IMP/'inventory/catalog.json');mapping={x['bundle_path']:ROOT/x['measurement'] for x in catalog};diff=[];compared=0;missing=[]
for case in ['e5_layout','e5_parallel_layout','e5_parallel_layout_v2']:
 for row in read(IMP/'experiments'/case/'results.json'):
  candidate=row.get('candidate',row.get('candidate_id'));profile=row['budget']['profile'];bp=str(Path(row['evidence']['bundle']['path']).relative_to(ROOT));mapping[bp]=IMP/'experiments'/case/(candidate+'_'+profile+'_concurrency.json')
for r in rr:
 path=ROOT/r['path'];mp=mapping.get(r['path'],path.parent/'concurrency.json')
 if not mp.exists():missing.append(str(path));continue
 m=read(mp);compared+=1
 for a,b in [('makespan','Cmax'),('computed_movement','movement'),('wait_ticks','wait')]:
  if m[a]!=r[b]:diff.append([r['path'],a,m[a],r[b]])
 for old,w in zip(['productive','active_window','full_horizon'],r['windows']):
  for c,x in m[old]['categories'].items():
   name={'turn':'turning','machine_occupation':'machine_occupancy'}.get(c,c);y=w['categories'].get(name,{})
   for k in ['max_count','resource_ticks','duration_ge2']:
    if abs(x[k]-y.get(k,0))>1e-8:diff.append([r['path'],old,c,k,x[k],y.get(k,0)])
   if abs(x['percent_ge2']-y.get('percentage_ge2',0))>1e-8:diff.append([r['path'],old,c,'percentage'])
  for c,x in m[old]['cross_categories'].items():
   y=w['cross'][c]
   if x['duration']!=y['duration'] or x['duration_distinct_jobs']!=y['different_jobs_duration']:diff.append([r['path'],old,c,x,y])
# Synthetic adversarial cases test midpoint implementation, independent of project selftests.
synthetic=[]
def test(name,rows,expected):
 v=count(rows,0,10)['categories'];actual={k:(v[k]['max_count'],v[k]['duration_ge2'],v[k]['resource_ticks']) for k in expected};assert actual==expected,(name,actual);synthetic.append(name)
test('adjacent endpoints', [('translation',0,1,'a','j','x'),('translation',1,2,'b','k','y')],{'translation':(1,0,2)})
test('positive fractional overlap',[('translation',.25,2.5,'a','j','x'),('translation',1.5,3,'b','k','y')],{'translation':(2,1.,3.75)})
test('same resource overlapping records deduplicated',[('translation',0,2,'a','j','x'),('translation',1,3,'a','j','y')],{'translation':(1,0,3)})
p={'actions':[dict(id='t',type='C',start=0,end=2,job_id='J',vehicle_id='v',resources=[dict(kind='arm',id='r'),dict(kind='vehicle',id='v')]),dict(id='long',type='MOVE',start=0,end=8,job_id='K')], 'trajectories':[dict(type='WAIT',start=0,end=8,vehicle_id='v2',start_position=[0,0],end_position=[0,0],job_id='K',loaded=True),dict(type='EMPTY_MOVE',start=3,end=4,vehicle_id='v3',start_position=[0,0],end_position=[1,0],loaded=False)],'resource_reservations':[]}
x=count(records(p),0,10)['categories'];assert x['active_jobs']['resource_ticks']==2 and x['translation']['resource_ticks']==1 and x['handling']['resource_ticks']==2
synthetic+=['transfer multiresource counts one job','MOVE envelope WAIT ignored','empty trajectory included','parked blocker inactive']
emit('metric_comparison.json',dict(compared=compared,missing=missing,differences=diff,synthetic_passed=synthetic))
print(compared,'compared',len(diff),'differences',len(missing),'without separate measurement')
