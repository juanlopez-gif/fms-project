"""Joint CP reference compared against independent state enumeration."""
import copy
import math
from pathlib import Path
import pytest
from fms.domain.schemas import Instance, load_instance
from fms.routing.graph import build_graph
from fms.routing.spacetime_model import solve, expand_graph, conflict
from fms.validation.spacetime_enumeration import enumerate_joint
from fms.simulation.spacetime_replay import verify_bundle

ROOT=Path(__file__).parents[2]

def tiny():return load_instance(ROOT/'instances/tiny/p6_joint_d05.json')

def compare(instance):
    graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    oracle=enumerate_joint(instance,graphs,max_seconds=8)
    assert oracle['exhaustive'],oracle
    plan=solve(instance,graphs=graphs,root=ROOT)
    assert plan.status==oracle['status'],plan.diagnostics
    assert plan.objective==oracle['objective']
    if plan.status=='OPTIMAL':
        assert plan.lexicographic_optimal
        assert plan.movement_objective==oracle['secondary_objective']
        bundle=verify_bundle(instance,plan)
        assert bundle['report']['executable'],bundle['report']['diagnostics']
    return plan

@pytest.mark.parametrize('case',['base','calendar','release','short','parking'])
def test_joint_reference_matches_exhaustive_production_and_paths(case):
    raw=tiny().model_dump()
    if case=='calendar':raw['horizon']=24;raw['machines'][0]['calendar']=[dict(start=5,end=9)]
    if case=='release':raw['jobs'][0]['release']=3.
    if case=='short':raw['horizon']=11
    if case=='parking':raw['horizon']=12;raw['vehicles'][0]['terminal_parking_id']='park0'
    plan=compare(Instance.model_validate(raw))
    if case=='base':
        assert (plan.objective,plan.movement_objective)==(12,4)
        assert any(s.end-s.start==2 and s.type=='MOVE' for s in plan.trajectories)


def test_joint_turn_ticks_match_independent_oracle():
    raw=tiny().model_dump();raw['vehicles'][0]['profile'].update(motion='differential',turn_seconds=1.)
    raw['vehicles'][0]['initial_yaw']=math.pi/2
    plan=compare(Instance.model_validate(raw))
    assert (plan.objective,plan.movement_objective)==(13,5)


def test_dynamic_stationary_blocker_forces_schedule_and_path_change():
    raw=tiny().model_dump();blocker=copy.deepcopy(raw['vehicles'][0])
    blocker.update(id='blocker',initial_position=[2.,1.],initial_location_ref=None,compatible_load_classes=['unused'])
    raw['vehicles'].append(blocker)
    plan=compare(Instance.model_validate(raw))
    assert (plan.objective,plan.movement_objective)==(14,6)
    idle=[s for s in plan.trajectories if s.vehicle_id=='blocker']
    assert idle[0].start==0 and idle[-1].end==16 and all(s.type=='WAIT' for s in idle)


def test_build_timeout_is_unknown_and_does_not_invoke_solver():
    plan=solve(tiny(),root=ROOT,max_build_seconds=0)
    assert plan.status=='UNKNOWN' and not plan.solver_invoked and not plan.actions


def test_joint_model_input_graph_edges_are_geometrically_checked():
    instance=tiny();v=instance.vehicles[0];graph=build_graph(instance,v)
    graph['nodes']['broken']=dict(position=[-10.,-10.],can_wait=True);graph['edges']['broken']=[]
    plan=solve(instance,graphs={v.id:graph},root=ROOT)
    assert plan.status=='MODEL_INVALID' and not plan.solver_invoked


def test_transit_states_have_only_compulsory_successor():
    instance=tiny();v=instance.vehicles[0];a=expand_graph(instance,v,build_graph(instance,v))
    transit=[i for i,s in enumerate(a['states']) if s['node'] is None]
    assert transit
    assert all(sum(r['source']==i for r in a['transitions'])==1 for i in transit)

@pytest.mark.parametrize('p,q,r,s',[([0,0],[2,0],[2,0],[0,0]),([0,1],[2,1],[1,0],[1,2]),([0,0],[2,0],[1,0],[1,0])])
def test_hard_transition_conflicts_include_midtick_crossing(p,q,r,s):
    assert conflict(dict(start_position=p,end_position=q),dict(start_position=r,end_position=s),.2,1e-8)


def test_multiple_jobs_and_vehicles_are_jointly_scheduled_and_return_physically():
    raw=tiny().model_dump();raw['horizon']=24;raw['solver_config']['max_time_seconds']=15.;raw['solver_config']['workers']=2
    other=copy.deepcopy(raw['jobs'][0]);other['id']='J1';other['operations'][0]['id']='J1_O0';raw['jobs'].append(other)
    raw['parking_slots'].append(dict(id='park1',position=[5.,3.],radius=.3,capacity=1))
    raw['vehicles'][0]['terminal_parking_id']='park0'
    second=copy.deepcopy(raw['vehicles'][0]);second.update(id='AMR1',initial_position=[5.,3.],initial_location_ref=dict(kind='parking',id='park1'),terminal_parking_id='park1')
    raw['vehicles'].append(second);instance=Instance.model_validate(raw)
    plan=solve(instance,root=ROOT)
    assert plan.status in {'OPTIMAL','FEASIBLE'},plan.diagnostics
    bundle=verify_bundle(instance,plan)
    assert bundle['report']['executable'],bundle['report']['diagnostics']
    assert len(plan.terminal_states)==2 and len(plan.vehicle_terminal_states)==2
    assert set(a.job_id for a in plan.actions if a.type=='D_sink')=={'J0','J1'}


def test_joint_result_metadata_rejects_inherited_or_corrupt_certificates():
    from fms.domain.spatial_solution import SpatialSolution
    from pydantic import ValidationError
    plan=solve(tiny(),root=ROOT).model_dump()
    for edit in [lambda p:p.update(solver_invoked=False),lambda p:p.update(optimization_passes=[]),lambda p:p['optimization_passes'][1].update(objective=100),lambda p:p.update(method='reservation_decomposition')]:
        corrupted=copy.deepcopy(plan);edit(corrupted)
        with pytest.raises(ValidationError):SpatialSolution.model_validate(corrupted)
