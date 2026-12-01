import copy
import json
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.simulation.spatial_replay import spatial_replay
from fms.validation.spatial import verify

ROOT=Path(__file__).resolve().parents[2]

def fixture(name='spatial'):
    return load_instance(ROOT/f'instances/tiny/p5_{name}.yaml'),json.loads((ROOT/f'instances/regression/p5_{name}_plan.json').read_text())

@pytest.mark.parametrize('name',['spatial','differential','terminal'])
def test_full_plan_geometry_replay_without_retiming(name):
    i,p=fixture(name);before=copy.deepcopy(p);bundle=spatial_replay(i,p)
    assert bundle['report']['executable'],bundle['report']
    assert bundle['report']['execution_profile']=='SPATIOTEMPORAL_VALIDATED'
    assert p==before
    assert bundle['trace']['status']=='COMPLETED'
    segs=bundle['trajectories']['segments']
    for v in i.vehicles:
        ss=[s for s in segs if s['vehicle_id']==v.id]
        assert ss[0]['start']==0 and ss[-1]['end']==i.horizon
        assert all(a['end']==b['start'] for a,b in zip(ss,ss[1:]))
    idle=[s for s in segs if s['vehicle_id']=='idle']
    assert len(idle)==1 and idle[0]['type']=='WAIT' and idle[0]['end']==80
    assert all(s['start_position']==s['end_position'] for s in segs if s['type'] in {'WAIT','SERVICE','TURN'})
    assert any(s['type']=='WAIT' and s['action_id'] for s in segs) # explicit route slack
    if name=='differential':assert any(s['type']=='TURN' for s in segs)

def test_slow_physical_route_cannot_retime_temporal_plan():
    i,p=fixture();i.vehicles[0].profile.speed=.1;p['instance_hash']=i.content_hash()
    bundle=spatial_replay(i,p)
    assert not bundle['report']['executable']
    assert 'TEMPORAL_ROUTE_MISMATCH' in [d['code'] for d in bundle['report']['diagnostics']]
    assert bundle['trace']['status']=='COMPLETED' # temporal relaxation alone passes

def test_bad_temporal_plan_never_promoted():
    i,p=fixture();p['actions'][0]['start']+=2
    bundle=spatial_replay(i,p)
    assert not bundle['report']['executable']
    assert bundle['report']['status']=='TEMPORAL_INVALID'

def test_initial_boundary_fixture_detected():
    i=load_instance(ROOT/'instances/tiny/p3_single.yaml')
    p=json.loads((ROOT/'instances/regression/p4_fleet_plan.json').read_text())
    bundle=spatial_replay(i,p)
    assert not bundle['report']['executable']
    assert 'ENDPOINT_BLOCKED' in [d['code'] for d in bundle['report']['diagnostics']]

def test_isolated_route_is_not_full_fms_certificate():
    from fms.routing.pathfinding import route
    i,p=fixture();result=route(i,i.vehicles[0],'initial:v1','dock:source_dock')
    assert result['status']=='FOUND' and result['executable'] is False

def test_trace_and_action_links_detect_corruption():
    i,p=fixture();bundle=spatial_replay(i,p);tr=copy.deepcopy(bundle['trajectories'])
    service=next(s for s in tr['segments'] if s['type']=='SERVICE');service['action_id']='phantom'
    assert not verify(i,tr,plan=p,trace=bundle['trace'])['valid']

def test_saved_certificate_cannot_survive_geometry_or_trace_corruption():
    from fms.simulation.spatial_replay import validate_bundle,digest
    i,p=fixture();b=spatial_replay(i,p);b.update(instance=i.model_dump(),plan=p)
    assert validate_bundle(b).instance_id==i.instance_id
    bad=copy.deepcopy(b);bad['trajectories']['segments'][0]['end_position']=[0.,0.]
    with pytest.raises(ValueError,match='certificate'):validate_bundle(bad)
    bad=copy.deepcopy(b);bad['trace']['snapshots'][-1]['pieces']['j1']['stage']='invented'
    # Even updating the hashes is insufficient: engine replay must reproduce it.
    bad['report']['trace_hash']=bad['trajectories']['trace_hash']=digest(bad['trace'])
    with pytest.raises(ValueError,match='certificate'):validate_bundle(bad)

def test_idle_blocking_route_is_detected_without_heuristic_infeasibility():
    i,p=fixture();i.vehicles[1].initial_position=[1.,3.];p['instance_hash']=i.content_hash()
    bundle=spatial_replay(i,p)
    assert not bundle['report']['executable']
    assert 'VEHICLE_COLLISION' in [d['code'] for d in bundle['report']['diagnostics']]
    assert bundle['trace']['status']=='COMPLETED'
    assert all(d['code']!='INFEASIBLE' for d in bundle['report']['diagnostics'])
