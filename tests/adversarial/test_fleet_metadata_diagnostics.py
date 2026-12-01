"""Retained P3 B1 counterexamples and neighboring exported-contract mutations."""
from copy import deepcopy
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.domain.fleet_solution import FleetSolution
from fms.domain.handling_solution import HandlingSolution
from fms.domain.solution import Solution
from fms.scheduling.fleet_model import solve
from fms.validation.fleet import verify

@pytest.fixture(scope='module')
def baseline():
    i=load_instance(Path(__file__).resolve().parents[2]/'instances/tiny/p3_single.yaml')
    return i,solve(i,'0'*64).model_dump()

def test_original_dwell_counterexample_identifies_resource_and_time(baseline):
    i,p=baseline;p=deepcopy(p);r=next(r for r in p['vehicle_reservations'] if r['kind']=='dock');start=r['start'];rid=r['resource_id'];vid=r['vehicle_id'];r['end']=start
    issues=verify(i,p)['violations'];issues=[v for v in issues if v['code']=='DWELL_RESERVATION']
    assert issues and all(v['resource_id']==rid and v['timestamp']==start and v['action_id'] and vid in v['detail'] for v in issues)

@pytest.mark.parametrize('kind',['dock','vehicle'])
@pytest.mark.parametrize('change',['missing','extra','shorten','resource','vehicle','shift'])
def test_reservation_differences_have_precise_anchors(baseline,kind,change):
    i,p=baseline;p=deepcopy(p);r=next(r for r in p['vehicle_reservations'] if r['kind']==kind and r['end']>r['start'])
    if change=='missing':p['vehicle_reservations'].remove(r)
    elif change=='extra':p['vehicle_reservations'].append(deepcopy(r))
    elif change=='shorten':r['end']=r['start']
    elif change=='resource':r['resource_id']='unknown resource'
    elif change=='vehicle':r['vehicle_id']='unknown vehicle'
    else:r['start']+=1;r['end']+=1
    result=verify(i,p);assert not result['valid']
    issues=[v for v in result['violations'] if v['code'] in {'DWELL_RESERVATION','VEHICLE_RESERVATION'}]
    assert issues and all(v['resource_id'] and v['timestamp'] is not None and 'vehicle=' in v['detail'] and 'interval=[' in v['detail'] for v in issues)

@pytest.mark.parametrize('field,code',[('vehicle_sequences','SEQUENCE_COVERAGE'),('vehicle_terminal_states','TERMINAL_COVERAGE'),('vehicle_timeline','TIMELINE_ACTION_COVERAGE')])
@pytest.mark.parametrize('change',['missing','duplicate','unknown'])
def test_coverage_diagnostics_are_located(baseline,field,code,change):
    i,p=baseline;p=deepcopy(p)
    if change=='missing':p[field].clear()
    elif change=='duplicate':p[field].append(deepcopy(p[field][0]))
    else:p[field][0]['vehicle_id']='unknown vehicle'
    result=verify(i,p);assert not result['valid']
    codes={code,'TIMELINE_ID','TIMELINE_VEHICLE'}
    issues=[v for v in result['violations'] if v['code'] in codes]
    assert issues and all(v['resource_id'] and v['timestamp'] is not None for v in issues)

@pytest.mark.parametrize('index',[0,1])
@pytest.mark.parametrize('mutation',[
 lambda p:p.update(best_bound=999.),
 lambda p:p.update(best_bound=0.,gap=1.),
 lambda p:p.update(objective=None),
 lambda p:p.update(best_bound=None),
 lambda p:p.update(gap=None),
 lambda p:p.update(gap=.3),
 lambda p:p.update(status='UNKNOWN'),
 lambda p:p.update(status='INFEASIBLE',objective=None,best_bound=None,gap=None),
 lambda p:p.update(solver_invoked=False),
 lambda p:p.update(effective_solver_time_limit=0.),
])
def test_pass_metadata_arithmetic_rejected(baseline,index,mutation):
    i,p=baseline;p=deepcopy(p);mutation(p['optimization_passes'][index]);assert not verify(i,p)['valid']
    with pytest.raises(ValueError):FleetSolution.model_validate(p)

@pytest.mark.parametrize('mutation',[
 lambda p:p['optimization_passes'].pop(),
 lambda p:p['optimization_passes'].append(deepcopy(p['optimization_passes'][1])),
 lambda p:p.update(runtime=p['runtime']+1),
 lambda p:p.update(movement_objective=99),
 lambda p:p['optimization_passes'][1].update(status='FEASIBLE'),
])
def test_pass_compatibility_and_lexicographic_claims(baseline,mutation):
    i,p=baseline;p=deepcopy(p);mutation(p);assert not verify(i,p)['valid']

def test_feasible_secondary_and_unknown_secondary_are_not_claimed_optimal(baseline):
    i,p=baseline;p=deepcopy(p);p['lexicographic_optimal']=False;p['optimization_passes'][1]['status']='FEASIBLE';assert verify(i,p)['valid']
    p['optimization_passes'][1].update(status='UNKNOWN',objective=None,gap=None,best_bound=0.);assert verify(i,p)['valid']

def test_p1_p2_absolute_closed_optimal_bound_contract():
    # Check schema arithmetic independently of action feasibility. Existing P1
    # and P2 fixtures supply all remaining required export fields.
    from fms.scheduling.handling_model import solve as handling
    from fms.scheduling.model_builder import solve as processing
    root=Path(__file__).resolve().parents[2]
    for name,solver,schema in [('p1_single',processing,Solution),('p2_single',handling,HandlingSolution)]:
        p=solver(load_instance(root/f'instances/tiny/{name}.yaml'),'0'*64).model_dump()
        p.update(objective=10**12,best_bound=float(10**12-1),gap=1e-12)
        with pytest.raises(ValueError,match='optimal'):schema.model_validate(p)

def test_unknown_secondary_bound_cannot_exceed_retained_incumbent(baseline):
    i,p=baseline;p=deepcopy(p);p['lexicographic_optimal']=False;p['optimization_passes'][1].update(status='UNKNOWN',objective=None,gap=None,best_bound=999.)
    assert not verify(i,p)['valid']
