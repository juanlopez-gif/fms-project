from common import *
from fms.domain.schemas import load_instance
from fms.routing.graph import build_graph
from fms.validation.spacetime_enumeration import enumerate_joint
from fms.routing.reservations import route,ReservationTable,stationary
from fms.validation.spatial import verify
from fms.validation.spacetime import trajectory_export
import copy
i=load_instance(BASE/'configs/static_v1.json');out=BASE/'experiments/e2_static_oracle';out.mkdir(parents=True,exist_ok=False);graphs={v.id:build_graph(i,v) for v in i.vehicles};dump(out/'graphs.json',graphs)
r=enumerate_joint(i,graphs,max_seconds=120);dump(out/'oracle.json',r)
v=i.vehicles[0];blocker=i.vehicles[1];fixed=[stationary(blocker.id,blocker.initial_position,blocker.initial_yaw,0,i.horizon)]
route_result=route(i,v,'dock:source_dock','dock:dock_M0',reservations=ReservationTable(i,fixed),start_time=0,graph=graphs[v.id],hold_until=i.horizon,max_seconds=30)
if route_result['status']=='FOUND':
 segments=route_result['segments']+[stationary(v.id,[3.,1.],route_result['end_yaw'],route_result['duration'],i.horizon)]+fixed
 tr=dict(instance_hash=i.content_hash(),code_snapshot=SNAPSHOT,horizon=i.horizon,segments=segments);report=verify(i,tr);assert report['valid'];route_result['full_trajectories']=tr;route_result['report']=report
 direct=dict(vehicle_id=v.id,type='EMPTY_MOVE',start=0,end=2,start_position=[1.,1.],end_position=[3.,1.],start_yaw=0.,end_yaw=0.,loaded=False,action_id=None,job_id=None)
 bad=dict(tr,segments=[direct,stationary(v.id,[3.,1.],0,2,i.horizon)]+fixed);route_result['direct_rejection']=verify(i,bad);assert not route_result['direct_rejection']['valid']
dump(out/'route.json',route_result);print(json.dumps(dict(oracle=r,route_status=route_result['status'],route_duration=route_result['duration'])))
