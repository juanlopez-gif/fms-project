from common import *
import copy
from fms.domain.schemas import Instance,load_instance
raw=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump();raw['instance_id']='audit_parallel_v1';raw['layout']['height']=8.;raw['horizon']=100;raw['solver_config'].update(max_time_seconds=150.,workers=1,random_seed=0);raw['jobs'][0]['operations'][0]['alternatives'][0]['duration']=20.
m=copy.deepcopy(raw['machines'][0]);m.update(id='M1',position=[3.,7.],in_buffer='IN_M1',out_buffer='OUT_M1',dock='dock_M1');raw['machines'].append(m)
a=copy.deepcopy(raw['arms'][0]);a.update(id='R1',position=[3.,6.3],compatible_machines=['M1']);raw['arms'].append(a)
for b in list(raw['buffers']):
 c=copy.deepcopy(b);c.update(id=b['id'].replace('M0','M1'),machine_id='M1',position=[b['position'][0],b['position'][1]+4]);raw['buffers'].append(c)
d=copy.deepcopy(raw['docks'][1]);d.update(id='dock_M1',position=[3.,5.]);raw['docks'].append(d)
raw['parking_slots'][0]['position']=[1.,7.];raw['parking_slots'].append(dict(id='park1',position=[5.,7.],radius=.3,capacity=1))
raw['vehicles'][0]['terminal_parking_id']='park0';v=copy.deepcopy(raw['vehicles'][0]);v.update(id='AMR1',initial_position=[1.,5.],initial_location_ref=None,terminal_parking_id='park1');raw['vehicles'].append(v)
j=copy.deepcopy(raw['jobs'][0]);j.update(id='J1');j['operations'][0].update(id='J1_O0');j['operations'][0]['alternatives'][0]['machine_id']='M1';raw['jobs'].append(j)
i=Instance.model_validate(raw);dump(BASE/'configs/parallel_v1.json',i.model_dump())
raw=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump();raw['instance_id']='audit_static_blocker_v1';raw['solver_config'].update(max_time_seconds=60.,workers=1);v=copy.deepcopy(raw['vehicles'][0]);v.update(id='blocker',initial_position=[2.,1.],initial_location_ref=None,compatible_load_classes=['unused']);raw['vehicles'].append(v);dump(BASE/'configs/static_v1.json',Instance.model_validate(raw).model_dump())
print('prepared parallel and static instances')
