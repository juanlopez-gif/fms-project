"""Synthetic feasible schedules test validators, not construction performance."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance,Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.simulation.spatial_replay import spatial_replay
from fms.simulation.spacetime_replay import verify_bundle
from fms.simulation.spacetime_replay import validate_bundle
from fms.validation.fleet import verify as verify_fleet
from fms.validation.spacetime import verify,trajectory_export
ROOT=Path(__file__).resolve().parents[2]

@pytest.fixture
def feasible():
    i=load_instance(ROOT/'instances/tiny/p5_spatial.yaml')
    old=json.loads((ROOT/'instances/regression/p5_spatial_plan.json').read_text())
    physical=spatial_replay(i,old)
    assert physical['report']['executable']
    p=deepcopy(old)
    p.update(status='FEASIBLE',model_profile='FLEET_SPATIAL',approximation='circular_arm_reach; mobile_disk; finite_graph_time_orientation',
        method='reservation_decomposition',metadata={'bound_kind':'trivial_nonnegative','test_fixture':True},
        omitted_constraints=['full_arm_kinematics'],solver_version='synthetic-validation-fixture',
        solver_invoked=False,best_bound=0.,gap=1.,runtime=0.,build_runtime=0.,
        effective_solver_time_limit=None,optimization_passes=[],lexicographic_optimal=False,
        trajectories=physical['trajectories']['segments'],validation_report={'valid':None,'executable':False,'scope':'FLEET_SPATIAL','violations':[]})
    p['converted_data']=[row for row in p['converted_data'] if row['kind']!='fleet_travel']
    p['movement_objective']=int(sum(s['end']-s['start'] for s in p['trajectories'] if s['type'] in {'MOVE','EMPTY_MOVE','TURN'}))
    return i,SpatialSolution.model_validate(p).model_dump()

def test_explicit_spatial_profile_triple_validation(feasible):
    i,p=feasible;r=verify(i,p)
    assert r['valid'] and not r['executable'],r
    bundle=verify_bundle(i,p)
    assert bundle['report']['executable'],bundle['report']
    assert bundle['trace']['model_profile']=='FLEET_SPATIAL'
    assert bundle['trace']['geometry_validated'] is False
    assert bundle['report']['geometry_validated'] is True
    assert not verify_fleet(i,p)['valid']

@pytest.mark.parametrize('mutation',['movement','missing_service','release','teleport','false_cargo','foreign_trajectory','optimal_heuristic'])
def test_profile_mutations_rejected(feasible,mutation):
    i,p=feasible;t=None
    if mutation=='movement':p['movement_objective']+=1
    elif mutation=='missing_service':p['actions']=[a for a in p['actions'] if a['type']!='D_sink']
    elif mutation=='release':next(a for a in p['actions'] if a['type']=='C_source')['start']=0
    elif mutation=='teleport':next(s for s in p['trajectories'] if s['type']=='MOVE')['start_position'][0]+=.5
    elif mutation=='false_cargo':next(s for s in p['trajectories'] if s['type']=='MOVE')['job_id']='other'
    elif mutation=='foreign_trajectory':
        t=deepcopy(trajectory_export(i,p));t['segments'][0]['end']+=1
    else:p['status']='OPTIMAL';p['best_bound']=p['objective'];p['gap']=0.
    assert not verify_bundle(i,p,t)['report']['executable']

def test_table_absence_is_only_allowed_under_spatial_profile(feasible):
    i,p=feasible;data=i.model_dump();data['fleet_transport']=None
    i=Instance.model_validate(data);p['instance_hash']=i.content_hash()
    assert verify_bundle(i,p)['report']['executable']
    assert not verify_fleet(i,p)['valid']

def test_conservative_arm_workspace_obstacle(feasible):
    i,p=feasible;data=i.model_dump()
    data['obstacles']=[{'id':'arm_block','minimum':[10.,6.4],'maximum':[10.1,6.5]}]
    i=Instance.model_validate(data);p['instance_hash']=i.content_hash()
    r=verify_bundle(i,p)
    assert not r['report']['executable']
    assert any(d['code']=='ARM_OBSTACLE' for d in r['report']['diagnostics'])


def test_duplicate_resource_rejected_by_independent_timing(feasible):
    i,p=feasible
    action=next(a for a in p['actions'] if a['type']=='C_source')
    action['resources'].append(deepcopy(next(r for r in action['resources'] if r['kind']=='vehicle')))
    report=verify_fleet(i,p,spatial=True)
    assert not report['valid']
    assert any(d['code']=='SOLUTION_SCHEMA' and 'duplicate simultaneous resource' in d['detail'] for d in report['violations'])


def test_saved_bundle_cannot_forge_trace_by_rehashing(feasible):
    from fms.validation.spacetime import digest
    i,p=feasible;bundle=verify_bundle(i,p);bundle['instance']=i.model_dump()
    assert validate_bundle(bundle).content_hash()==i.content_hash()
    forged=deepcopy(bundle)
    forged['trace']['snapshots'][-1]['pieces']['j1']['location']={'kind':'sink','id':'invented'}
    identity=digest(forged['trace'])
    forged['trajectories']['trace_hash']=identity;forged['report']['trace_hash']=identity
    with pytest.raises(ValueError,match='reproduce'):validate_bundle(forged)
