import copy
import math
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance, Instance, Obstacle
from fms.routing.geometry import segment_free, segment_rectangle_distance
from fms.routing.graph import build_graph, cache_key
from fms.routing.pathfinding import route

ROOT=Path(__file__).resolve().parents[2]

def cell():return load_instance(ROOT/'instances/tiny/p5_spatial.yaml')

def test_exact_endpoints_and_whole_edge_clearance():
    i=cell();v=i.vehicles[0];v.initial_position=[1.13,1.17]
    i.obstacles=[Obstacle(id='block',minimum=[.6,2.],maximum=[1.6,3.])]
    g=build_graph(i,v)
    assert g['status']=='OK'
    assert g['nodes'][g['endpoints']['initial:v1']]['position']==[1.13,1.17]
    result=route(i,v,'initial:v1','dock:source_dock',graph=g)
    assert result['status']=='FOUND'
    assert result['polyline'][0]==v.initial_position
    assert result['polyline'][-1]==[1.,5.]
    assert len(result['polyline'])>2
    for a,b in zip(result['polyline'],result['polyline'][1:]):assert segment_free(i,v,a,b)
    assert not segment_free(i,v,[1.,1.],[1.,5.])

def test_segment_rectangle_corner_not_only_endpoints():
    assert segment_rectangle_distance([0,0],[2,2],[.8,.8],[1.2,1.2])==0
    assert segment_rectangle_distance([0,0],[2,0],[.8,.8],[1.2,1.2])==pytest.approx(.8)
    i=cell();i.obstacles=[Obstacle(id='corner',minimum=[1.9,1.9],maximum=[2.1,2.1])]
    v=i.vehicles[0]
    assert segment_free(i,v,[1.,1.],[1.,1.])
    assert segment_free(i,v,[3.,3.],[3.,3.])
    assert not segment_free(i,v,[1.,1.],[3.,3.])

def test_fixed_bodies_and_border_are_solid():
    i=cell();v=i.vehicles[0]
    for group in (i.machines,i.arms,i.buffers):
        for body in group:assert not segment_free(i,v,body.position,body.position)
    assert not segment_free(i,v,[.3,1.],[.3,2.])
    assert segment_free(i,v,[1.,5.],[1.,5.]) # dock is a service point

def test_differential_turn_seconds_are_quarter_turn_and_delta():
    i=cell();v=i.vehicles[0];v.profile.motion='differential';v.profile.turn_seconds=2.;v.initial_yaw=0.
    result=route(i,v,'initial:v1','dock:source_dock')
    assert result['status']=='FOUND'
    assert result['segments'][0]['type']=='TURN'
    assert result['segments'][0]['end']-result['segments'][0]['start']==2
    assert result['segments'][0]['end_yaw']==pytest.approx(math.pi/2)
    assert result['duration']==3
    i.time_unit.seconds_per_tick=.5
    result=route(i,v,'initial:v1','dock:source_dock')
    assert result['segments'][0]['end']==4
    assert result['duration']==5
    v.profile.turn_seconds=0.
    assert route(i,v,'initial:v1','dock:source_dock')['status']=='INVALID_GEOMETRY'

def test_terminal_orientation_requires_explicit_turn():
    i=cell();v=i.vehicles[0];v.profile.motion='differential';v.profile.turn_seconds=1.;v.initial_yaw=math.pi/2
    result=route(i,v,'initial:v1','dock:source_dock',end_yaw=0.)
    assert result['status']=='FOUND'
    assert result['segments'][-1]['type']=='TURN'
    assert result['end_yaw']==pytest.approx(0)

def test_budgets_and_blocked_endpoint_never_claim_infeasible():
    i=cell();v=i.vehicles[0]
    assert route(i,v,'initial:v1','dock:source_dock',max_seconds=0)['status']=='BUDGET_EXHAUSTED'
    i.spatial_config.max_nodes=1
    assert build_graph(i,v)['status']=='BUDGET_EXHAUSTED'
    i.spatial_config.max_nodes=100000;v.initial_position=[0.,0.]
    assert route(i,v,'initial:v1','dock:source_dock')['status']=='ENDPOINT_BLOCKED'

def test_refining_discretization_finds_narrow_offset_opening():
    i=cell();v=i.vehicles[0];v.initial_position=[1.,2.];v.profile.radius=.1;v.profile.margin=0.
    i.docks[1].position=[8.,8.]
    i.obstacles=[Obstacle(id='lower',minimum=[4.,0.],maximum=[5.,4.4]),Obstacle(id='upper',minimum=[4.,5.],maximum=[5.,10.])]
    i.spatial_config.resolution=2.
    coarse=route(i,v,'initial:v1','dock:source_dock')
    assert coarse['status']=='NO_PATH_IN_DISCRETIZATION'
    i.spatial_config.resolution=.2
    fine=route(i,v,'initial:v1','dock:source_dock')
    assert fine['status']=='FOUND'

def test_cache_invalidated_by_all_geometry_units_poses_and_profile():
    i=cell();v=i.vehicles[0];key=cache_key(i,v)
    for change in ['speed','radius','margin','yaw','resolution','unit','geometry']:
        x=i.model_copy(deep=True);w=x.vehicles[0]
        if change in {'speed','radius','margin'}:setattr(w.profile,change,getattr(w.profile,change)+.1)
        elif change=='yaw':w.initial_yaw=.1
        elif change=='resolution':x.spatial_config.resolution=.25
        elif change=='unit':x.time_unit.seconds_per_tick=.5
        else:x.machines[0].position=[12.,7.]
        assert cache_key(x,w)!=key
    g=build_graph(i,v);g['nodes'].clear()
    assert build_graph(i,v)['nodes'] # caller cannot poison cache

def test_geometry_cache_reuses_demand_changes_and_keeps_remaining_budget(monkeypatch):
    from fms.routing import graph

    instance = cell()
    graph.clear_cache()
    original = build_graph(instance, instance.vehicles[0])
    assert original['status'] == 'OK'
    changed = instance.model_copy(deep=True)
    changed.jobs[0].release += 1.
    changed.jobs[0].operations[0].alternatives[0].duration += 1.
    changed.solver_config.random_seed += 1
    changed.spatial_config.max_search_seconds += 1.
    calls = []
    real_segment_free = graph.segment_free

    def counted(*args):
        calls.append(1)
        return real_segment_free(*args)

    monkeypatch.setattr(graph, 'segment_free', counted)
    reused = build_graph(changed, changed.vehicles[0])
    assert reused == original and not calls
    assert build_graph(changed, changed.vehicles[0], use_cache=False) == original
    assert calls

    budget = changed.spatial_config.max_search_seconds
    changed.spatial_config.max_search_seconds = 0.
    assert build_graph(changed, changed.vehicles[0])['status'] == 'BUDGET_EXHAUSTED'
    changed.spatial_config.max_search_seconds = budget
    assert build_graph(changed, changed.vehicles[0]) == original
    changed.spatial_config.max_nodes = 1
    assert build_graph(changed, changed.vehicles[0])['status'] == 'BUDGET_EXHAUSTED'


@pytest.mark.parametrize('change', ['order', 'obstacle', 'dock_pose', 'parking_footprint',
    'terminal_policy', 'body_footprint', 'tolerance', 'connectivity', 'wait', 'initial_pose'])
def test_graph_key_tracks_determinism_and_admissibility(change):
    instance = cell()
    vehicle = instance.vehicles[0]
    key = cache_key(instance, vehicle)
    if change == 'order':
        instance.docks = list(reversed(instance.docks))
    elif change == 'obstacle':
        instance.obstacles = [Obstacle(id='new_block', minimum=[1., 2.], maximum=[2., 3.])]
    elif change == 'dock_pose':
        instance.docks[0].yaw = 0.3
    elif change == 'parking_footprint':
        instance.parking_slots[0].radius *= 0.9
    elif change == 'terminal_policy':
        vehicle.terminal_parking_id = None if vehicle.terminal_parking_id else instance.parking_slots[-1].id
    elif change == 'body_footprint':
        instance.buffers[0].radius += 0.01
    elif change == 'tolerance':
        instance.spatial_config.tolerance *= 2
    elif change == 'connectivity':
        instance.spatial_config.connectivity = 4 if instance.spatial_config.connectivity == 8 else 8
    elif change == 'wait':
        instance.spatial_config.allow_wait = not instance.spatial_config.allow_wait
    else:
        vehicle.initial_position = [1.13, 1.17]
    assert cache_key(instance, vehicle) != key


def test_new_defaults_preserve_existing_instance_hash():
    import json
    i=load_instance(ROOT/'instances/tiny/p3_single.yaml')
    plan=json.loads((ROOT/'instances/regression/p4_fleet_plan.json').read_text())
    assert i.content_hash()==plan['instance_hash']
    old=i.content_hash();i.vehicles[0].initial_yaw=.1
    assert i.content_hash()!=old

def test_enlarged_profile_cannot_fit_narrow_door():
    i=cell();v=i.vehicles[0];v.initial_position=[1.,2.];v.profile.radius=.1;v.profile.margin=0.
    i.docks[1].position=[8.,8.]
    i.obstacles=[Obstacle(id='lower',minimum=[4.,0.],maximum=[5.,4.4]),Obstacle(id='upper',minimum=[4.,5.],maximum=[5.,10.])]
    i.spatial_config.resolution=.2
    assert route(i,v,'initial:v1','dock:source_dock')['status']=='FOUND'
    v.profile.margin=.21
    assert route(i,v,'initial:v1','dock:source_dock')['status']=='NO_PATH_IN_DISCRETIZATION'

def test_invalid_fixed_geometry_detected_away_from_mobile_path():
    i=cell();i.buffers[0].position=list(i.machines[0].position)
    result=route(i,i.vehicles[0],'initial:v1','dock:source_dock')
    assert result['status']=='INVALID_GEOMETRY'
    i=cell();i.obstacles=[Obstacle(id='machine_overlap',minimum=[9.8,6.8],maximum=[10.2,7.2])]
    assert build_graph(i,i.vehicles[0])['status']=='INVALID_GEOMETRY'
    i=cell();i.obstacles=[Obstacle(id='one',minimum=[4.,1.],maximum=[5.,2.]),Obstacle(id='two',minimum=[5.,1.],maximum=[6.,2.])]
    assert build_graph(i,i.vehicles[0])['status']=='INVALID_GEOMETRY'

@pytest.mark.parametrize('origin,destination,speed,unit,expected',[
    ([0,0],[.07,0],1,.01,7),
    ([0,0],[math.nextafter(.07,math.inf),0],1,.01,8),
    ([0,0],[2,0],2/.07,.01,8),
    ([0,0],[2,0],200/7,.01,7),
    ([0,0],[3,4],1,1,5),
    ([0,0],[3,math.nextafter(4.,math.inf)],1,1,6),
])
def test_exact_motion_ticks_preserve_true_integer_boundaries(origin,destination,speed,unit,expected):
    from decimal import localcontext
    from fms.domain.units import travel_ticks
    with localcontext() as context:
        context.prec=2
        assert travel_ticks(origin,destination,speed,unit)==expected

@pytest.mark.parametrize('angle,seconds,expected',[
    (math.pi/2,.07,7),
    (math.pi/2,math.nextafter(.07,math.inf),8),
    (math.nextafter(math.pi/2,math.inf),.07,8),
    (0.,.07,0),
])
def test_exact_turn_ticks_preserve_full_input_ratio(angle,seconds,expected):
    from fms.domain.units import turn_ticks
    assert turn_ticks(angle,seconds,.01)==expected

@pytest.mark.parametrize('differential,expected',[(False,7),(True,14)])
def test_both_route_algorithms_use_exact_motion_and_turn_units(differential,expected):
    from fms.routing.reservations import route as reserved_route
    from fms.routing.spacetime_model import expand_graph
    instance=load_instance(ROOT/'instances/tiny/p6_joint.json')
    instance.time_unit.seconds_per_tick=.01
    instance.layout.sink=[1.07,1.]
    next(d for d in instance.docks if d.id=='sink_dock').position=[1.07,1.]
    vehicle=instance.vehicles[0]
    if differential:
        vehicle.profile.motion='differential';vehicle.profile.turn_seconds=.07;vehicle.initial_yaw=math.pi/2
    graph=dict(status='OK',cache_key='exact_decimal_units',nodes={'a':dict(position=[1.,1.],can_wait=True),'b':dict(position=[1.07,1.],can_wait=True)},edges={'a':['b'],'b':['a']},endpoints={'initial:AMR0':'a','dock:source_dock':'a','dock:sink_dock':'b'})
    for search in (route,reserved_route):
        result=search(instance,vehicle,'initial:AMR0','dock:sink_dock',graph=graph)
        assert result['status']=='FOUND' and result['duration']==expected
        assert sum(s['end']-s['start'] for s in result['segments'] if s['type']=='TURN')==(7 if differential else 0)
    expanded=expand_graph(instance,vehicle,graph)
    assert {m['duration'] for m in expanded['macros'] if m['type']=='MOVE'}=={7}
