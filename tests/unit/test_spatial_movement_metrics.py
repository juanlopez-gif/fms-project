"""Regress WAIT inside path-linked motion envelopes and independent evidence."""
from copy import deepcopy
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.routing.spacetime_model import solve
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import metrics,bundle_metrics

ROOT = Path(__file__).resolve().parents[2]

@pytest.fixture(scope='module')
def joint_bundle():
    instance=load_instance(ROOT/'instances/tiny/p6_joint_d05.json')
    plan=solve(instance,root=Path.cwd())
    assert plan.status=='OPTIMAL'
    bundle=verify_bundle(instance,plan)
    assert bundle['report']['executable']
    return bundle

def test_empty_envelope_wait_does_not_count_as_movement(joint_bundle):
    b=joint_bundle;m=metrics(b['trace'],b['trajectories'])
    assert m['loaded_movement']==4 and m['empty_movement']==0
    assert m['loaded_movement']+m['empty_movement']==b['plan']['movement_objective']
    with pytest.raises(ValueError,match='require linked'):metrics(b['trace'])
    assert m['movement_source']=='physical_trajectory_segments'

def test_wait_exclusion_loaded_turn_accounting_and_activity(joint_bundle):
    # A linked synthetic trace isolates metric arithmetic. It is not offered as
    # an executable physical plan: the bundle's geometric certificate is false.
    b=deepcopy(joint_bundle);tr=b['trace'];trajectory=b['trajectories']
    b['report']['executable']=False
    selected=next(s for s in trajectory['segments'] if s['type']=='MOVE')
    start,end=selected['start'],selected['end'];middle=(start+end)/2
    index=trajectory['segments'].index(selected)
    wait=dict(selected,type='WAIT',end=middle,end_position=selected['start_position'])
    turn=dict(selected,type='TURN',start=middle,start_position=selected['end_position'])
    trajectory['segments'][index:index+1]=[wait,turn]
    m=metrics(tr,trajectory)
    expected=sum(s['end']-s['start'] for s in trajectory['segments'] if s['type'] in {'MOVE','TURN'} and s['loaded'])
    assert m['loaded_movement']==expected
    assert m['turn_movement']==middle-start
    assert m['waiting_by_location']['vehicle']>=middle-start
    active=sum(s['end']-s['start'] for s in trajectory['segments'] if s['type']!='WAIT')
    assert sum(v for k,v in m['active_resource_ticks'].items() if k.startswith('vehicle:'))==active

def test_metric_identities_and_invalid_spatial_plan(joint_bundle):
    b=deepcopy(joint_bundle);b['trajectories']['trace_hash']='different'
    with pytest.raises(ValueError,match='identities'):metrics(b['trace'],b['trajectories'])
    b['report']['executable']=False;b['report']['status']='SPATIAL_INVALID'
    m=bundle_metrics(b)
    assert m['loaded_movement'] is None and m['empty_movement'] is None
    assert not m['geometry_validated']

def test_temporal_profile_retains_action_based_metrics(joint_bundle):
    tr=deepcopy(joint_bundle['trace']);tr['model_profile']='FLEET_TEMPORAL'
    m=metrics(tr)
    expected=sum(e['action']['end']-e['action']['start'] for e in tr['events'] if e['type']=='END' and e['action']['type']=='EMPTY_MOVE')
    assert m['empty_movement']==expected
    assert m['movement_source']=='temporal_action_intervals'


def test_executable_loaded_path_wait_is_excluded():
    from fms.scheduling.fleet_model import solve as solve_temporal
    from fms.simulation.spatial_replay import spatial_replay
    instance=load_instance(ROOT/'instances/tiny/p5_spatial.yaml')
    for entry in instance.fleet_transport.travel_times:
        if entry.mode=='loaded' and entry.duration>0:entry.duration+=3
    plan=solve_temporal(instance,root=Path.cwd())
    assert plan.status in {'OPTIMAL','FEASIBLE'}
    bundle=spatial_replay(instance,plan)
    assert bundle['report']['executable'],bundle['report']
    segments=bundle['trajectories']['segments']
    assert any(s['type']=='WAIT' and s['loaded'] and s['action_id'] for s in segments)
    corrected=metrics(bundle['trace'],bundle['trajectories'])
    temporal=metrics(bundle['trace'])
    assert corrected['loaded_movement']==sum(s['end']-s['start'] for s in segments if s['type'] in {'MOVE','TURN'} and s['loaded'])
    assert corrected['loaded_movement']<temporal['loaded_movement']
