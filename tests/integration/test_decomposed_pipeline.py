"""The required fleet sizes run through seed, routing, repair and replay."""
import copy
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.routing.decomposed import solve
from fms.simulation.replay import replay
from fms.validation.spacetime import verify

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('name,vehicles,machines,jobs',[('cell',4,3,6),('expanded',8,6,12)])
def test_required_demo_pipeline(name,vehicles,machines,jobs):
    instance=load_instance(ROOT/f'instances/demo/{name}.yaml')
    assert (len(instance.vehicles),len(instance.machines),len(instance.jobs))==(vehicles,machines,jobs)
    if name=='expanded':assert all(len(j.operations)==3 for j in instance.jobs)
    instance.solver_config.max_time_seconds=3
    result=solve(instance,code_snapshot='a'*64,max_seconds=35)
    assert result.status=='FEASIBLE',result.metadata
    assert result.best_bound==0 and result.metadata['bound_kind']=='trivial_nonnegative'
    assert not result.lexicographic_optimal and not result.optimization_passes
    assert result.metadata['assignment_cuts']==[]
    assert result.metadata['iterations'][0]['stage']=='seed_fixed_window_probe'
    assert result.metadata['iterations'][-1]['validation']['valid']
    assert verify(instance,result)['valid']
    trace=replay(instance,result,code_snapshot='a'*64)
    assert trace.status=='COMPLETED',trace.diagnostics
    for vehicle in instance.vehicles:
        pieces=[s for s in result.trajectories if s.vehicle_id==vehicle.id]
        assert pieces[0].start==0 and pieces[-1].end==instance.horizon
    mutated=result.model_dump(mode='json')
    moved=next(s for s in mutated['trajectories'] if s['type']=='MOVE')
    moved['end_position'][0]+=1
    assert not verify(instance,mutated)['valid']


def test_exhausted_decomposition_is_unknown_without_infeasibility_claim():
    instance=load_instance(ROOT/'instances/demo/cell.yaml')
    result=solve(instance,code_snapshot='a'*64,max_seconds=0)
    assert result.status=='UNKNOWN'
    assert result.metadata['routing_status']=='BUDGET_EXHAUSTED'
    assert not result.actions


def test_differential_routes_preserve_turn_occupancy():
    instance=load_instance(ROOT/'instances/demo/cell.yaml')
    instance.solver_config.max_time_seconds=3
    for vehicle in instance.vehicles:
        vehicle.profile.motion='differential'
        vehicle.profile.turn_seconds=1
    result=solve(instance,code_snapshot='b'*64,max_seconds=35)
    assert result.status=='FEASIBLE',result.metadata
    assert any(s.type=='TURN' for s in result.trajectories)
    assert verify(instance,result)['valid']
    assert replay(instance,result,code_snapshot='b'*64).status=='COMPLETED'
