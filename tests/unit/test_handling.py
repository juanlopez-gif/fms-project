from copy import deepcopy
from pathlib import Path
from collections import defaultdict
import ast
import json
import pytest
from ortools.sat.python import cp_model
from fms.domain.schemas import Instance,load_instance
from fms.domain.handling_solution import HandlingSolution
from fms.scheduling.handling_model import build_model,solve
from fms.validation.handling import verify
from fms.orchestration.solver_budget import budgeted_solve

ROOT=Path(__file__).resolve().parents[2]
HASH='0'*64

def fixture(name='p2_single'):
    return load_instance(ROOT/f'instances/tiny/{name}.yaml')

def resolved(raw):return Instance.model_validate(raw)

def solve_built(built):
    solver=cp_model.CpSolver();solver.parameters.max_time_in_seconds=5.0;solver.parameters.num_search_workers=1
    status=budgeted_solve(solver,built.model).status;assert status in {cp_model.OPTIMAL,cp_model.FEASIBLE},solver.status_name(status)
    return solver

def test_manual_complete_chain_and_piece_states():
    data=fixture();plan=solve(data,HASH);report=verify(data,plan)
    assert plan.status=='OPTIMAL' and plan.objective==plan.best_bound==15 and plan.gap==0
    assert report['valid'] and not report['executable']
    assert plan.model_profile=='HANDLING_ABSTRACT_TRANSPORT' and plan.execution_profile=='TEMPORAL_RELAXATION'
    assert plan.objective_scope=='final_sink_unload'
    assert {a.type for a in plan.actions}=={'C_source','MOVE','D','L','PROCESS','U','C','D_sink'}
    assert plan.terminal_states[0].end==15 and plan.terminal_states[0].location.kind=='sink'
    states=report['piece_states'];assert states[0]['start']==0 and states[-1]['end']==data.horizon
    assert all(a['end']==b['start'] for a,b in zip(states,states[1:]))
    assert any(s['state']=='transfer' for s in states)
    assert HandlingSolution.model_validate_json(plan.model_dump_json())==plan
    assert not plan.vehicle_sequences and not plan.trajectories


def test_out_full_forces_extended_machine_blocking():
    data=fixture('p2_competing');built=build_model(data);a=built.action_times
    # Explicit external obligations in this model-level counterexample: j1 leaves
    # the machine at t10, but its OUT pickup cannot start before t20. j2 has
    # completed processing at t14. These extra test constraints are not hidden
    # in an exported unconstrained solver result or called an original optimum.
    built.model.add(a['j1','o1','U'][1]==10)
    built.model.add(a['j1','o1','C'][0]>=20)
    built.model.add(a['j2','o2','L'][0]==10)
    built.model.add(a['j2','o2','PROCESS'][1]==14)
    built.model.add(a['j3','o3','L'][0]>a['j2','o2','L'][0])
    solver=solve_built(built)
    assert solver.value(a['j2','o2','U'][0])>=21
    assert solver.value(a['j2','o2','U'][0])>solver.value(a['j2','o2','PROCESS'][1])
    assert solver.value(a['j3','o3','L'][0])>=solver.value(a['j2','o2','U'][1])


def test_last_in_slot_reserved_through_withdrawal_end():
    data=fixture('p2_competing');built=build_model(data);a=built.action_times
    built.model.add(a['j1','o1','D'][0]==3);built.model.add(a['j1','o1','L'][1]==20)
    built.model.add(a['j2','o2','D'][0]>=4)
    solver=solve_built(built)
    assert solver.value(a['j2','o2','D'][0])>=20


def test_shared_arm_free_during_processing():
    data=fixture('p2_shared');plan=solve(data,HASH);assert verify(data,plan)['valid']
    process=[a for a in plan.actions if a.type=='PROCESS']
    assert max(a.start for a in process)<min(a.end for a in process)
    uses=defaultdict(list)
    for action in plan.actions:
        for r in action.resources:
            if r.kind=='arm':uses[r.id].append((action.start,action.end))
    for intervals in uses.values():
        ordered=sorted(intervals);assert all(a[1]<=b[0] for a,b in zip(ordered,ordered[1:]))
    for action in plan.actions:
        kinds={r.kind for r in action.resources}
        if action.type in {'D','C','C_source','D_sink'}:assert kinds=={'arm','dock','abstract_carrier'}
        if action.type in {'L','U'}:assert kinds=={'arm','machine'}
        if action.type=='PROCESS':assert kinds=={'machine'}


def test_alternative_modes_and_both_endpoint_reach():
    raw=fixture('p2_shared').model_dump();raw['jobs']=raw['jobs'][:1]
    raw['jobs'][0]['operations'][0]['alternatives']=[{'machine_id':'m1','duration':1.0},{'machine_id':'m2','duration':4.0}]
    raw['arms'][0]['compatible_machines']=['m2']
    data=resolved(raw);plan=solve(data,HASH)
    assert plan.status=='OPTIMAL' and plan.assignments[0].machine_id=='m2'
    assert all(a.machine_id=='m2' for a in plan.actions if a.operation_id)
    assert verify(data,plan)['valid']
    assert any(a.destination.id=='in2' for a in plan.actions if a.type=='D')
    # Arm still reaches the dock, but not the IN buffer: mode must disappear.
    raw=fixture().model_dump();raw['buffers'][0]['position']=[0.0,0.0]
    bad=solve(resolved(raw),HASH)
    assert bad.status=='INFEASIBLE' and any(s.startswith('NO_COMPATIBLE_MODE') for s in bad.diagnostics)


def test_arrival_uses_origin_destination_and_unload_start():
    raw=fixture().model_dump();raw['arms'][1]['service_duration']=10.0;raw['arms'][0]['service_duration']=3.0
    for edge in raw['handling_transport']['travel_times']:
        if edge['origin_dock_id']=='source_dock' and edge['destination_dock_id']=='d1':edge['duration']=5.0
        if edge['origin_dock_id']=='d1' and edge['destination_dock_id']=='source_dock':edge['duration']=1.0
    data=resolved(raw);plan=solve(data,HASH);assert verify(data,plan)['valid']
    source=next(a for a in plan.actions if a.type=='C_source');unload=next(a for a in plan.actions if a.type=='D')
    assert source.end==10 and unload.start>=15 and unload.end>=18


def test_revisit_and_fractional_release_service():
    raw=fixture().model_dump();raw['jobs'][0]['release']=0.21;raw['time_unit']['seconds_per_tick']=0.1;raw['horizon']=400
    raw['jobs'][0]['operations'].append({'id':'o2','alternatives':[{'machine_id':'m1','duration':0.31}]})
    raw['arms'][0]['service_duration']=0.21
    data=resolved(raw);plan=solve(data,HASH);assert verify(data,plan)['valid']
    assert next(a for a in plan.actions if a.type=='C_source').start>=3
    assert next(a for a in plan.actions if a.type=='PROCESS' and a.operation_id=='o2').end-next(a for a in plan.actions if a.type=='PROCESS' and a.operation_id=='o2').start==4
    assert len(plan.actions)==15


def test_horizon_vs_incompatibility_and_unknown():
    raw=fixture().model_dump();raw['horizon']=14
    p=solve(resolved(raw),HASH);assert p.status=='INFEASIBLE' and any(s.startswith('HORIZON_OR_RESOURCE') for s in p.diagnostics)
    raw=fixture().model_dump();raw['arms'][0]['compatible_machines']=[]
    p=solve(resolved(raw),HASH);assert p.status=='INFEASIBLE' and any(s.startswith('NO_COMPATIBLE_MODE') for s in p.diagnostics)
    raw=fixture().model_dump();raw['solver_config']['max_time_seconds']=1e-9
    p=solve(resolved(raw),HASH);assert p.status=='UNKNOWN' and p.objective is None and p.gap is None and not p.actions
    assert not verify(resolved(raw),p)['valid']


def test_disabled_unused_alternative_does_not_misdiagnose_horizon():
    raw=fixture('p2_shared').model_dump();raw['jobs']=raw['jobs'][:1];raw['horizon']=1
    raw['jobs'][0]['operations'][0]['alternatives']=[{'machine_id':'m1','duration':1.0},{'machine_id':'m2','duration':1.0}]
    raw['arms'][0]['compatible_machines']=['m2']
    p=solve(resolved(raw),HASH)
    assert p.status=='INFEASIBLE' and not any(s.startswith('NO_COMPATIBLE_MODE') for s in p.diagnostics)
    assert any(s.startswith('HORIZON_OR_RESOURCE') for s in p.diagnostics)


def test_unsupported_and_missing_profile_inputs():
    raw=fixture().model_dump();raw['buffers'][0]['capacity']=0
    with pytest.raises(ValueError,match='UNSUPPORTED_FEATURE'):resolved(raw)
    raw=fixture().model_dump();raw['obstacles']=[{'id':'wall','minimum':[2.0,2.0],'maximum':[3.0,3.0]}]
    with pytest.raises(ValueError,match='UNSUPPORTED_FEATURE'):solve(resolved(raw),HASH)
    raw=fixture().model_dump();raw['layout']['source_dock_id']=None
    with pytest.raises(ValueError,match='source_dock'):solve(resolved(raw),HASH)
    raw=fixture().model_dump();raw['handling_transport']['travel_times']=[]
    with pytest.raises(ValueError,match='missing directed'):solve(resolved(raw),HASH)
    raw=fixture().model_dump();raw['handling_transport']['travel_times'].append(deepcopy(raw['handling_transport']['travel_times'][0]))
    with pytest.raises(ValueError,match='duplicate directed'):resolved(raw)


@pytest.mark.parametrize('mutation',[
 lambda p:p['actions'].pop(),
 lambda p:p['actions'].append(deepcopy(p['actions'][0])),
 lambda p:p['actions'][0].update(end=p['actions'][0]['end']+1),
 lambda p:p['actions'][0].update(resources=[]),
 lambda p:p['actions'][0]['resources'][0].update(id='absent'),
 lambda p:p['actions'][0]['destination'].update(id='wrong carrier'),
 lambda p:p['actions'][1].update(machine_id='absent'),
 lambda p:p['resource_reservations'].pop(),
 lambda p:p['resource_reservations'][0].update(end=0),
 lambda p:p['terminal_states'].pop(),
 lambda p:p['assignments'][0].update(machine_id='absent'),
 lambda p:p.update(status='UNKNOWN'),
 lambda p:p.update(execution_profile='SPATIOTEMPORAL_VALIDATED'),
 lambda p:p['converted_data'][0].update(ticks=99),
])
def test_corruptions_are_rejected(mutation):
    data=fixture();raw=solve(data,HASH).model_dump();mutation(raw)
    report=verify(data,raw);assert not report['valid'] and report['violations']


def test_carrier_reservation_covers_waits_and_services():
    data=fixture();p=solve(data,HASH)
    for r in p.resource_reservations:
        if r.kind=='abstract_carrier':
            acts=[a for a in p.actions if a.mission_id==r.mission_id]
            assert r.start==min(a.start for a in acts) and r.end==max(a.end for a in acts)


def test_checker_import_boundary():
    tree=ast.parse((ROOT/'src/fms/validation/handling.py').read_text())
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom):assert not (node.module or '').startswith(('fms.scheduling','ortools'))
        elif isinstance(node,ast.Import):assert all(not a.name.startswith(('fms.scheduling','ortools')) for a in node.names)


def test_dock_waits_not_only_service_are_reserved():
    data=fixture('p2_shared');built=build_model(data);a=built.action_times
    built.model.add(a['j1',None,'C_source'][0]==0)
    built.model.add(a['j1','0','MOVE'][0]==10)
    solver=solve_built(built)
    assert solver.value(a['j2',None,'C_source'][0])>=10
    # Independently corrupt a valid exported waiting reservation, keeping
    # handling action resources unchanged: checker must still reject it.
    plan=solve(fixture(),HASH).model_dump()
    next(r for r in plan['resource_reservations'] if r['kind']=='dock')['end']=0
    assert not verify(fixture(),plan)['valid']


def test_machine_calendar_covers_load_and_retirement_not_just_process():
    raw=fixture().model_dump();raw['machines'][0]['calendar']=[{'start':4,'end':5},{'start':4,'end':5}]
    data=resolved(raw);plan=solve(data,HASH);assert verify(data,plan)['valid']
    load=next(a for a in plan.actions if a.type=='L')
    assert load.start>=5 and plan.objective==16


def test_invalid_model_status_and_absence_of_incumbent():
    raw=fixture().model_dump();raw['horizon']=2**62
    plan=solve(resolved(raw),HASH)
    assert plan.status=='MODEL_INVALID' and plan.solver_invoked and not plan.actions
    raw['horizon']=2**80;plan=solve(resolved(raw),HASH)
    assert plan.status=='MODEL_INVALID' and not plan.solver_invoked and plan.objective is None


def test_capacity_increase_and_renaming_do_not_worsen_tiny_optimum():
    raw=fixture('p2_competing').model_dump();before=solve(resolved(raw),HASH)
    raw['buffers'][0]['capacity']=2;raw['buffers'][1]['capacity']=2;after=solve(resolved(raw),HASH)
    assert before.status==after.status=='OPTIMAL' and after.objective<=before.objective
    raw=fixture().model_dump();ids=set()
    def collect(x):
        if isinstance(x,dict):
            if 'id' in x:ids.add(x['id'])
            for v in x.values():collect(v)
        if isinstance(x,list):
            for v in x:collect(v)
    collect(raw)
    def rename(x):
        if isinstance(x,str):return 'new_'+x if x in ids else x
        if isinstance(x,list):return [rename(v) for v in x]
        if isinstance(x,dict):return {k:rename(v) for k,v in x.items()}
        return x
    renamed=resolved(rename(raw));plan=solve(renamed,HASH)
    assert plan.status=='OPTIMAL' and plan.objective==15 and verify(renamed,plan)['valid']


def test_checker_capacity_sweeps_detect_fully_consistent_double_booking():
    raw=fixture('p2_competing').model_dump();raw['jobs']=raw['jobs'][:2];data=resolved(raw)
    plan=solve(data,HASH).model_dump()
    def rename(value):
        if isinstance(value,str):
            if value.startswith('action:'):
                return 'action:'+json.dumps(rename(json.loads(value[7:])),ensure_ascii=False,separators=(',',':'))
            if value=='j1':return 'j2'
            if value=='o1':return 'o2'
            if value.startswith('j1/'):
                return value.replace('j1/','j2/',1).replace('/o1/','/o2/')
            return value
        if isinstance(value,list):return [rename(x) for x in value]
        if isinstance(value,dict):return {k:rename(v) for k,v in value.items()}
        return value
    first=[a for a in plan['actions'] if a['job_id']=='j1']
    plan['actions']=first+[rename(a) for a in first]
    first=[r for r in plan['resource_reservations'] if r['job_id']=='j1']
    plan['resource_reservations']=first+[rename(r) for r in first]
    terminal=next(t for t in plan['terminal_states'] if t['job_id']=='j1')
    plan['terminal_states']=[terminal,rename(terminal)]
    plan.update(status='FEASIBLE',objective=terminal['end'],best_bound=0.0,gap=1.0)
    result=verify(data,plan);codes={v['code'] for v in result['violations']}
    assert {'ARM_CAPACITY','DOCK_CAPACITY','MACHINE_CAPACITY','BUFFER_CAPACITY'}<=codes
    assert 'RESERVATION_LINK' not in codes and 'ACTION_LINK' not in codes
    assert all(v['timestamp'] is not None for v in result['violations'] if v['code'].endswith('_CAPACITY'))


def test_action_identifiers_are_injective_under_adversarial_renaming():
    raw=fixture('p2_shared').model_dump()
    raw['jobs'][0]['id']='a';raw['jobs'][1]['id']='a/b'
    raw['jobs'][0]['operations'][0]['id']='b/c';raw['jobs'][1]['operations'][0]['id']='c'
    data=resolved(raw);plan=solve(data,HASH)
    assert plan.status=='OPTIMAL' and verify(data,plan)['valid']
    assert len({a.id for a in plan.actions})==len(plan.actions)
    assert plan.objective==solve(fixture('p2_shared'),HASH).objective
    raw['jobs'][0]['id']='a/\"\\雪';raw['jobs'][0]['operations'][0]['id']='b/\"x'
    data=resolved(raw);assert verify(data,solve(data,HASH))['valid']


def test_corrupt_reservation_and_missing_terminal_have_precise_diagnostics():
    data=fixture();raw=solve(data,HASH).model_dump()
    target=next(r for r in raw['resource_reservations'] if r['kind']=='buffer');ident=target['resource_id'];target['end']=0
    issues=[v for v in verify(data,raw)['violations'] if v['code']=='RESERVATION_LINK']
    assert issues and any(v['resource_id']==ident and v['action_id'] and v['timestamp'] is not None and v['job_id']=='j1' for v in issues)
    raw=solve(data,HASH).model_dump();raw['terminal_states']=[]
    issues=[v for v in verify(data,raw)['violations'] if v['code']=='TERMINAL_STATE']
    assert issues and all(v['job_id']=='j1' and v['resource_id']=='sink' and v['timestamp']==15 and v['action_id'] for v in issues)
