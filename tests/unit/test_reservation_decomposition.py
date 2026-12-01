"""Regression evidence for continuous reservations and serial refinement."""
import json
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.routing.reservations import swept_distance, stationary, ReservationTable, route


def test_closed_boundary_and_interior_crossing():
    a=dict(start=0,end=2,start_position=[0,0],end_position=[2,0])
    b=dict(start=0,end=2,start_position=[1,-1],end_position=[1,1])
    assert swept_distance(a,b)==0
    b.update(start=2,end=3,start_position=[2,0],end_position=[3,0])
    assert swept_distance(a,b)==0
    b['start']=2.1
    assert swept_distance(a,b)==float('inf')


def test_budget_status_is_not_infeasibility():
    instance=load_instance('instances/demo/cell.yaml')
    result=route(instance,instance.vehicles[0],'parking:P0','dock:source',max_seconds=0)
    assert result['status']=='BUDGET_EXHAUSTED'


def test_production_seed_records_observed_cp_complexity_without_spatial_claim():
    from fms.routing.decomposed import production_seed
    instance=load_instance('instances/tiny/p6_joint.json')
    result=production_seed(instance,root=Path.cwd(),max_seconds=2)
    metadata=result['metadata']
    assert metadata['status'] in {'FEASIBLE','OPTIMAL'}
    assert metadata['model_statistics']['variables']>0
    assert metadata['model_statistics']['constraints']>0
    assert metadata['build_runtime']>=0 and metadata['runtime']>=0
    assert metadata['solver_version']
    assert 0<=metadata['best_bound']<=metadata['objective']
    assert metadata['purpose']=='production relaxation seed only; no spatial bound'


def test_reservation_blocks_stationary_wait_and_turn():
    instance=load_instance('instances/demo/cell.yaml')
    a,b=instance.vehicles[:2]
    parked=stationary(b.id,[3,3],0,0,instance.horizon)
    table=ReservationTable(instance,[parked])
    for kind in ['WAIT','TURN']:
        assert not table.clear([stationary(a.id,[3,3],0,1,2,kind=kind)])


def test_space_time_search_waits_for_moving_obstruction():
    instance=load_instance('instances/demo/cell.yaml')
    a,b=instance.vehicles[:2]
    a.profile.speed=1
    a.profile.motion='holonomic'
    graph=dict(status='OK',cache_key='test',endpoints={'start':'a','goal':'b'},
               nodes={'a':dict(position=[1,1],can_wait=True),'b':dict(position=[5,1],can_wait=True)},
               edges={'a':['b'],'b':['a']})
    blocker=stationary(b.id,[3,1],0,0,3)
    result=route(instance,a,'start','goal',graph=graph,reservations=ReservationTable(instance,[blocker]),
                 latest_arrival=20,max_seconds=1)
    assert result['status']=='FOUND'
    assert any(s['type']=='WAIT' for s in result['segments'])
    assert ReservationTable(instance,[blocker]).clear(result['segments'])
    impossible=route(instance,a,'start','goal',graph=graph,reservations=ReservationTable(instance,[blocker]),
                     latest_arrival=4,max_seconds=1)
    assert impossible['status']=='ROUTING_NOT_FOUND'
