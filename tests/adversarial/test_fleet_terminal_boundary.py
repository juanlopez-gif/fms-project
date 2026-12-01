"""A3-P3-TERMINAL-PARKING-HORIZON: terminal state exists at exactly H."""
from pathlib import Path
from copy import deepcopy
import json
import pytest
from ortools.sat.python import cp_model
from fms.domain.schemas import Instance,load_instance
from fms.scheduling.fleet_model import build_model,solve
from fms.validation.fleet import verify
from fms.orchestration.solver_budget import budgeted_solve
ROOT=Path(__file__).resolve().parents[2]

def occupied():return load_instance(ROOT/'instances/regression/p3_terminal_parking_instance.json')

def solve_built(b):
    s=cp_model.CpSolver();s.parameters.max_time_in_seconds=2.;s.parameters.num_search_workers=1
    return budgeted_solve(s,b.model).status

@pytest.mark.parametrize('arrival',[79,80])
def test_occupied_parking_blocks_both_boundary_arrivals(arrival):
    i=occupied();b=build_model(i)
    for selected,row in b.fleet['terminal']:
        if row['vehicle_id']=='v1' and row['location']['kind']=='parking':b.model.add(row['start']==arrival).only_enforce_if(selected)
    assert solve_built(b)==cp_model.INFEASIBLE
    assert solve(i,'0'*64).status=='INFEASIBLE'

def test_checker_rejects_original_accepted_zero_terminal_reservation():
    i=occupied();p=json.loads((ROOT/'instances/regression/p3_terminal_parking_invalid_plan.json').read_text());r=verify(i,p)
    issues=[v for v in r['violations'] if v['code']=='TERMINAL_CAPACITY']
    assert not r['valid'] and issues
    assert issues[0]['resource_id']=='park1' and issues[0]['timestamp']==80 and 'v1' in issues[0]['detail'] and 'idle' in issues[0]['detail']

@pytest.mark.parametrize('horizon',[23,24])
def test_free_parking_accepts_arrival_at_horizon_and_before(horizon):
    raw=occupied().model_dump();raw['vehicles']=raw['vehicles'][:1];raw['horizon']=horizon;i=Instance.model_validate(raw)
    p=solve(i,'0'*64);assert p.status=='OPTIMAL' and p.objective==19 and verify(i,p)['valid']
    if horizon==23:assert p.vehicle_terminal_states[0].start==23
    # Explicitly force exact H rather than relying on solver tie breaking.
    b=build_model(i)
    for selected,row in b.fleet['terminal']:
        if row['location']['kind']=='parking':b.model.add(row['start']==horizon).only_enforce_if(selected)
    assert solve_built(b)==cp_model.OPTIMAL

def test_dock_terminal_capacity_and_free_final_unload_at_horizon():
    raw=load_instance(ROOT/'instances/tiny/p3_single.yaml').model_dump();raw['horizon']=19;i=Instance.model_validate(raw);p=solve(i,'0'*64)
    assert p.status=='OPTIMAL' and p.vehicle_terminal_states[0].start==19 and verify(i,p)['valid']
    idle=deepcopy(raw['vehicles'][0]);idle.update(id='idle_sink',initial_position=raw['layout']['sink'],initial_location_ref=dict(kind='dock',id='sink_dock'),compatible_load_classes=[])
    raw['vehicles'].append(idle);i=Instance.model_validate(raw);assert solve(i,'0'*64).status=='INFEASIBLE'
    # Reconstruct an idle second vehicle in the otherwise valid single-vehicle
    # export. Independent terminal check must flag dock capacity at H as well
    # as the positive-duration unload conflict before H.
    q=p.model_dump();q['instance_hash']=i.content_hash();q['vehicle_sequences'].append(dict(vehicle_id='idle_sink',mission_ids=[]))
    q['vehicle_timeline'].append(dict(id='idle_state',type='WAIT',vehicle_id='idle_sink',mission_id=None,action_id=None,start=0,end=19,origin=dict(kind='dock',id='sink_dock'),destination=dict(kind='dock',id='sink_dock'),loaded=False))
    q['vehicle_terminal_states'].append(dict(vehicle_id='idle_sink',location=dict(kind='dock',id='sink_dock'),start=0,end=19,loaded=False))
    q['vehicle_reservations'].append(dict(kind='dock',resource_id='sink_dock',vehicle_id='idle_sink',mission_id=None,start=0,end=19,demand=1))
    r=verify(i,q);assert any(v['code']=='TERMINAL_CAPACITY' and v['resource_id']=='sink_dock' and v['timestamp']==19 for v in r['violations'])

def test_idle_parking_distinct_from_active_final_dock_remains_feasible():
    raw=occupied().model_dump();raw['vehicles'][0]['terminal_parking_id']=None;i=Instance.model_validate(raw);p=solve(i,'0'*64)
    assert p.status=='OPTIMAL' and p.objective==19 and verify(i,p)['valid']
